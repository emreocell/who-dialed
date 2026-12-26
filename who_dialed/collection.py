import json
import tempfile
import tomllib
from datetime import UTC, date, datetime
from http.client import HTTPException
from pathlib import Path

from . import recorder, registry
from .compare import compare
from .registry import component

ERRORS = (OSError, TypeError, ValueError, RuntimeError, HTTPException)


def write(path, result):
    data = json.dumps(result, indent=2, allow_nan=False) + "\n"
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8", newline="\n") as file:
        temp = Path(file.name)
        try:
            file.write(data)
            file.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def _recordings(folder):
    for file in sorted(folder.glob("*.json")):
        if file.is_symlink() or file.stat().st_size > 32 * 1024 * 1024:
            raise ValueError("Unsafe or oversized recording")
        item = json.loads(file.read_bytes())
        if (not isinstance(item, dict) or not isinstance(item.get("sites"), dict)
                or any(not isinstance(hosts, dict) for hosts in item["sites"].values())):
            raise TypeError(f"Invalid sites in {file.name}. Check the previous recording.")
        yield item


def _previous(recordings, released):
    previous, latest = None, ("", "")
    for item in recordings:
        when = item.get("released") or item.get("recorded", "")
        order = when, str(item.get("recorded", ""))  # there can be several builds of one day
        if isinstance(when, str) and (not released or when[:10] <= released) and order >= latest:
            latest, previous = order, item
    return previous


def update(args, report, error):
    if args.images.stat().st_size > 1024 * 1024:
        raise ValueError("Image list is too large")
    with args.images.open("rb") as file:
        images = tomllib.load(file).get("image")
    if not isinstance(images, list) or not all(isinstance(i, dict) and isinstance(i.get("name"), str) for i in images):
        raise ValueError("Use [[image]] with name and ref in the image list.")
    names = [item["name"] for item in images]
    if len(set(names)) != len(names):
        raise ValueError("Image names must be unique.")
    if set(args.only) - set(names):
        raise ValueError("Unknown --only name. Check the image list.")

    failed, count = False, 0
    for image in images:
        name = image["name"]
        if args.only and name not in args.only:
            continue
        if count == args.limit:
            break
        try:
            folder = args.data / component(name)
            if folder.is_symlink() or folder.resolve().parent != args.data.resolve():
                raise ValueError("Unsafe image directory")
            needs = image.get("needs", [])
            if not isinstance(needs, list) or len(needs) > 32:
                raise ValueError("Expected a list of companion images")
            for part in [*needs, image]:
                if not isinstance(part, dict) or "ref" not in part or "meta" in part:
                    raise ValueError("Each image and companion needs a ref and no internal metadata.")
                recorder.validate(part)
            recordings = list(_recordings(folder))
            newest = max((item.get("recorded", "")[:10] for item in recordings), default="")
            pause = image.get("every_days", 0)  # for images with a new build every day
            if pause and newest and (datetime.now(UTC).date() - date.fromisoformat(newest)).days < pause:
                continue
            if registry.current_digest(image["ref"]) in [item.get("digest") for item in recordings]:
                continue
            meta = registry.resolve(image["ref"])
            version = component(meta["version"])
            path = folder / (version + ".json")
            if path.is_symlink():
                raise ValueError("Unsafe recording path")
            if path.is_file():
                report(f"{name} {version} has a new build. A release is recorded once.")
                continue
            count += 1
            if args.dry_run:
                report(f"Would record {name} {version}")
                continue
            previous = _previous(recordings, meta["released"])
            report(f"Recording {name} {version}")
            result, = recorder.record([{**image, "meta": meta}], args.minutes, lambda *_: None)
            if result["end"] == "interrupted":
                raise KeyboardInterrupt
            if image.get("listens", True) and not result["listening"]:
                raise RuntimeError(f"{version} opened no port. It may not have started properly, so it is not recorded. "
                                   "Set listens = false for an image that opens none.")
            changes = compare(previous, result)["new"] if previous else {}
            folder.mkdir(parents=True, exist_ok=True)
            write(path, result)
            if previous:
                report(f"{name} {version} new sites: " + (", ".join(changes) or "none"))
        except ERRORS as exc:
            failed = True
            error(f"{name}: {exc}")
    return int(failed)
