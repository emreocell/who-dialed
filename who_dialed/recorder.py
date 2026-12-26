import json
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from .docker import docker
from .packets import DNS, FIELDS, clean, summarise
from .registry import DIGEST, component, metadata, split_ref

PROBE = Path(__file__).with_name("probe")
PROBE_IMAGE = "who-dialed/probe"


def validate(image):
    split_ref(image["ref"])
    env = image.get("env", {})
    if not isinstance(env, dict) or len(env) > 256 or any(
        not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9.-]{0,127}", key) or not isinstance(v, str)
        or "\0" in v or len(v) > 8192 for key, v in env.items()
    ):
        raise ValueError("Use -e KEY=value for each environment variable.")
    volumes = image.get("volumes", [])
    if not isinstance(volumes, list) or len(volumes) > 128 or any(
        not isinstance(p, str) or not re.fullmatch(r"/[^:\\,\x00-\x1f]{1,1023}", p) or ".." in p.split("/")
        for p in volumes
    ):
        raise ValueError("Use an absolute container path such as /data, without a host path.")
    memory = image.get("memory", "768m")
    if not isinstance(memory, str) or not re.fullmatch(r"[1-9]\d{0,11}[bBkKmMgG]?", memory, re.ASCII):
        raise ValueError("Use a positive memory limit such as 768m or 1g.")
    command = image.get("command", [])
    if not isinstance(command, list) or len(command) > 256 or any(
        not isinstance(arg, str) or len(arg) > 8192 or "\0" in arg for arg in command
    ):
        raise ValueError("Expected a list of command arguments.")


def _arguments(part, probe):
    memory = part.get("memory", "768m")
    args = [
        "--network", "container:" + probe, "--cap-drop", "NET_RAW", "--memory", memory, "--memory-swap", memory,
        "--cpus", "1.5", "--cpu-shares", "128", "--pids-limit", "1024", "--oom-score-adj", "800",
    ]
    for key, value in sorted(part.get("env", {}).items()):
        args.extend(["-e", f"{key}={value}"])
    for path in part.get("volumes", []):
        args.extend(["-v", path])
    ref = part["ref"]
    if "meta" in part:
        ref = split_ref(ref)[0] + "@" + part["meta"]["digest"]
    return [*args, ref, *part.get("command", [])]


def _details(image):
    repo, tag, pinned = split_ref(image["ref"])
    meta = image.get("meta")
    ref = repo + "@" + meta["digest"] if meta else image["ref"]
    info = json.loads(docker("image", "inspect", "-f", "{{json .}}", ref))
    if not meta:
        digests = info.get("RepoDigests") or []
        digest = pinned or (digests[0].partition("@")[2] if digests else info["Id"])
        if not DIGEST.fullmatch(digest):
            raise ValueError("Invalid image digest")
        labels = info["Config"].get("Labels") or {}
        meta = metadata(labels, tag, digest, info.get("Created"))
    return {
        "format": 1, "image": image["name"], "ref": image["ref"], **meta,
        "arch": component(info["Architecture"]),
        "settings": {"env": dict(sorted(image.get("env", {}).items())),
                     "volumes": image.get("volumes", []), "command": image.get("command", [])},
    }


def _blocked(probe):
    rules = docker("exec", probe, "iptables", "-L", "OUTPUT", "-v", "-n", "-x", timeout=30)
    blocked = {}
    for line in rules.splitlines():
        cells = line.split()
        if len(cells) > 8 and cells[2] == "DROP" and cells[0] != "0":
            blocked["mail and file sharing" if "multiport" in cells else cells[8]] = int(cells[0])
    return dict(sorted(blocked.items()))


def _poll(run, index, live, last=False):
    probe, app = run["probe"], run["parts"][-1]
    for container in (app, probe):
        status = docker("inspect", "-f", "{{.State.Status}}", container, timeout=30)
        if status != "running":
            logs = docker("logs", "--tail", "10", container, check=False, timeout=30)
            name = run["result"]["ref"] if container == app else "The probe"
            tail = " | ".join(clean(line) for line in logs[-1000:].splitlines()[-10:])
            raise RuntimeError(f"{name} stopped by itself ({status}). Last log lines: {tail}")
    fields = [item for field in FIELDS for item in ("-e", field)]
    raw = docker("exec", probe, "tshark", "-n", "-r", "/tmp/recording.pcap", "-T", "fields",
                 *fields, "-E", "separator=/t", "-E", "occurrence=a", timeout=90)
    found = summarise(raw.split("\n"), run["started"])
    run["result"].update(found)
    contacts = [(host, entry) for group in found["sites"].values() for host, entry in group.items()]
    for host, entry in sorted(contacts, key=lambda pair: pair[1]["first_s"]):
        # The greeting of a new connection can still correct the name, so a name from DNS waits for the next look.
        certain = last or host in run["waiting"] or {"tls", "http"} & set(entry["named_by"])
        if host not in run["seen"] and certain:
            run["seen"].add(host)
            live(index, host, entry)
    run["waiting"] = {host for host, _ in contacts}


