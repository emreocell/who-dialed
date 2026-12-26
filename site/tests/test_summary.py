import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import summary


def index(*changes, **releases):
    """releases: the recorded releases of each image with their sites."""
    return {"images": [{"image": name, "releases": [{"version": v, "sites": sites} for v, sites in found.items()]}
                       for name, found in releases.items()], "changes": list(changes)}


def change(what="new", site="b.org", version="2", image="app"):
    return {"image": image, "what": what, "site": site, "hosts": ["x." + site], "version": version, "before": "1"}


class Summary(unittest.TestCase):
    def test_names_only_what_this_run_added(self):
        old, new = change(site="old.org"), change()
        text = summary.summary(index(old), index(old, new, change("gone", "c.org")))
        self.assertIn("- `app` `2` contacts `b.org` (`x.b.org`). `1` did not.", text)
        self.assertIn("- `app` `2` no longer contacts `c.org` (`x.c.org`). `1` did.", text)
        self.assertNotIn("old.org", text)

    def test_says_so_when_nothing_changed(self):
        text = summary.summary(index(app={"1": []}), index(app={"1": [], "2": []}))
        self.assertIn("No recorded release contacts a site that the one before did not", text)
        self.assertNotIn("Before merging", text)

    def test_lists_the_added_recordings(self):
        text = summary.summary(index(app={"1": []}), index(app={"1": [], "2": ["b.org"]}, other={"7": []}))
        self.assertIn("- `app` `2`: `b.org`\n- `other` `7`: nobody", text)
        self.assertNotIn("`app` `1`", text)
        self.assertIn("Before merging", text)

    def test_recorded_text_cannot_leave_its_code_span(self):
        text = summary.summary(index(), index(change(version="2`\n@everyone [x](http://evil)")))
        self.assertIn("`2 @everyone [x](http://evil)`", text)


if __name__ == "__main__":
    unittest.main()
