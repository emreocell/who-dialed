import argparse
import signal
import sys
from pathlib import Path

from . import collection, recorder
from .compare import compare
from .packets import clean
from .registry import component, split_ref
from .sites import site


def _print(text, *, error=False):
    print(clean(text, 4096), file=sys.stderr if error else sys.stdout, flush=True)


def _error(text):
    _print(text, error=True)


def _parse(argv):
    parser = argparse.ArgumentParser(prog="who-dialed", description="Record the sites container images contact.")
    commands = parser.add_subparsers(dest="action", required=True)
    for action in ("record", "compare", "update"):
        usage = "[-- COMMAND ...] overrides the image command." if action != "update" else None
        sub = commands.add_parser(action, allow_abbrev=False, epilog=usage)
        sub.add_argument("--minutes", type=float, default=15.0)
        if action == "update":
            sub.add_argument("--images", type=Path, default=Path("images.toml"))
            sub.add_argument("--data", type=Path, default=Path("data"))
            sub.add_argument("--only", action="append", default=[], metavar="NAME")
            sub.add_argument("--limit", type=int)
            sub.add_argument("--dry-run", action="store_true")
        else:
            for name in (["IMAGE"] if action == "record" else ["OLD", "NEW"]):
                sub.add_argument(name)
            sub.add_argument("-e", action="append", metavar="K=V", default=[])
            sub.add_argument("--volume", action="append", metavar="PATH", default=[])
            sub.add_argument("--memory", default="1g")
            sub.add_argument("--json", type=Path, metavar="FILE")
        if action == "compare":
            sub.add_argument("--allow", action="append", metavar="SITE", default=[],
                             help="a new contact with this site is shown, but does not count as a failure")
    command = []
    if "--" in argv:
        index = argv.index("--")
        argv, command = argv[:index], argv[index + 1:]
    if any(len(v) > 8192 or clean(v, 8192) != v for v in argv):
        raise ValueError("Invalid or oversized option")
    args = parser.parse_args(argv)
    if not 0 < args.minutes <= 525600:
        raise ValueError("Use a positive duration of at most one year.")
    if args.action == "update":
        if command or (args.limit is not None and args.limit < 1):
            raise ValueError("Use a positive --limit and no command for update.")
        return args, []

    env = {}
    for setting in args.e:
        key, equal, value = setting.partition("=")
        if not equal:
            raise ValueError("Use -e KEY=value.")
        env[key] = value
    images = []
    for ref in ([args.IMAGE] if args.action == "record" else [args.OLD, args.NEW]):
        name = component(split_ref(ref)[0].split("/")[-1])
        image = {"name": name, "ref": ref, "env": env, "volumes": args.volume,
                 "command": command, "memory": args.memory}
        recorder.validate(image)
        images.append(image)
    return args, images


def _end(*_):
    """The recorder removes its containers when it is interrupted. A plain SIGTERM would leave them behind."""
    raise KeyboardInterrupt


def main(argv=None):
    for name in ("SIGTERM", "SIGHUP"):  # a cancelled job, a closed terminal
        number = getattr(signal, name, None)  # Windows has no SIGHUP
        if number and signal.getsignal(number) != signal.SIG_IGN:  # nohup asks to go on
            signal.signal(number, _end)
    try:
        args, images = _parse(sys.argv[1:] if argv is None else argv)
    except SystemExit as exc:
        return exc.code
    except ValueError as exc:
        _error(exc)
        return 2

    def live(index, host, contact):
        minutes, seconds = divmod(contact["first_s"], 60)
        prefix = ("old " if index == 0 else "new ") if len(images) == 2 else ""
        status = {True: "answered", False: "attempted", None: "unknown"}[contact["answered"]]
        ports = ", ".join(contact["ports"])
        _print(f"{prefix}{minutes:3}:{seconds:02}  {host:30} {ports:10} {status}")

    try:
        if args.action == "update":
            return collection.update(args, _print, _error)
        results = recorder.record(images, args.minutes, live, _error)
        if args.json:
            collection.write(args.json, results[0] if len(results) == 1 else dict(zip(("old", "new"), results)))
        silent, *more = sorted(results, key=lambda result: bool(result.get("listening")))
        if more and more[0].get("listening") and not silent["listening"]:
            raise RuntimeError(f"{silent['ref']} opened no port, {more[0]['ref']} did. It may not have started properly, "
                               "so the two are not compared.")
        if len(results) == 1:
            groups = {"Sites": results[0]["sites"]}
        else:
            groups = compare(*results)
        allowed = {site(host) for host in getattr(args, "allow", [])}
        for title, sites in groups.items():
            _print(f"{'Unchanged' if title == 'same' else title.title()} ({len(sites)})")
            for name, hosts in sites.items():
                mark = "  (allowed)" if title == "new" and name in allowed else ""
                _print(f"  {name}  {', '.join(hosts)}{mark}")
        return 3 if groups.get("new", {}).keys() - allowed else 0
    except KeyboardInterrupt:
        _error("Recording interrupted.")
        return 130
    except collection.ERRORS as exc:
        _error(exc)
        return 1