def _listening(probe):
    """The open TCP ports in the network that the probe and the images share."""
    table = docker("exec", probe, "sh", "-c", "cat /proc/net/tcp /proc/net/tcp6 2>/dev/null", timeout=30)
    rows = [line.split() for line in table.splitlines()]
    return {row[1].rpartition(":")[2] for row in rows if len(row) > 3 and row[3] == "0A"}


def _start_companion(probe, cid, ref):
    """A database takes a moment. An image that finds none may give up."""
    before = _listening(probe)
    docker("start", cid)
    for _ in range(120):
        if _listening(probe) - before:
            return
        time.sleep(1)
    logs = docker("logs", "--tail", "5", cid, check=False, timeout=30)
    raise RuntimeError(f"{ref} did not open a port. Last log lines: {clean(logs[-300:])}")


def _finish(run, index, live):
    _poll(run, index, live, last=True)
    run["result"]["blocked_packets"] = _blocked(run["probe"])
    run["result"]["listening"] = sorted(int(port, 16) for port in _listening(run["probe"]) - run["before"])


def record(images, minutes, live, note=lambda text: None):
    created, runs = [], []
    label = "who-dialed.run=" + uuid4().hex

    def create(name, *args):
        try:
            cid = docker("create", "--label", "who-dialed=record", "--label", f"who-dialed.image={name}",
                         "--label", label, "--log-opt", "max-size=5m", "--log-opt", "max-file=1", *args, timeout=3600)
            if not re.fullmatch(r"[a-f0-9]{64}", cid):
                raise RuntimeError("Docker did not return a container ID")
            created.append(cid)
            return cid
        except (KeyboardInterrupt, RuntimeError):
            # A create may have reached the daemon before the client was interrupted.
            found = docker("ps", "-aq", "--no-trunc", "--filter", "label=" + label, check=False)
            created.extend(c for c in found.split() if c not in created and re.fullmatch(r"[a-f0-9]{64}", c))
            raise

    note("Getting the probe ready.")
    docker("build", "-q", "-t", PROBE_IMAGE, str(PROBE))
    try:
        for image in images:
            name = component(image["name"])
            parts = [*image.get("needs", []), image]
            for part in parts:
                validate(part)
            hostname = re.sub("[^a-zA-Z0-9-]", "-", name)[:63].strip("-") or "app"
            probe = create(name, "--dns", DNS, "--dns-search", ".", "--hostname", hostname,
                           "--sysctl", "net.ipv6.conf.all.disable_ipv6=1", "--cap-add", "NET_ADMIN", PROBE_IMAGE)
            docker("start", probe)
            for _ in range(30):
                logs = docker("logs", "--tail", "10", probe, timeout=30)
                if "listening on eth0" in logs:
                    break
                time.sleep(1)
            else:
                raise RuntimeError(f"The probe did not start. Check Docker networking. {clean(logs[-300:])}")
            ids = []
            for part in parts:
                note(f"Getting {part['ref']} ready.")
                ids.append(create(name, *_arguments(part, probe)))
            runs.append({"probe": probe, "parts": ids, "result": _details(image), "seen": set(), "waiting": set()})
            for cid, part in zip(ids[:-1], parts[:-1], strict=True):
                _start_companion(probe, cid, part["ref"])

        note(f"Recording for {minutes:g} minute{'' if minutes == 1 else 's'}. "
             "Ctrl+C ends it early and keeps what was found.")
        for run in runs:
            run["before"] = _listening(run["probe"])
            run["started"] = int(docker("exec", run["probe"], "date", "+%s", timeout=30))  # the clock of the packets
            run["result"]["recorded"] = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
            docker("start", run["parts"][-1])
        start = time.monotonic()
        interrupted = False
        try:
            while (remaining := start + minutes * 60 - time.monotonic()) > 0:
                time.sleep(min(3, remaining))
                if remaining > 3:
                    for index, run in enumerate(runs):
                        _poll(run, index, live)
        except KeyboardInterrupt:
            interrupted = True
        for index, run in enumerate(runs):
            try:
                _finish(run, index, live)
            except KeyboardInterrupt:
                interrupted = True
                _finish(run, index, live)
            if not run["result"]["listening"]:
                note(f"{run['result']['ref']} opened no port. It may not have started properly.")
        duration = round((time.monotonic() - start) / 60, 4) if interrupted else minutes
        for run in runs:
            run["result"].update(end="interrupted" if interrupted else "running", minutes=duration)
        return [run["result"] for run in runs]
    finally:
        if created:
            try:
                docker("rm", "-f", "-v", *reversed(created), timeout=120)
            except RuntimeError as exc:
                ids = " ".join(cid[:12] for cid in created)
                print(f"{exc}\nCheck that they are gone: docker rm -f -v {ids}", file=sys.stderr)
