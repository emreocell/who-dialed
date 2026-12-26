import json
import signal
from datetime import UTC, datetime, timedelta

import pytest

from who_dialed import cli, collection, recorder, registry

DIGEST = "sha256:" + "a" * 64
META = {"version": "2.1.0", "digest": DIGEST, "released": "2026-05-10"}


@pytest.fixture
def calls(monkeypatch):
    seen = []

    def record(images, minutes, live, note=None):
        seen.append((images, minutes))
        return [{"sites": {image["ref"].split(":")[0]: {}}, "end": "running", "listening": [80], **image.get("meta", {})}
                for image in images]

    monkeypatch.setattr(recorder, "record", record)
    monkeypatch.setattr(registry, "resolve", lambda ref: META)
    monkeypatch.setattr(registry, "current_digest", lambda ref: "sha256:" + "b" * 64)
    return seen


def test_record_options(tmp_path, calls):
    out = tmp_path / "out.json"
    assert cli.main(["record", "demo:1", "-e", "A=b=c", "--volume", "/data", "--memory", "1g",
                     "--json", str(out), "--minutes", "2.5", "--", "go", "-v"]) == 0
    images, minutes = calls[0]
    assert minutes == 2.5
    assert images == [{"name": "demo", "ref": "demo:1", "env": {"A": "b=c"}, "memory": "1g",
                       "volumes": ["/data"], "command": ["go", "-v"]}]
    assert "demo" in json.loads(out.read_text())["sites"]


def test_compare(calls, capsys, tmp_path):
    assert cli.main(["compare", "app:1", "app:2"]) == 0
    out = tmp_path / "both.json"
    assert cli.main(["compare", "old", "new", "--json", str(out)]) == 3
    assert len(calls[0][0]) == 2 and calls[0][1] == 15
    assert set(json.loads(out.read_text())) == {"old", "new"}
    text = capsys.readouterr().out.lower()
    assert "new" in text and "gone" in text and "unchanged" in text


@pytest.mark.parametrize("args", [
    ["--minutes", "nan"], ["--minutes", "-1"], ["--volume", "/host:/container"],
    ["--volume", "relative"], ["-e", "HOME"], ["--volume", "C:\\secret"],
])
def test_usage(args, calls):
    assert cli.main(["record", "app", *args]) == 2
    assert calls == []


def test_error(monkeypatch, capsys):
    def fail(*args):
        raise RuntimeError("bad\x1b[31mthing")

    monkeypatch.setattr(recorder, "record", fail)
    assert cli.main(["record", "app"]) == 1
    assert "\x1b" not in capsys.readouterr().err


@pytest.fixture
def catalog(tmp_path):
    path = tmp_path / "images.toml"
    path.write_text('[[image]]\nname="a"\nref="app:latest"\n[[image]]\nname="b"\nref="bee:2"\n'
                    '[[image.needs]]\nref="redis:8"\n')
    return ["update", "--images", str(path), "--data", str(tmp_path / "data")]


def test_update_dry_run_and_filters(catalog, tmp_path, calls, capsys):
    assert cli.main([*catalog, "--dry-run", "--only", "b"]) == 0
    assert not calls and not (tmp_path / "data").exists()
    assert "2.1.0" in capsys.readouterr().out
    assert cli.main([*catalog, "--limit", "1"]) == 0
    assert (tmp_path / "data/a/2.1.0.json").exists()
    assert cli.main(catalog) == 0
    assert calls[1][0][0]["needs"][0]["ref"] == "redis:8"
    assert calls[1][0][0]["meta"] == META
    assert cli.main(catalog) == 0
    assert len(calls) == 2


def test_an_allowed_site_is_shown_but_does_not_fail(calls, capsys):
    assert cli.main(["compare", "old", "new", "--allow", "new"]) == 0
    assert "(allowed)" in capsys.readouterr().out
    assert cli.main(["compare", "old", "new", "--allow", "other.org"]) == 3
    assert cli.main(["record", "app:1", "--allow", "a.org"]) == 2, "one image has nothing to compare"


