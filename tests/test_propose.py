"""The script that publishes recordings or opens a pull request with them, with a local repository as GitHub and a stand-in for gh."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
GH = """#!/bin/sh
case "$2" in
  list) while [ "$1" != --jq ]; do shift; done; jq -r "$2" "$STATE/open" ;;
  create) [ ! -f "$STATE/forbidden" ] || exit 1; echo "$OURS" > "$STATE/open"; echo create >> "$STATE/calls" ;;
  edit) echo "edit $3" >> "$STATE/calls" ;;
  run) echo "run $3" >> "$STATE/calls" ;;
esac
"""
FORK = '{"number": 7, "isCrossRepository": true}'
OURS = '[{"number": 9, "isCrossRepository": false}, ' + FORK + "]"
posix = pytest.mark.skipif(os.name == "nt" or not shutil.which("jq"), reason="needs a POSIX shell and jq")


def git(folder, *args):
    return subprocess.run(["git", *args], cwd=folder, check=True, capture_output=True, text=True).stdout


def recording(folder, version, sites=()):
    path = folder / "app" / f"{version}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "format": 1, "image": "app", "ref": "acme/app:1", "digest": "sha256:" + version[0] * 64, "version": version,
        "released": f"2026-12-0{version[0]}", "recorded": "2026-12-20T00:00:00Z", "minutes": 15, "arch": "amd64",
        "end": "running", "settings": {"env": {}, "volumes": [], "command": []}, "asked_only": {}, "blocked_packets": {},
        "sites": {s: {s: {"first_s": 1, "ports": ["tcp/443"], "named_by": ["dns"], "answered": True,
                               "packets": 2, "requests": []}} for s in sites},
    }))


@pytest.fixture
def hub(tmp_path, monkeypatch):
    """A repository with one recording on main. day(...) is one run of the job with the given artifacts."""
    state, bare, seed = tmp_path / "state", tmp_path / "hub.git", tmp_path / "seed"
    (state / "bin").mkdir(parents=True)
    (state / "open").write_text(f"[{FORK}]")  # a stranger's branch has the same name
    (state / "bin/gh").write_text(GH)
    (state / "bin/gh").chmod(0o755)
    for name, value in {"STATE": state, "OURS": OURS, "PATH": f"{state / 'bin'}:{os.environ['PATH']}",
                        "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org",
                        "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.org"}.items():
        monkeypatch.setenv(name, str(value))
    for part in ("site", "tools", "who_dialed"):
        shutil.copytree(ROOT / part, seed / part, ignore=shutil.ignore_patterns("out", "__pycache__"))
    (seed / "reasons").mkdir()
    (seed / "images.toml").write_text("")
    recording(seed / "data", "1.0")
    git(tmp_path, "init", "--bare", "-b", "main", str(bare))
    git(seed, "init", "-b", "main")
    git(seed, "add", ".")
    git(seed, "commit", "-m", "start")
    git(seed, "push", str(bare), "main")

    class Hub:
        folder, days = bare, 0

        def day(self, version, sites=(), artifact="recording-app", check=True):
            self.days += 1
            work = tmp_path / f"day{self.days}"
            git(tmp_path, "clone", "--depth", "1", f"file://{bare}", str(work))
            recording(work / "new" / artifact, version, sites)
            done = subprocess.run(["bash", "tools/propose.sh"], cwd=work, check=check, capture_output=True, text=True)
            self.status = done.returncode
            body = work / "body.md"
            return done.stdout + done.stderr + (body.read_text() if body.exists() else "")

        def files(self, branch="recordings"):
            return git(bare, "ls-tree", "-r", "--name-only", branch, "data").split()

        def calls(self):
            return (state / "calls").read_text().splitlines() if (state / "calls").exists() else []

    Hub.state = state
    return Hub()


@posix
def test_a_release_that_changes_nothing_goes_to_the_site(hub):
    hub.day("2.0")
    assert hub.files("main") == ["data/app/1.0.json", "data/app/2.0.json"]
    assert hub.calls() == ["run pages.yml"]  # a push of the job itself starts no workflow
    assert not git(hub.folder, "branch", "--list", "recordings")


@posix
def test_a_failed_commit_or_push_is_an_error(hub, monkeypatch):
    (hub.folder / "hooks/pre-receive").write_text("#!/bin/sh\nexit 1\n")
    (hub.folder / "hooks/pre-receive").chmod(0o755)
    hub.day("2.0", check=False)
    assert hub.files("main") == ["data/app/1.0.json"] and hub.status and not hub.calls()
    monkeypatch.setenv("GIT_COMMITTER_NAME", "")
    hub.day("2.0", ["a.org"], check=False)
    assert hub.status and not hub.calls()


@posix
def test_one_pull_request_collects_the_changes(hub):
    assert "`app` `2.0`" in hub.day("2.0", ["a.org"])
    body = hub.day("3.0", ["b.org"])
    assert "`app` `2.0`: `a.org`" in body and "`app` `3.0`: `b.org`" in body, "the text covers the whole pull request"
    assert hub.files() == ["data/app/1.0.json", "data/app/2.0.json", "data/app/3.0.json"]
    assert hub.files("main") == ["data/app/1.0.json"]
    assert hub.calls() == ["create", "edit 9"]

    hub.day("4.0")  # goes to main, which is ahead of the pull request from now on
    body = hub.day("5.0", ["c.org"])
    assert "`app` `5.0` contacts `c.org` (`c.org`). `4.0` did not." in body
    assert "`4.0`:" not in body, "it is on main already"
    assert hub.files("main") == ["data/app/1.0.json", "data/app/4.0.json"]
    assert hub.calls() == ["create", "edit 9", "run pages.yml", "edit 9"]

    (hub.state / "open").write_text("[]")  # closed without merging: the next one starts from main
    hub.day("6.0", ["d.org"])
    assert hub.files() == ["data/app/1.0.json", "data/app/4.0.json", "data/app/6.0.json"]
    assert hub.calls()[-1] == "create"


@posix
def test_a_job_can_only_add_recordings_of_its_own_image(hub):
    said = hub.day("1.0", ["changed.org"])  # there is a recording of 1.0 already
    assert "::warning::data/app/1.0.json is there already" in said
    hub.day("2.0", artifact="recording-other")
    assert not hub.calls()
    assert hub.files("main") == ["data/app/1.0.json"]
    assert not git(hub.folder, "branch", "--list", "recordings")


@posix
def test_an_unknown_layout_is_an_error(hub):
    """A single artifact is unpacked without a folder of its own. Ignoring it would lose the recording."""
    said = hub.day("2.0", artifact=".", check=False)
    assert "::error::" in said and not hub.calls()


def test_the_job_that_publishes_starts_from_the_newest_main():
    """Recording takes a while. What was pushed meanwhile would make the push of the job fail."""
    flow = (ROOT / ".github/workflows/record.yml").read_text(encoding="utf-8")
    assert "ref: main" in flow.split("\n  propose:\n")[1]


def test_there_is_always_a_second_artifact():
    """See above: with the plan among them, every recording gets its folder."""
    flow = (ROOT / ".github/workflows/record.yml").read_text(encoding="utf-8")
    plan, propose = (flow.split(f"\n  {job}:\n")[1] for job in ("plan", "propose"))
    assert "upload-artifact" in plan.split("\n  record:\n")[0]
    assert "pattern:" not in propose and "merge-multiple" not in propose


@posix
def test_says_which_setting_is_missing(hub):
    (hub.state / "forbidden").touch()
    said = hub.day("2.0", ["a.org"], check=False)
    assert "::error::" in said and "Allow GitHub Actions to create and approve pull requests" in said


@posix
def test_action_reads_options_on_several_lines(tmp_path):
    (tmp_path / "python3").write_text('#!/bin/sh\nprintf "%s|" "$@"\n')
    (tmp_path / "python3").chmod(0o755)
    done = subprocess.run(
        ["bash", str(ROOT / "tools/action.sh")], check=True, capture_output=True, text=True,
        env={"PATH": f"{tmp_path}:{os.environ['PATH']}", "OLD": "app:1", "NEW": "app:2", "MINUTES": "15",
             "ALLOW": "a.org b.org", "OPTIONS": "-e MODE=demo\n-e GLOB=*\n--volume /data\n"})
    assert done.stdout.strip() == ("-P|-m|who_dialed|compare|app:1|app:2|--minutes|15|-e|MODE=demo|-e|GLOB=*|"
                                   "--volume|/data|--allow|a.org|--allow|b.org|")
