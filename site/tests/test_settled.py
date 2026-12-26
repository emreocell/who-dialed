import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import settled
from test_build import contact, recording


class Settled(unittest.TestCase):
    """The recordings that go to the site without a person: they say what the one before said."""

    def app(self, version, sites=None, **more):
        return recording("app", version, sites, **{"ref": "acme/app:1", "listening": [80], "released": f"2026-12-0{version[0]}", **more})

    def settled(self, new, *old, name=""):
        """The files the script names for one new recording, when old is on the site."""
        with tempfile.TemporaryDirectory() as root:
            for folder, records in (("data", old), ("new", [new])):
                Path(root, folder, "app").mkdir(parents=True)
                for record in records:
                    Path(root, folder, "app", f"{name or record['version']}.json").write_text(json.dumps(record), encoding="utf-8")
            return settled.settled(Path(root, "data"), Path(root, "new"))

    def test_the_same_contacts_or_none(self):
        self.assertEqual(self.settled(self.app("2"), self.app("1")), ["app/2.json"])
        self.assertEqual(self.settled(self.app("2", {"a.org": ["x.a.org"]}), self.app("1", {"a.org": ["x.a.org"]})), ["app/2.json"])

    def test_a_person_looks_at_a_change(self):
        a = {"a.org": ["x.a.org"]}
        self.assertEqual(self.settled(self.app("2", a), self.app("1")), [], "a new site")
        self.assertEqual(self.settled(self.app("2"), self.app("1", a)), [], "a site that is gone")
        self.assertEqual(self.settled(self.app("2", {"a.org": ["y.a.org"]}), self.app("1", a)), [], "a new host of a known site")
        self.assertEqual(self.settled(self.app("3", a), self.app("1", a), self.app("2")), [], "the last one counts")
        self.assertEqual(self.settled(self.app("2", asked_only={"b.org": 1}), self.app("1")), [], "a new name looked up")
        self.assertEqual(self.settled(self.app("2", blocked_packets={"10.0.0.0/8": 1}), self.app("1")), [], "a blocked network")
        read = {"a.org": {"x.a.org": contact(requests=["GET /new"])}}
        self.assertEqual(self.settled(self.app("2", read), self.app("1", a)), [], "a request that can be read")

    def test_a_host_seen_in_an_earlier_release_is_known(self):
        x, y = {"a.org": ["x.a.org"]}, {"a.org": ["y.a.org"]}
        self.assertEqual(self.settled(self.app("3", x), self.app("1", x), self.app("2", y)), ["app/3.json"])

    def test_a_person_looks_at_what_cannot_be_compared(self):
        old = self.app("1")
        self.assertEqual(self.settled(self.app("2")), [], "the first recording")
        for what in ({"settings": {"env": {"A": "1"}}}, {"minutes": 5.0}, {"end": "exited 1"}, {"listening": []}, {"extra": "text"},
                     {"released": "2026-11-01"}, {"ref": "evil/app:1"}):
            self.assertEqual(self.settled({**self.app("2"), **what}, old), [], what)
        self.assertEqual(self.settled(self.app("2"), old, name="other"), [], "a file with the name of another version")
        self.assertEqual(self.settled(self.app("2", digest="sha256:\u202e"), old), [], "text that is not plain")


if __name__ == "__main__":
    unittest.main()