@pytest.mark.parametrize(("old", "new", "expected"), [([80], [], 1), ([80], [8080], 0), ([], [], 0), ([], [80], 1)])
def test_a_new_build_that_does_not_come_up_is_not_a_quiet_one(monkeypatch, capsys, old, new, expected):
    monkeypatch.setattr(recorder, "record", lambda *_: [
        {"ref": "app:1", "sites": {}, "listening": old}, {"ref": "app:2", "sites": {}, "listening": new}])
    assert cli.main(["compare", "app:1", "app:2"]) == expected
    silent, other = ("app:2", "app:1") if old else ("app:1", "app:2")
    assert (f"{silent} opened no port, {other} did" in capsys.readouterr().err) == bool(expected)


def test_a_host_allows_its_site(monkeypatch):
    monkeypatch.setattr(recorder, "record", lambda *_: [{"sites": {}}, {"sites": {"example.org": {"eu.example.org": {}}}}])
    assert cli.main(["compare", "app:1", "app:2", "--allow", "us.example.org"]) == 0


def test_update_continues_and_compares_by_date(catalog, tmp_path, calls, monkeypatch, capsys):
    def resolve(ref):
        if ref == "app:latest":
            raise ValueError("bad response")
        return META

    monkeypatch.setattr(registry, "resolve", resolve)
    folder = tmp_path / "data/b"
    folder.mkdir(parents=True)
    for name, date, sites in [("9", "2024-01-01", {"bee": {}}), ("1", "2025-01-01", {}),
                              ("3", "2026-06-01", {"bee": {}})]:
        (folder / f"{name}.json").write_text(json.dumps({"released": date, "sites": sites}))
    assert cli.main(catalog) == 1
    output = capsys.readouterr()
    assert "bad response" in output.err and "bee" in output.out
    assert (folder / "2.1.0.json").is_file()


def test_update_compares_with_the_last_of_two_builds_of_one_day(catalog, tmp_path, calls, capsys):
    folder = tmp_path / "data/b"
    folder.mkdir(parents=True)
    for name, hour, sites in [("8d5cfdc37a88", 10, {"bee": {}}), ("7cf4407d13de", 14, {})]:
        (folder / f"{name}.json").write_text(json.dumps(
            {"released": "2026-05-01", "recorded": f"2026-05-01T{hour}:00:00Z", "sites": sites}))
    assert cli.main([*catalog, "--only", "b"]) == 0
    assert "new sites: bee" in capsys.readouterr().out


def test_update_asks_for_metadata_only_when_the_digest_is_new(catalog, tmp_path, calls, monkeypatch):
    folder = tmp_path / "data/a"
    folder.mkdir(parents=True)
    (folder / "1.json").write_text(json.dumps({"digest": META["digest"], "released": "2025-01-01", "sites": {}}))
    monkeypatch.setattr(registry, "resolve", lambda ref: META if ref == "bee:2" else pytest.fail("counted request"))
    monkeypatch.setattr(registry, "current_digest", lambda ref: META["digest"])
    assert cli.main(catalog) == 0
    assert [run[0][0]["name"] for run in calls] == ["b"]


def test_a_rebuild_of_a_recorded_release_is_mentioned(catalog, tmp_path, calls, capsys):
    folder = tmp_path / "data/a"
    folder.mkdir(parents=True)
    (folder / "2.1.0.json").write_text(json.dumps({"digest": "sha256:" + "a" * 64, "sites": {}}))
    assert cli.main([*catalog, "--only", "a"]) == 0
    assert not calls and "has a new build" in capsys.readouterr().out


