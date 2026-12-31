import html
import json
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

SITE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SITE))
import build
import records

EVIL = '<img src=x onerror=alert(1)>"\'&\u202e\x07'


def contact(first_s=5, **more):
    return {"first_s": first_s, "ports": ["tcp/443"], "named_by": ["dns", "tls"], "answered": True, "packets": 4,
            "requests": [], **more}


def recording(image, version, sites=None, **more):
    sites = {s: (h if isinstance(h, dict) else {name: contact() for name in h}) for s, h in (sites or {}).items()}
    return {"format": 1, "image": image, "ref": f"acme/{image}:{version}", "digest": "sha256:" + "a" * 64,
            "version": version, "released": "", "recorded": "2026-12-26T00:32:53Z", "minutes": 15.0, "arch": "amd64",
            "end": "running", "settings": {}, "sites": sites, "asked_only": {}, "blocked_packets": {}, **more}


class Links(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.links, self.tags = [], []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        self.links += [v for k, v in attrs if k in ("href", "src")]


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.data, self.reasons, self.out = (self.root / n for n in ("data", "reasons", "out"))
        self.data.mkdir()
        self.reasons.mkdir()

    def record(self, *args, **more):
        entry = recording(*args, **more)
        folder = self.data / entry["image"]
        folder.mkdir(exist_ok=True)
        (folder / f"{len(list(folder.iterdir()))}.json").write_text(json.dumps(entry), encoding="utf-8")

    def reason(self, image, text):
        (self.reasons / f"{image}.toml").write_text(f'image = "{image}"\nchecked = "2026-12-20"\n{text}', encoding="utf-8")

    def build(self, *more):
        build.main([str(self.data), str(self.reasons), str(self.root / "images.toml"), str(self.out), *more])

    def page(self, name):
        return (self.out / name).read_text(encoding="utf-8")

    def words(self, name):
        """The visible text of a page, on one line."""
        text = re.sub(r"<[^>]+>", " ", self.page(name).split("<main", 1)[1].split("</main>")[0])
        return " ".join(html.unescape(text).split())


class Order(unittest.TestCase):
    def order(self, *pairs):
        found = records.in_order([recording("x", v, released=d) for v, d in pairs])
        return [r["version"] for r in found]

    def test_numbers_not_text(self):
        self.assertEqual(self.order(("v2.13.0-857-nightly", ""), ("v2.8.4", "")), ["v2.8.4", "v2.13.0-857-nightly"])
        self.assertEqual(self.order(("1.6.3-ls1000", ""), ("1.6.3-ls99", "")), ["1.6.3-ls99", "1.6.3-ls1000"])

    def test_candidate_comes_before_its_release(self):
        self.assertEqual(self.order(("3.0.0", ""), ("3.0.0-rc.2", ""), ("3.0.0-beta.9", "")),
                         ["3.0.0-beta.9", "3.0.0-rc.2", "3.0.0"])

    def test_release_dates_win(self):
        self.assertEqual(self.order(("2.9.9", "2026-05-01"), ("3.0.0", "2026-04-01")), ["3.0.0", "2.9.9"])

    def test_numbers_when_a_date_is_missing(self):
        self.assertEqual(self.order(("3.0.0", ""), ("2.9.9", "2026-05-01")), ["2.9.9", "3.0.0"])

    def test_builds_of_one_day_in_the_order_of_their_recordings(self):
        """An image without a version is named by its digest, which says nothing about its age."""
        for old, new in (("8d5cfdc37a88", "7cf4407d13de"), ("2-e4708eed80c0", "2-abc123456789")):
            found = records.in_order([{"version": v, "released": "2026-12-26", "recorded": f"2026-12-26T{hour}:00:00Z"}
                                      for v, hour in ((new, 14), (old, 10))])
            self.assertEqual([r["version"] for r in found], [old, new])
        self.assertEqual(self.order(("202612261234", ""), ("202612251234", "")), ["202612251234", "202612261234"])

    def test_absurd_number_does_not_stop_the_build(self):
        self.assertEqual(len(self.order(("9" * 9000, ""), ("1", ""))), 2)


class Changes(Case):
    def test_new_and_gone_by_site_with_hosts(self):
        self.record("app", "1.0", {"a.org": ["x.a.org"], "old.org": ["old.org"]})
        self.record("app", "1.1", {"a.org": ["y.a.org"], "new.org": ["one.new.org", "two.new.org"]})
        self.build()
        changes = json.loads(self.page("api/index.json"))["changes"]
        self.assertEqual([(c["what"], c["site"], c["hosts"], c["before"]) for c in changes],
                         [("new", "new.org", ["one.new.org", "two.new.org"], "1.0"), ("gone", "old.org", ["old.org"], "1.0")])

    def test_first_recording_is_not_a_change(self):
        self.record("app", "1.0", {"a.org": ["a.org"]})
        self.build()
        self.assertEqual(json.loads(self.page("api/index.json"))["changes"], [])
        self.assertNotIn('class="new"', self.page("index.html"))

    def test_says_that_the_setting_was_tried(self):
        self.record("app", "1.0", {"a.org": ["a.org"]})
        self.reason("app", '[[site]]\nsite="a.org"\nhosts=["a.org"]\noff_env={ QUIET = "1" }\noff_recorded="1.0"\n')
        self.build()
        self.assertIn("We recorded 1.0 with these lines. It did not contact a.org.", self.words("image/app.html"))
        self.reason("app", '[[site]]\nsite="a.org"\nhosts=["a.org"]\noff_env={ QUIET = "1" }\n')
        self.build()
        self.assertNotIn("We recorded", self.words("image/app.html"))

    def test_says_that_a_setting_without_environment_lines_was_tried(self):
        self.record("app", "1.0", {"a.org": ["a.org"]})
        self.reason("app", '[[site]]\nsite="a.org"\nhosts=["a.org"]\noff="Pass --quiet."\noff_recorded="1.0"\n')
        self.build()
        self.assertIn("Pass --quiet. We recorded 1.0 with this setting. It did not contact a.org.", self.words("image/app.html"))

    def test_new_names_the_recorded_release_that_did_not_have_it(self):
        """The recorded releases may be months apart, so "new in this release" would often be wrong."""
        self.record("app", "1.0", {"a.org": ["a.org"]})
        self.record("app", "1.9", {"a.org": ["a.org"], "b.org": ["b.org"]})
        self.build()
        for page in ("images.html", "image/app.html"):
            self.assertIn('b.org <strong class="new">not in 1.0</strong>', self.page(page))
            self.assertNotIn("new in this release", self.page(page))
        self.assertNotIn('a.org <strong class="new">', self.page("image/app.html"))
        self.assertIn("1.0 or before", self.words("images.html"))

    def test_since_without_a_version_number(self):
        self.record("app", "latest", {"a.org": ["a.org"]})
        self.build()
        self.assertEqual(json.loads(self.page("api/index.json"))["images"][0]["contacts"][0]["since"], "not known")

    def test_newest_first(self):
        for image, day in (("a", "2026-01-02"), ("b", "2026-03-02"), ("c", "2026-02-02")):
            self.record(image, "1", released="2025-01-01")
            self.record(image, "2", {"n.org": ["n.org"]}, released=day)
        self.build()
        self.assertEqual([c["image"] for c in json.loads(self.page("api/index.json"))["changes"]], ["b", "c", "a"])

    def test_different_lengths_are_stated(self):
        self.record("app", "1", minutes=5.0)
        self.record("app", "2", {"n.org": ["n.org"]})
        self.build()
        self.assertIn("5 and 15 minutes", self.words("changes.html"))

    def test_a_change_says_why(self):
        self.record("app", "1", {"old.org": ["old.org"], "same.org": ["same.org"]}, released="2026-01-01")
        self.record("app", "2", {"b.org": ["x.b.org"], "same.org": ["same.org"]}, released="2026-02-01")
        self.reason("app", '[[site]]\nsite="b.org"\nhosts=["x.b.org"]\nwhy="Looks for updates."\n'
                           '[[site]]\nsite="old.org"\nhosts=["old.org"]\nwhy="Sent numbers."\nstopped_note="It was removed."\n')
        self.build()
        words = self.words("changes.html")
        self.assertIn("Looks for updates.", words)
        self.assertIn("It was removed.", words)
        self.assertNotIn("Sent numbers.", words)
        self.assertIn("Looks for updates.", self.page("feed.xml"))

    def test_feed(self):
        self.record("app", "1", {"old.org": ["old.org"]})
        self.record("app", EVIL + "2", {"n.org": ["n.org"]})
        self.build()
        first = self.page("feed.xml")
        ns = {"a": "http://www.w3.org/2005/Atom"}
        feed = ET.fromstring(first)
        entries = feed.findall("a:entry", ns)
        self.assertEqual(len(entries), 2)
        self.assertEqual(len({e.find("a:id", ns).text for e in entries}), 2)
        for node in (feed, *entries):
            self.assertRegex(node.find("a:updated", ns).text, r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual(entries[0].find("a:link", ns).get("href"), "image/app.html")
        self.build()
        self.assertEqual(self.page("feed.xml"), first)


class Explanations(Case):
    def test_missing_explanation_is_said(self):
        self.record("app", "1", {"a.org": ["a.org"]})
        self.build()
        self.assertIn("No explanation yet", self.words("image/app.html"))
        self.assertIn("no explanation yet", self.words("images.html"))

    def test_no_setting_found_is_said_with_the_date(self):
        self.record("app", "1", {"a.org": ["a.org"]})
        self.reason("app", '[[site]]\nsite="a.org"\nhosts=["a.org"]\nwhy="Because."\noff=""\n')
        self.build()
        self.assertIn("We found no setting that turns it off (checked 2026-12-20).", self.words("image/app.html"))

    def test_note_about_a_setting_that_does_not_work(self):
        self.record("app", "1", {"a.org": ["a.org"]})
        self.reason("app", '[[site]]\nsite="a.org"\nhosts=["a.org"]\nwhy="Because."\noff=""\noff_note="X=1 is <ignored>."\n')
        self.build()
        self.assertIn("turns it off (checked 2026-12-20). X=1 is <ignored>.", self.words("image/app.html"))

    def test_blocks_of_one_site_go_to_their_hosts(self):
        self.record("app", "1", {"a.org": ["x.a.org", "y.a.org"]})
        self.reason("app", '[[site]]\nsite="a.org"\nhosts=["x.a.org"]\nwhy="For x."\noff="Do it by hand."\n'
                           '[[site]]\nsite="a.org"\nhosts=["y.a.org"]\nwhy="For y."\noff="Set it."\noff_env={ NO_Y = "1" }\n')
        self.build()
        contacts = json.loads(self.page("api/index.json"))["images"][0]["contacts"]
        self.assertEqual([(c["host"], c["off_env"], c["turn_off"]) for c in contacts],
                         [("x.a.org", {}, "by hand"), ("y.a.org", {"NO_Y": "1"}, "environment")])
        self.assertIn("NO_Y=1", self.page("image/app.html"))

    def test_host_decides_when_the_site_is_spelled_differently(self):
        self.record("app", "1", {"googleapis.com": ["storage.googleapis.com"]})
        self.reason("app", '[[site]]\nsite="storage.googleapis.com"\nhosts=["storage.googleapis.com"]\nwhy="Plugins."\n')
        self.build()
        self.assertNotIn("No explanation yet", self.words("image/app.html"))

    def test_another_host_of_an_explained_site_says_so(self):
        self.record("app", "1", {"a.org": ["fra1.a.org"]})
        self.reason("app", '[[site]]\nsite="a.org"\nhosts=["fra2.a.org"]\nwhy="A mirror."\n')
        self.build()
        self.assertIn("Written for fra2.a.org", self.words("image/app.html"))

    def test_explanation_of_an_earlier_release_is_kept_apart(self):
        self.record("app", "1", {"a.org": ["a.org"]})
        self.record("app", "2")
        self.reason("app", '[[site]]\nsite="a.org"\nhosts=["a.org"]\nwhy="Because."\n')
        self.build()
        self.assertIn("Contacted by 1, not by 2", self.words("image/app.html"))

    def test_release_that_stopped_a_contact(self):
        self.record("app", "1.0", {"old.org": {"old.org": contact()}})
        self.record("app", "2.0")
        self.reason("app", '[[site]]\nsite="old.org"\nhosts=["old.org"]\nwhy="Asks."\nstopped_in="1.8"\n'
                           'stopped_on="2026-03-01"\nstopped_by="https://git.example/c/1"\nstopped_note="Uses new.org now."\n')
        self.build()
        self.assertIn("Stopped in 1.8 (2026-03-01). The change Uses new.org now.", self.words("image/app.html"))

    def test_other_images_that_contact_the_same_host(self):
        self.record("one", "1", {"example.org": ["a.example.org"]})
        self.record("two", "1", {"example.org": ["a.example.org"]})
        self.record("three", "1", {"example.org": ["b.example.org"]})
        self.record("four", "1", {"example.org": ["a.example.org"]})
        self.record("four", "2")
        self.reason("one", '[[site]]\nsite = "example.org"\nhosts = ["a.example.org"]\nwhy = "x"\n')
        self.build()
        self.assertIn("Also contacted by two ; earlier releases of four", self.words("image/one.html"))
        self.assertIn('href="two.html"', self.page("image/one.html"))
        self.assertIn("Also contacted by one ; earlier releases of four .", self.words("image/two.html"))  # without an explanation too
        self.assertNotIn("Also contacted by", self.words("image/three.html"))

    def test_libraries_page_groups_images_by_library(self):
        block = '[[site]]\nsite = "vendor.com"\nhosts = ["t.vendor.com"]\nlibrary = "Vendor Runtime"\n'
        self.record("alpha", "1.0", released="2026-01-01")
        self.record("alpha", "2.0", {"vendor.com": ["t.vendor.com"]}, released="2026-02-01")
        self.reason("alpha", block + 'started_in = "2.0"\noff_env = { VENDOR_OFF = "1" }\n')
        self.record("beta", "5.0", {"vendor.com": ["t.vendor.com"]}, released="2026-01-01")
        self.record("beta", "5.1", released="2026-02-01")
        self.reason("beta", block + 'stopped_in = "5.1"\n')
        self.record("gamma", "1.0", {"other.org": ["other.org"]})
        self.reason("gamma", '[[site]]\nsite = "other.org"\nhosts = ["other.org"]\n')
        self.build()
        words = self.words("libraries.html")
        self.assertIn("Vendor Runtime contacts t.vendor.com", words)
        self.assertIn("alpha 2.0 still in 2.0 VENDOR_OFF=1", words)
        self.assertIn("beta 5.0 or before 5.1", words)
        self.assertNotIn("gamma", words)
        self.assertIn("libraries.html", Links(self.page("index.html")).links)

    def test_a_contact_that_came_back(self):
        """Started in 2.0, stopped in 3.0 and there again in 4.0: the first start is no longer the answer."""
        site = {"vendor.com": ["t.vendor.com"]}
        for month, (version, sites) in enumerate((("1.0", {}), ("2.0", site), ("3.0", {}), ("4.0", site)), 1):
            self.record("alpha", version, sites, released=f"2026-0{month}-01")
        self.reason("alpha", '[[site]]\nsite = "vendor.com"\nhosts = ["t.vendor.com"]\nlibrary = "Vendor Runtime"\n'
                             'started_in = "2.0"\nstopped_in = "3.0"\n')
        self.build()
        self.assertIn("alpha after 3.0 still in 4.0", self.words("libraries.html"))
        self.assertEqual(json.loads(self.page("api/index.json"))["images"][0]["contacts"][0]["since"], "after 3.0")

    def test_open_ports_show_that_the_image_came_up(self):
        for name, ports, said in (("one", [80], "It opened TCP port 80."), ("two", [80, 443], "It opened the TCP ports 80, 443."),
                                  ("many", list(range(5001, 5270)), "It opened 269 TCP ports from 5001 to 5269."),
                                  ("none", [], "It opened no TCP port.")):
            self.record(name, "1.0", listening=ports)
            self.build()
            self.assertIn(said, self.words(f"image/{name}.html"))

    def test_since_says_when_it_is_about_the_whole_site(self):
        """Mirrors change with every start: the site was contacted before, this host was not."""
        self.record("alpha", "1.0", {"vendor.com": ["a.vendor.com", "c.vendor.com"]})
        self.record("alpha", "2.0", {"vendor.com": ["b.vendor.com", "c.vendor.com"]})
        self.build()
        since = {c["host"]: c["since"] for c in json.loads(self.page("api/index.json"))["images"][0]["contacts"]}
        self.assertEqual(since, {"b.vendor.com": "1.0 or before (vendor.com)", "c.vendor.com": "1.0 or before"})

    def test_a_label_that_never_changes_is_shown_with_the_date(self):
        self.record("alpha", "2-0123456789ab", {"vendor.com": ["t.vendor.com"]}, released="2026-02-01")
        self.build()
        self.assertIn("alpha 2, image of 2026-02-01 0:05", self.words("images.html"))

    def test_a_digest_is_shown_as_the_date_of_the_image(self):
        self.record("alpha", "0123456789ab", {"vendor.com": ["t.vendor.com"]}, released="2026-02-01")
        self.reason("alpha", '[[site]]\nsite = "vendor.com"\nhosts = ["t.vendor.com"]\nlibrary = "Vendor Runtime"\n')
        self.build()
        self.assertIn("alpha image of 2026-02-01 or before still in image of 2026-02-01", self.words("libraries.html"))
        self.assertIn("alpha image of 2026-02-01 0:05", self.words("images.html"))

    def test_no_library_is_said(self):
        self.record("alpha", "1.0")
        self.build()
        self.assertIn("None has been found yet", self.words("libraries.html"))

    def test_name_only_looked_up(self):
        self.record("app", "1", asked_only={"radio.a.org": 2})
        self.build()
        self.assertIn("radio.a.org", self.words("image/app.html"))
        self.assertIn("contacted nobody", self.words("image/app.html"))

    def test_image_that_stopped_is_marked(self):
        self.record("app", "1", end="exited")
        self.build()
        for page in ("images.html", "image/app.html"):
            self.assertIn("stopped before the end", self.words(page))


class Hostile(Case):
    def build_hostile(self):
        self.record("app", "1")
        self.record("app", EVIL, {EVIL: {EVIL: contact(ports=[EVIL], named_by=[EVIL], requests=[EVIL])}},
                    ref=EVIL, released=EVIL, recorded=EVIL, end=EVIL, asked_only={EVIL: 1}, blocked_packets={EVIL: 1},
                    settings={"env": {EVIL: EVIL}, "volumes": [EVIL], "command": [EVIL]})
        quoted = json.dumps(EVIL)
        fields = "".join(f"{k}={quoted}\n" for k in ("site", "why", "when", "sent", "documented", "off", "started_in",
                                                     "started_on", "release_notes", "stopped_in", "stopped_on", "stopped_note"))
        self.reason("app", f'[[site]]\nhosts=[{quoted}]\n{fields}documentation="javascript:alert(1)"\n'
                           'source="https://ok.example/\\"><script>x</script>"\noff_env={ A = "<b>" }\n')
        self.build("--repo", "https://git.example/x/y")

    def test_nothing_from_strangers_becomes_markup(self):
        self.build_hostile()
        for path in self.out.rglob("*.html"):
            page = Links(path.read_text(encoding="utf-8"))
            for tag, attrs in page.tags:
                self.assertNotIn(tag, ("img", "b"), path.name)
                self.assertFalse([a for a in attrs if a.startswith("on")], path.name)
                if tag == "script":
                    self.assertIn("src", attrs)
            self.assertFalse([x for x in page.links if x.startswith("javascript")])
            self.assertNotRegex(path.read_text(encoding="utf-8"), "[\x00-\x08\u202a-\u202e]")

    def test_data_file_cannot_close_its_string(self):
        self.build_hostile()
        text = self.page("stack-data.js")
        self.assertTrue(text.isascii())
        literal = re.fullmatch(r"window\.WHO_DIALED = JSON\.parse\((.*)\);\n", text, re.DOTALL).group(1)
        self.assertIn("app", json.loads(json.loads(literal)))

    def test_bad_names_stop_the_build(self):
        folder = self.data / "bad name"
        folder.mkdir()
        (folder / "1.json").write_text(json.dumps(recording("bad name", "1")), encoding="utf-8")
        with self.assertRaises(ValueError):
            self.build()

    def test_bad_environment_stops_the_build(self):
        self.record("app", "1", {"a.org": ["a.org"]})
        self.reason("app", '[[site]]\nsite="a.org"\nhosts=["a.org"]\noff_env={ "A B" = "1" }\n')
        with self.assertRaises(ValueError):
            self.build()


class Pages(Case):
    def test_links_are_relative_and_exist_and_the_page_loads_nothing(self):
        build.main([str(SITE.parent / "data"), str(SITE.parent / "reasons"), "missing.toml", str(self.out)])
        pages = list(self.out.rglob("*.html"))
        self.assertEqual(len(pages), 6 + len(list((SITE.parent / "data").iterdir())))
        for path in pages:
            page = Links(path.read_text(encoding="utf-8"))
            ids = [a["id"] for _, a in page.tags if "id" in a]
            self.assertEqual(len(ids), len(set(ids)), path.name)
            for tag, attrs in page.tags:
                target = attrs.get("src") or attrs.get("href")
                if not target or target == "data:,":
                    continue
                if tag != "a":
                    self.assertNotIn("//", target)
                if target.startswith("https://"):
                    continue
                name, _, anchor = target.partition("#")
                file = (path.parent / name) if name else path
                if name.endswith("/"):
                    file /= "index.html"
                self.assertTrue(file.is_file(), f"{path.name}: {target}")
                if anchor:
                    self.assertIn(f'id="{anchor}"', file.read_text(encoding="utf-8"))

    def test_canonical_is_right_on_every_address_that_serves_the_page(self):
        self.record("app", "1")
        self.build()
        for name, own in (("index.html", ""), ("images.html", "images.html"), ("stack.html", "stack.html"), ("image/app.html", "image/app.html")):
            page = Links(self.page(name))
            found = [a["href"] for tag, a in page.tags if tag == "link" and a.get("rel") == "canonical"]
            self.assertEqual(len(found), 1, name)
            for home in ("https://a.example/", "https://b.example/sub/"):
                self.assertEqual(urljoin(home + name, found[0]), home + own)
            self.assertFalse([target for target in page.links if target.endswith("index.html")], name)

    def test_every_page_leads_to_the_page_about_the_project(self):
        self.record("app", "1")
        self.build()
        for path in self.out.rglob("*.html"):
            links = [a for tag, a in Links(path.read_text(encoding="utf-8")).tags if tag == "a" and a["href"] == "https://emreocel.com/en/projects/who-dialed/"]
            self.assertEqual(len(links), 1, path.name)
            self.assertNotIn("rel", links[0])

    def test_font_and_mark_come_from_the_page_itself(self):
        self.record("app", "1")
        self.build()
        for name in ("index.html", "image/app.html"):
            policy = next(a["content"] for _, a in Links(self.page(name)).tags if a.get("http-equiv") == "Content-Security-Policy")
            self.assertIn("font-src 'self'", policy)
            self.assertIn("img-src 'self'", policy)
            self.assertIn("connect-src 'none'", policy)
        icon = next(a["href"] for _, a in Links(self.page("image/app.html")).tags if a.get("rel") == "icon")
        self.assertTrue((self.out / "image" / icon).is_file())
        used = re.findall(r"url\(\"?([^)\"]+)", self.page("style.css"))
        self.assertTrue(any(u.endswith(".woff2") for u in used))
        for file in used:
            self.assertNotIn("//", file)
            self.assertTrue((self.out / file).is_file(), file)

    def test_every_image_is_on_the_index_without_javascript(self):
        build.main([str(SITE.parent / "data"), str(SITE.parent / "reasons"), "missing.toml", str(self.out)])
        for name in ("index.html", "images.html"):
            text = self.page(name)
            for folder in (SITE.parent / "data").iterdir():
                self.assertIn(f'href="image/{folder.name}.html"', text)
            self.assertRegex(text, r'<form[^>]* hidden')

    def test_page_of_a_removed_image_goes_away(self):
        self.record("app", "1")
        self.record("gone", "1")
        self.build()
        (self.data / "gone" / "0.json").unlink()
        self.build()
        self.assertFalse((self.out / "image/gone.html").exists())

    def test_other_names_of_an_image_reach_the_stack_page(self):
        self.record("app", "1")
        (self.root / "images.toml").write_text('[[image]]\nname="app"\naliases=["mirror.example/app"]\n', encoding="utf-8")
        self.build()
        self.assertIn("mirror.example/app", self.page("stack-data.js"))

    def test_wrong_link(self):
        self.record("app", "1", {"a.org": ["a.org"]})
        self.build()
        self.assertIn('href="../about.html#correct"', self.page("image/app.html"))
        self.build("--repo", "https://git.example/x/y")
        self.assertIn("https://git.example/x/y/issues/new?title=", self.page("image/app.html"))


class Front(Case):
    LIBRARY = '[[site]]\nsite="lib.org"\nhosts=["x.lib.org"]\nlibrary="Lib"\nstarted_in="v2"\nstarted_on="2026-02-10"\n'

    def with_library(self, name, calls, more=""):
        for version, released, contacted in calls:
            self.record(name, version, {"lib.org": ["x.lib.org"]} if contacted else {}, released=released)
        self.reason(name, self.LIBRARY + more)

    def test_prints_the_newest_recording(self):
        self.record("app", "1", {"old.org": ["old.org"]})
        self.record("app", "2", {"a.org": {"x.a.org": contact(75)}})
        self.reason("app", '[[site]]\nsite="a.org"\nhosts=["x.a.org"]\nwhy="Checks for updates. Once a day."\noff_env={A="1"}\n')
        self.build()
        words = self.words("index.html")
        self.assertIn("app 2 1:15 x.a.org Checks for updates. environment 1 host contacted 15 minutes, recorded 2026-12-26", words)
        self.assertNotIn("old.org", self.page("index.html").split('id="bill"')[1].split("</section>")[0])

    def test_says_when_nobody_was_contacted(self):
        self.record("app", "1")
        self.build()
        self.assertIn("app 1 nobody Nobody contacted 15 minutes", self.words("index.html"))

    def test_library_of_two_images_over_the_turn_of_the_year(self):
        self.with_library("one", [("v1", "2025-11-02", False), ("v2", "2026-02-10", True)])
        self.with_library("two", [("v1", "2025-12-01", False), ("v2", "2026-02-10", True), ("v3", "2026-11-05", False)],
                          'stopped_in="v3"\nstopped_on="2026-11-05"\n')
        self.build()
        words = self.words("index.html")
        self.assertIn("Lib contacts lib.org One since 2 Two since 2 gone in 3", words)
        self.assertIn("Jan 2026 Apr Jul Oct", words)
        places = [float(p) for p in re.findall(r"--(?:at|to):([\d.]+)%", self.page("index.html").split('id="libraries"')[1].split("</section>")[0])]
        self.assertTrue(all(0 <= p <= 100 for p in places), places)

    def test_a_recording_that_contradicts_the_dates_stops_the_build(self):
        self.with_library("one", [("v1", "2025-11-02", True), ("v2", "2026-02-10", True)])
        with self.assertRaisesRegex(ValueError, "one v1"):
            self.build()

    def test_switchboard_shows_sites_that_several_images_contact(self):
        self.record("one", "1", {"shared.org": ["shared.org"], "own.org": ["own.org"]})
        self.record("two", "1", {"shared.org": ["a.shared.org"]})
        self.record("quiet", "1")
        self.build()
        board = self.page("index.html").split('id="board"')[1].split("</section>")[0]
        self.assertIn("2 images on the switchboard", board)
        self.assertIn("<em>shared.<wbr>org</em> 2 images", board)
        self.assertEqual(board.count('<use href="#plug"'), 2)
        self.assertNotIn("own.org", board)
        self.assertNotIn("quiet", board)

    def test_leaves_out_what_has_no_data(self):
        self.record("app", "1")
        self.build()
        for part in ("board", "libraries"):
            self.assertNotIn(f'id="{part}"', self.page("index.html"))


if __name__ == "__main__":
    unittest.main()
