"""Which new recordings say what the one before said, so that nobody has to look at them: python settled.py DATA NEW"""
import json
import sys
from pathlib import Path

from records import clean, in_order, load_records

SAME = ("format", "image", "ref", "arch", "settings", "minutes", "end")


def named(record):
    """Everything that a recording says about other computers."""
    hosts = {(site, host, *contact["requests"]) for site, found in record["sites"].items() for host, contact in found.items()}
    return hosts | set(record["asked_only"]) | set(record["blocked_packets"])


def settled(data, new):
    """The files below new, as IMAGE/VERSION.json. A new or missing contact, and all that is unusual, is left to a person."""
    known, found = load_records(data), []
    for path in sorted(new.glob("*/*.json")):
        record, old = json.loads(path.read_text(encoding="utf-8")), known.get(path.parent.name)
        if (old and record == clean(record) and record.keys() == old[-1].keys() and path.stem == record["version"]
                and all(record[key] == old[-1][key] for key in SAME)
                and bool(record.get("listening")) == bool(old[-1].get("listening"))
                and record["sites"].keys() == old[-1]["sites"].keys() and named(record) <= set().union(*map(named, old))
                and in_order([*old, record])[-1] is record):
            found.append(f"{path.parent.name}/{path.name}")
    return found


if __name__ == "__main__":
    print(*settled(Path(sys.argv[1]), Path(sys.argv[2])), sep="\n")