@pytest.mark.parametrize(("days_ago", "recorded"), [(3, False), (7, True)])
def test_a_daily_build_is_recorded_once_in_a_while(catalog, tmp_path, calls, days_ago, recorded):
    listed = tmp_path / "images.toml"
    listed.write_text('[[image]]\nname="a"\nref="app:nightly"\nevery_days=7\n')
    when = datetime.now(UTC) - timedelta(days=days_ago)
    (tmp_path / "data/a").mkdir(parents=True)
    (tmp_path / "data/a/1.json").write_text(json.dumps({"recorded": when.isoformat(), "sites": {}}))
    assert cli.main(catalog) == 0
    assert bool(calls) == recorded


@pytest.mark.parametrize("value", ["../bad", ".private", "a/b", "x\\z", "bad:", "a" * 300, "bad\x00", "CON"])
def test_path_components(value):
    with pytest.raises(ValueError):
        collection.component(value)


def test_invalid_previous_record_does_not_stop_others(catalog, tmp_path, calls):
    folder = tmp_path / "data/a"
    folder.mkdir(parents=True)
    (folder / "1.json").write_text('{"sites":{"app":null}}')
    assert cli.main(catalog) == 1
    assert (tmp_path / "data/b/2.1.0.json").exists()


def test_an_image_that_did_not_come_up_is_not_published(catalog, tmp_path, monkeypatch, calls, capsys):
    def record(images, *_):
        return [{"sites": {}, "end": "running", "listening": [], **images[0]["meta"]}]

    monkeypatch.setattr(recorder, "record", record)
    assert cli.main([*catalog, "--only", "a"]) == 1
    assert "opened no port" in capsys.readouterr().err
    assert not list(tmp_path.rglob("*.json"))
    listed = tmp_path / "images.toml"
    listed.write_text('[[image]]\nname="a"\nref="app:latest"\nlistens=false\n')
    assert cli.main(catalog) == 0
    assert (tmp_path / "data/a/2.1.0.json").is_file()


def test_partial_update_is_not_published(catalog, tmp_path, calls, monkeypatch):
    monkeypatch.setattr(recorder, "record", lambda *_: [{"end": "interrupted"}])
    assert cli.main(catalog) == 130
    assert not list(tmp_path.rglob("*.json"))


def test_print_contacts_and_summary(monkeypatch, capsys):
    def run(images, minutes, live, note):
        note("Getting app ready.")
        contact = {"first_s": 19, "ports": ["tcp/443"], "answered": True}
        live(0, "h.example.org", contact)
        return [{"sites": {"example.org": {"h.example.org": contact}}}]

    monkeypatch.setattr(recorder, "record", run)
    assert cli.main(["record", "app"]) == 0
    said = capsys.readouterr()
    assert said.err == "Getting app ready.\n"
    lines = said.out.splitlines()
    assert lines[0].split() == ["0:19", "h.example.org", "tcp/443", "answered"]
    assert lines[-1].split() == ["example.org", "h.example.org"]


ENDS = [getattr(signal, name) for name in ("SIGTERM", "SIGHUP") if hasattr(signal, name)]


@pytest.mark.parametrize("number", ENDS)
def test_a_request_to_end_is_an_interruption(monkeypatch, number):
    """Without this, the containers stay behind when a job is cancelled or the terminal is closed."""
    def run(*args):
        assert callable(signal.getsignal(number))
        signal.raise_signal(number)

    before = [signal.getsignal(end) for end in ENDS]
    monkeypatch.setattr(recorder, "record", run)
    try:
        assert cli.main(["record", "app"]) == 130
    finally:
        for end, handler in zip(ENDS, before, strict=True):
            signal.signal(end, handler)


def test_nohup_is_respected(monkeypatch):
    before = [signal.getsignal(end) for end in ENDS]
    monkeypatch.setattr(recorder, "record", lambda *_: [{"sites": {}}])
    try:
        signal.signal(ENDS[-1], signal.SIG_IGN)
        assert cli.main(["record", "app"]) == 0
        assert signal.getsignal(ENDS[-1]) == signal.SIG_IGN
    finally:
        for end, handler in zip(ENDS, before, strict=True):
            signal.signal(end, handler)
