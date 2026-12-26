import json
import tomllib
from pathlib import Path

import pytest

from who_dialed import docker, recorder

DIGEST = "sha256:" + "b" * 64


@pytest.fixture
def engine(monkeypatch):
    calls, ids, probes = [], [], set()
    state = {"status": "running", "calls": calls, "ids": ids}

    def fake(*args, **kwargs):
        calls.append(args)
        if args[0] == "create":
            if state.get("fail") and len(ids) == 1:
                raise RuntimeError("create failed")
            ids.append(f"{len(ids)+1:064x}")
            if "NET_ADMIN" in args:
                probes.add(ids[-1])
            return ids[-1]
        if args[0] == "logs":
            return "listening on eth0" if args[-1] in probes else "last line"
        if args[:2] == ("image", "inspect"):
            return json.dumps({"Architecture": "amd64", "RepoDigests": ["app@" + DIGEST], "Config": {},
                               "Id": DIGEST, "Created": "2026-01-01T00:00:00Z"})
        if args[0] == "inspect":
            return "running" if args[-1] in probes else state["status"]
        if args[-1] == "+%s":
            return "100"
        if "tshark" in args:
            if state.pop("interrupt", False):
                raise KeyboardInterrupt
            if state.get("captures"):
                return state["captures"].pop(0) if len(state["captures"]) > 1 else state["captures"][0]
            return "101\t8.8.8.8\t\t443\t\t\t\tapi.app.org\t\t\t\t20\n"
        if "/proc/net/tcp" in args[-1]:
            started = [c[1] for c in calls if c[0] == "start" and c[1] not in probes]
            state["asked"] = state.get("asked", 0) + 1
            ready = bool(started) and state["asked"] > state.get("slow", 0)
            return " 0: 0B00007F:8D3B 00000000:0000 0A x\n" + " 1: 00000000:1538 00000000:0000 0A x\n" * ready
        if "iptables" in args:
            return "  3 123 DROP all -- * * 0.0.0.0/0 192.168.0.0/16\n 2 2 DROP tcp -- * * x y multiport"
        return ""

    monkeypatch.setattr(recorder.time, "sleep", lambda _: None)
    monkeypatch.setattr(recorder, "docker", fake)
    monkeypatch.setattr(recorder.time, "time", lambda: 5000)  # Docker may run on a machine with another clock
    return state


def test_isolation_and_cleanup(engine):
    image = {"name": "app", "ref": "app:1", "env": {"K": "V"}, "volumes": ["/data"], "needs": [{"ref": "db"}]}
    seen = []
    result, = recorder.record([image], 0, lambda *args: seen.append(args))
    assert set(result) == {
        "format", "image", "ref", "digest", "version", "released", "recorded", "minutes", "arch", "end",
        "settings", "sites", "asked_only", "blocked_packets", "listening",
    }
    assert result["digest"] == DIGEST and result["version"] == "1-" + DIGEST[7:19]  # "1" stays the same for years
    assert result["settings"] == {"env": {"K": "V"}, "volumes": ["/data"], "command": []}
    assert result["blocked_packets"] == {"192.168.0.0/16": 3, "mail and file sharing": 2}
    assert result["sites"]["app.org"]["api.app.org"]["answered"]
    assert len(seen) == 1
    probe, db, app = [c for c in engine["calls"] if c[0] == "create"]
    assert {"NET_ADMIN", "1.1.1.1", "--dns-search", ".", "net.ipv6.conf.all.disable_ipv6=1"} <= set(probe)
    assert "-v" not in probe and "--mount" not in probe
    for part in (db, app):
        assert {"container:" + engine["ids"][0], "768m", "1.5", "128", "1024", "800", "who-dialed=record"} <= set(part)
    assert db[-1] == "db" and {"K=V", "/data"} <= set(app)
    assert engine["calls"][-1] == ("rm", "-f", "-v", *reversed(engine["ids"]))


def test_image_waits_for_its_companion(engine):
    engine["slow"] = 4
    recorder.record([{"name": "app", "ref": "app:1", "needs": [{"ref": "db"}]}], 0, lambda *_: None)
    _, db, app = engine["ids"]
    calls = engine["calls"]
    between = calls[calls.index(("start", db)):calls.index(("start", app))]
    # One question finds nothing before it starts, three while it starts, one when it is ready, one before the image.
    assert len([c for c in between if "/proc/net/tcp" in c[-1]]) == 5


