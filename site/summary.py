"""What a set of new recordings changes, as text for a pull request: python summary.py BEFORE.json AFTER.json"""
import json
import sys
from pathlib import Path


def code(text):
    """Recorded text comes from strangers: keep it inside a code span."""
    return "`" + " ".join(str(text).replace("`", " ").split()) + "`"


def summary(before, after):
    known = [json.dumps(change, sort_keys=True) for change in before["changes"]]
    lines = []
    for change in after["changes"]:
        if json.dumps(change, sort_keys=True) in known:
            continue
        verb, end = ("contacts", "did not") if change["what"] == "new" else ("no longer contacts", "did")
        hosts = ", ".join(map(code, change["hosts"]))
        lines.append(f"- {code(change['image'])} {code(change['version'])} {verb} {code(change['site'])} ({hosts}). "
                     f"{code(change['before'])} {end}.")
    recorded = {(image["image"], release["version"]) for image in before["images"] for release in image["releases"]}
    added = [(image["image"], release["version"], release["sites"]) for image in after["images"]
             for release in image["releases"] if (image["image"], release["version"]) not in recorded]
    text = ["Recorded automatically, each release for 15 minutes without a user.", "",
            *(lines or ["No recorded release contacts a site that the one before did not, or the reverse."])]
    if added:
        text += ["", "Added:", "", *(f"- {code(name)} {code(version)}: {', '.join(map(code, sites)) or 'nobody'}"
                                     for name, version, sites in added)]
    if lines or any(sites for *_, sites in added):
        text += ["", "Before merging: a site without a line in `reasons/` is shown with the words \"No explanation yet\"."]
    return "\n".join([*text, ""])


if __name__ == "__main__":
    print(summary(*(json.loads(Path(path).read_text(encoding="utf-8")) for path in sys.argv[1:3])))
