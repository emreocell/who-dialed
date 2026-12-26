"""Read the recordings and the explanations, and work out what they say."""
import json
import re
import tomllib
import unicodedata
from itertools import pairwise

NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._+-]*")
DIGEST = re.compile(r"(?<![a-z0-9])(?=\d*[a-f])[0-9a-f]{12}(?![a-z0-9])")  # its start names an image without a version
ENV_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_.]*")
STAGES = {"dev": 0, "alpha": 1, "beta": 2, "pre": 3, "rc": 3}


# ---- reading ----

def clean(value):
    """Recorded text comes from strangers: drop control, direction and unpaired surrogate characters."""
    if isinstance(value, str):
        return "".join(c for c in re.sub(r"\s", " ", value) if unicodedata.category(c) not in ("Cc", "Cs", "Cn")
                       and c not in "\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")
    if isinstance(value, dict):
        return {clean(k): clean(v) for k, v in value.items()}
    return [clean(v) for v in value] if isinstance(value, list) else value


def day(text):
    found = re.match(r"\d{4}-\d\d-\d\d", text or "", re.ASCII)
    return found[0] if found else ""


def version_key(version):
    """Numbers first, then release candidates before the release, then build numbers. Hashes do not count."""
    version = DIGEST.sub("", version)
    found = re.search(r"\d{1,18}(?:\.\d{1,18})*", version, re.ASCII)
    if not found:
        return (1,), 0, ()
    core = [int(n) for n in found[0].split(".")]
    while core and core[-1] == 0:
        core.pop()
    rest = re.split(r"[-+._]", version[found.end():].lower())
    stages = [STAGES[word] for part in rest if (word := part.rstrip("0123456789")) in STAGES]
    builds = [int(m[1]) for part in rest if (m := re.fullmatch(r"[a-z]*(\d{1,18})", part, re.ASCII))]
    return (0, *core), min(stages, default=9), tuple(builds)


def in_order(records):
    dated = all(day(r["released"]) for r in records)
    return sorted(records, key=lambda r: (day(r["released"]) if dated else "", version_key(r["version"]), r["recorded"]))


def load_records(folder):
    images = {}
    for path in sorted(folder.glob("*/*.json")):
        record = clean(json.loads(path.read_text(encoding="utf-8")))
        name = path.parent.name
        if record["format"] != 1:
            raise ValueError(f"{path}: format {record['format']} is not known")
        if not NAME.fullmatch(name) or record["image"] != name:
            raise ValueError(f'{path}: the folder and the field "image" must be the same plain name')
        images.setdefault(name, []).append(record)
    return {name: in_order(records) for name, records in images.items()}


def load_reasons(folder):
    reasons = {}
    for path in sorted(folder.glob("*.toml")):
        file = clean(tomllib.loads(path.read_text(encoding="utf-8")))
        blocks = file.get("site", [])
        for number, block in enumerate(blocks):
            block["number"] = number
            block["checked"] = str(file.get("checked", ""))
            block["off_env"] = {k: str(v) for k, v in block.get("off_env", {}).items()}
            bad = [k for k in block["off_env"] if not ENV_KEY.fullmatch(k)]
            if bad:
                raise ValueError(f"{path}: not an environment name: {bad[0]!r}")
        reasons[file["image"]] = blocks
    return reasons


def load_aliases(path):
    if not path.is_file():
        return {}
    listed = clean(tomllib.loads(path.read_text(encoding="utf-8"))).get("image", [])
    return {entry["name"]: entry.get("aliases", []) for entry in listed}


# ---- working out ----

def hosts_of(record):
    """(first second, site, host, contact) in the order they were seen."""
    rows = [(contact["first_s"], site, host, contact)
            for site, hosts in record["sites"].items() for host, contact in hosts.items()]
    return sorted(rows, key=lambda row: row[0])


def explain(site, host, blocks):
    """The blocks written for this host, otherwise those of its site."""
    exact = [b for b in blocks if host in b.get("hosts", [])]
    return exact or [b for b in blocks if b["site"] == site]


def turn_off(blocks):
    if not blocks:
        return "no explanation yet"
    ways = {"environment" if b["off_env"] else "by hand" if b.get("off") else "no setting found" for b in blocks}
    return ways.pop() if len(ways) == 1 else "partly"


def changes_of(name, records):
    found = []
    for before, after in pairwise(records):
        for what, here, there in (("new", after, before), ("gone", before, after)):
            for site in sorted(here["sites"].keys() - there["sites"].keys()):
                found.append({"image": name, "what": what, "site": site, "hosts": list(here["sites"][site]),
                              "version": after["version"], "before": before["version"],
                              "date": day(after["released"]) or day(after["recorded"]),
                              "minutes": [before["minutes"], after["minutes"]]})
    return found


def release(record):
    """An image without a version is known by its digest. Its date says more to a reader."""
    dated = re.fullmatch(r"[0-9a-f]{12}", record["version"]) and day(record["released"])
    if dated:
        return f"image of {dated}"
    major = re.fullmatch(r"(\d{1,5})-[0-9a-f]{12}", record["version"])  # the label of the image never changes
    return f"{major[1]}, image of {day(record['released'])}" if major and day(record["released"]) else record["version"]


def since(records, site, blocks, host=""):
    """Since which release: as written in the reasons, otherwise as far as the recordings tell about the site."""
    first = len(records) - 1
    while first and site in records[first - 1]["sites"]:
        first -= 1
    written = next((b["started_in"] for b in blocks if b.get("started_in")), "")
    if written and not (first and version_key(records[first - 1]["version"]) >= version_key(written)):
        return written  # and no release after it was without the contact
    known = release(records[first - 1 if first else 0])
    if not re.search(r"\d", known):
        return "not known"  # "latest or before" says nothing
    whole = f" ({site})" if host and host not in records[first]["sites"][site] else ""  # by another host of the site
    return f"after {known}{whole}" if first else f"{known} or before{whole}"


def opened(record):
    """An open port shows that the image really came up."""
    ports = record.get("listening")
    if ports is None:
        return ""
    if len(ports) > 8:
        return f"It opened {len(ports)} TCP ports from {ports[0]} to {ports[-1]}."
    numbers = ", ".join(map(str, ports))
    return f"It opened the TCP ports {numbers}." if len(ports) > 1 else f"It opened TCP port {numbers}." if ports else "It opened no TCP port."