def test_companion_that_never_listens(engine):
    engine["slow"] = 10_000
    with pytest.raises(RuntimeError, match="db did not open a port"):
        recorder.record([{"name": "app", "ref": "app:1", "needs": [{"ref": "db"}]}], 0, lambda *_: None)
    assert engine["calls"][-1][0] == "rm"


def test_both_started_before_polling(engine, monkeypatch):
    ticks = iter([0, 0, 0, 0, 0, 5, 5, 5, 5, 5])
    monkeypatch.setattr(recorder.time, "monotonic", lambda: next(ticks, 5))
    monkeypatch.setattr(recorder.time, "sleep", lambda _: None)
    seen = []
    results = recorder.record([{"name": "app", "ref": "app:1"}, {"name": "app", "ref": "app:2"}],
                              0.08, lambda *args: seen.append(args))
    calls = engine["calls"]
    assert len(results) == len(seen) == 2
    assert max(i for i, c in enumerate(calls) if c[0] == "start") < min(i for i, c in enumerate(calls) if "tshark" in c)


def test_a_name_is_told_when_it_is_certain(engine, monkeypatch):
    """Between the first packet and the greeting only the last name of the address is known. It can be another one."""
    ticks = iter([0, 0, 1, 2, 3, 4, 99])
    monkeypatch.setattr(recorder.time, "monotonic", lambda: next(ticks, 99))
    lookup = "".join(f"100\t1.1.1.1\t53\t\t\t{name}\n100\t9.9.9.9\t\t\tTrue\t{name}\t8.8.8.8\n"
                     for name in ("api.app.org", "other.net"))
    first = lookup + "101\t8.8.8.8\t\t443\t\t\t\t\t\t\t\t0\t0\n101\t7.7.7.7\t\t443\t\t\t\t\t\t\t\t0\t1\n"
    engine["captures"] = [first, first + "102\t8.8.8.8\t\t443\t\t\t\tapi.app.org\t\t\t\t20\t0\n"]
    told = []
    result, = recorder.record([{"name": "app", "ref": "app:1"}], 1, lambda index, host, entry: told.append(host))
    assert sorted(told) == ["7.7.7.7", "api.app.org"]
    assert {h for hosts in result["sites"].values() for h in hosts} == set(told)


def test_interrupted_keeps_contacts(engine):
    engine["interrupt"] = True
    result, = recorder.record([{"name": "app", "ref": "app:1"}], 15, lambda *args: None)
    assert result["sites"] and engine["calls"][-1][0] == "rm"


def test_self_stop_and_setup_failure(engine):
    engine["status"] = "exited"
    with pytest.raises(RuntimeError, match="last line"):
        recorder.record([{"name": "app", "ref": "app:1"}], 15, lambda *args: None)
    assert engine["calls"][-1][0] == "rm"
    engine["ids"].clear()
    engine["fail"] = True
    with pytest.raises(RuntimeError, match="create failed"):
        recorder.record([{"name": "app", "ref": "app:1"}], 15, lambda *args: None)
    assert engine["calls"][-1] == ("rm", "-f", "-v", engine["ids"][0])


@pytest.mark.parametrize(("message", "hint"), [("permission denied", "permission"),
                                              ("Cannot connect to the Docker daemon", "not running")])
def test_docker_errors(monkeypatch, message, hint):
    def fail(args, **kwargs):
        assert args == ["docker", "info"] and not kwargs.get("shell")
        return docker.subprocess.CompletedProcess(args, 1, b"", message.encode())

    monkeypatch.setattr(docker.subprocess, "run", fail)
    with pytest.raises(RuntimeError, match=hint):
        docker.docker("info")


def test_pinned_update(engine):
    meta = {"version": "1.2.0", "digest": DIGEST, "released": "2026-01-02"}
    result, = recorder.record([{"name": "app", "ref": "app:latest", "meta": meta}], 0, lambda *_: None)
    assert result["ref"] == "app:latest" and result["version"] == "1.2.0"
    assert any(c[0] == "create" and c[-1] == "app@" + DIGEST for c in engine["calls"])


def test_failed_cleanup_does_not_hide_the_first_error(engine, monkeypatch, capsys):
    fake = recorder.docker

    def stuck(*args, **options):
        if args[0] == "rm":
            raise RuntimeError("docker rm failed: removal is already in progress")
        return fake(*args, **options)

    monkeypatch.setattr(recorder, "docker", stuck)
    engine["status"] = "exited"
    with pytest.raises(RuntimeError, match="last line"):
        recorder.record([{"name": "app", "ref": "app:1"}], 15, lambda *_: None)
    said = capsys.readouterr().err
    assert "already in progress" in said and all(cid[:12] in said for cid in engine["ids"])


