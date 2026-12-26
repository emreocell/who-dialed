"""What must hold for the published recordings and the list of images."""
import json
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LISTED = {i["name"]: i for i in tomllib.loads((ROOT / "images.toml").read_text(encoding="utf-8"))["image"]}
DATA = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((ROOT / "data").glob("*/*.json"))]


def test_every_recording_belongs_to_a_listed_image():
    assert {r["image"] for r in DATA} <= LISTED.keys()


def test_every_recorded_image_came_up():
    """An image that did not start contacts nobody. An open port shows that it did."""
    assert not [(r["image"], r["version"]) for r in DATA
                if not r.get("listening") and LISTED[r["image"]].get("listens", True)]


def test_companions_contact_nobody():
    """A companion shares the network of the image, so its contacts would be taken for those of the image."""
    contacts = {}
    for r in DATA:
        contacts.setdefault(r["ref"].partition(":")[0], set()).update(r["sites"])
    companions = {part["ref"].partition(":")[0] for image in LISTED.values() for part in image.get("needs", [])}
    assert companions
    assert not {c: contacts.get(c, "was never recorded") for c in companions if contacts.get(c) != set()}