def test_interrupted_final_read(engine):
    engine["interrupt"] = True
    result, = recorder.record([{"name": "app", "ref": "app:1"}], 0, lambda *_: None)
    assert result["end"] == "interrupted"
    assert result["sites"] and engine["calls"][-1][0] == "rm"


def test_interrupted_during_create_recovers_only_own_ids(engine, monkeypatch):
    fake = recorder.docker
    extra = "c" * 64

    def interrupt(*args, **options):
        if args[0] == "create" and engine["ids"]:
            raise KeyboardInterrupt
        if args[0] == "ps":
            assert args[-1].startswith("label=who-dialed.run=")
            return extra + "\n--bad"
        return fake(*args, **options)

    monkeypatch.setattr(recorder, "docker", interrupt)
    with pytest.raises(KeyboardInterrupt):
        recorder.record([{"name": "app", "ref": "app:1"}], 1, lambda *_: None)
    assert engine["calls"][-1] == ("rm", "-f", "-v", extra, engine["ids"][0])


def test_docker_log_streams_and_missing_executable(monkeypatch):
    def run(args, **options):
        options["stdout"].write(b"app\n")
        options["stderr"].write(b"listening on eth0\n")
        return docker.subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(docker.subprocess, "run", run)
    assert docker.docker("logs", "probe").splitlines() == ["app", "listening on eth0"]

    def missing(*args, **options):
        raise FileNotFoundError

    monkeypatch.setattr(docker.subprocess, "run", missing)
    with pytest.raises(RuntimeError, match="Install Docker"):
        docker.docker("info")


def test_the_probe_image_has_a_name(engine):
    """Without one, every run could leave another unnamed image behind. And the container is created from the name,
    because a second recording may build the same image again meanwhile, which takes the ID away."""
    recorder.record([{"name": "app", "ref": "app:1"}], 0, lambda *_: None)
    build = next(call for call in engine["calls"] if call[0] == "build")
    assert build[build.index("-t") + 1] == "who-dialed/probe"
    probe = next(call for call in engine["calls"] if "NET_ADMIN" in call)
    assert probe[-1] == "who-dialed/probe"


def test_says_what_it_is_waiting_for(engine):
    images = [{"name": "app", "ref": "app:1", "needs": [{"ref": "db"}]}]
    said = []
    recorder.record(images, 1, lambda *_: engine.update(interrupt=True), said.append)
    assert said[:4] == ["Getting the probe ready.", "Getting db ready.", "Getting app:1 ready.",
                        "Recording for 1 minute. Ctrl+C ends it early and keeps what was found."]
    said.clear()
    recorder.record([{"name": "app", "ref": "app:1"}], 0.5, lambda *_: engine.update(interrupt=True), said.append)
    assert said[2].startswith("Recording for 0.5 minutes.")


def test_the_ports_the_image_opened(engine):
    """An image that failed to start contacts nobody. That must not look like a quiet release."""
    said = []
    result, = recorder.record([{"name": "app", "ref": "app:1"}], 0, lambda *_: None, said.append)
    assert result["listening"] == [5432]
    assert not any("opened no port" in line for line in said)
    engine["slow"] = 99
    result, = recorder.record([{"name": "app", "ref": "app:1"}], 0, lambda *_: None, said.append)
    assert result["listening"] == []
    assert said[-1] == "app:1 opened no port. It may not have started properly."


def test_a_port_of_the_companion_is_not_one_of_the_image(engine):
    image = {"name": "app", "ref": "app:1", "needs": [{"ref": "db"}]}
    result, = recorder.record([image], 0, lambda *_: None)
    assert result["listening"] == []


def test_every_image_of_the_list_is_accepted():
    listed = tomllib.loads((Path(__file__).parents[1] / "images.toml").read_text(encoding="utf-8"))["image"]
    assert len(listed) > 100
    refused = []
    for image in listed:
        for part in [image, *image.get("needs", [])]:
            try:
                recorder.validate(part)
            except ValueError as error:
                refused.append(f"{image['name']}: {error}")
    assert not refused


@pytest.mark.parametrize("key", ["", "-e", "A=B", "A B", "1A", "A\n", ".a"])
def test_a_setting_needs_a_plain_name(key):
    with pytest.raises(ValueError):
        recorder.validate({"ref": "app:1", "env": {key: "x"}})
