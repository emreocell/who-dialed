"""Build the public page: python build.py DATA REASONS IMAGES_TOML OUT [--repo URL]"""
import argparse
import json
import re
import shutil
import uuid
from pathlib import Path
from urllib.parse import quote, urlencode

import front
from markup import (
    ANSWERED,
    NAMED_BY,
    UNSEEN,
    band,
    cell,
    clock,
    esc,
    first_sentence,
    lengths,
    link,
    not_in,
    page,
    stopped,
    table,
    tbody,
    track,
)
from records import (
    changes_of,
    day,
    explain,
    hosts_of,
    load_aliases,
    load_reasons,
    load_records,
    opened,
    release,
    since,
    turn_off,
)

ASSETS = Path(__file__).resolve().parent / "assets"


class Site:
    def __init__(self, images, reasons, aliases, repo):
        self.images, self.reasons, self.aliases, self.repo = images, reasons, aliases, repo.rstrip("/")
        self.changes = [c for name, records in images.items() for c in changes_of(name, records)]
        self.changes.sort(key=lambda c: (c["image"], c["what"] != "new", c["site"]))
        self.changes.sort(key=lambda c: c["date"], reverse=True)
        self.callers = {}  # host -> {image: does its newest release contact it?}
        for name, records in images.items():
            for record in records:
                for _, _, host, _ in hosts_of(record):
                    self.callers.setdefault(host, {})[name] = record is records[-1]

    def rows(self, name, at=-1):
        """Every contact of a release (the newest by default) with all that is known about it."""
        records = self.images[name][:len(self.images[name]) + at + 1]
        for first_s, site, host, contact in hosts_of(records[-1]):
            blocks = explain(site, host, self.reasons.get(name, []))
            yield {"first_s": first_s, "site": site, "host": host, "contact": contact, "blocks": blocks,
                   "not_in": records[-2]["version"] if len(records) > 1 and site not in records[-2]["sites"] else "",
                   "since": since(records, site, blocks, host), "turn_off": turn_off(blocks)}

    def wrong(self, name, version, host=""):
        if not self.repo:
            return '<a href="../about.html#correct">This is wrong</a>'
        about = f"{name} {version}" + (f", {host}" if host else "")
        body = f"Entry: {about}\n\nWhat is wrong:\n\nHow you know (a link or a recording):\n"
        query = urlencode({"title": f"Wrong entry: {about}", "body": body})
        return f'<a href="{esc(self.repo)}/issues/new?{esc(query)}">This is wrong</a>'

    def others(self, name, hosts):
        """Which other images contact the same hosts."""
        found = {}
        for host in hosts:
            for image, now in self.callers.get(host, {}).items():
                if image != name:
                    found[image] = found.get(image, False) or now
        now, before = (", ".join(f'<a href="{quote(i)}.html">{esc(i)}</a>' for i in sorted(found) if found[i] is state)
                       for state in (True, False))
        return "; ".join(filter(None, (now, before and f"earlier releases of {before}")))

    # -- pages --

    def page(self, title, current, body, **more):
        return page(title, current, body, repo=self.repo, **more)

    def all_images(self):
        somebody = [n for n, r in self.images.items() if r[-1]["sites"]]
        nobody = [n for n in self.images if n not in somebody]
        bodies = []
        for name in somebody + nobody:
            record, rows = self.images[name][-1], list(self.rows(name))
            note = stopped(record)
            lines = [cell("Time", clock(r["first_s"]), "num")
                     + cell("Contacts", esc(r["host"]) + not_in(r), "host")
                     + cell("Why", esc(first_sentence(r["blocks"][0].get("why", ""))) if r["blocks"] else "", "prose")
                     + cell("Since", esc(r["since"])) + cell("Turn off", esc(r["turn_off"])) for r in rows]
            if not rows:
                notes = [note] + [f"{c['before']} contacted {', '.join(c['hosts'])}." for c in self.changes
                                  if (c["image"], c["what"], c["version"]) == (name, "gone", record["version"])]
                if record["asked_only"]:
                    notes.append(f"Looked up in DNS only: {', '.join(record['asked_only'])}.")
                lines = [cell("Time", "", "num") + cell("Contacts", "nobody", "nobody")
                         + cell("Note", esc(" ".join(filter(None, notes))), "prose", span=3)]
            elif note:
                lines.append(cell("Time", "", "num") + cell("Note", esc(note), "prose", span=4))
            head = (f'<th role="rowheader" scope="rowgroup" rowspan="{len(lines)}"><a href="image/{quote(name)}.html">{esc(name)}</a> '
                    f'<span class="release">{esc(release(record))}</span></th>')
            lines[0] = head + lines[0]
            words = " ".join([name, record["ref"], *(r["host"] for r in rows)]).lower()
            bodies.append(tbody(lines, f' data-kind="{"somebody" if rows else "nobody"}" data-words="{esc(words)}"'))
        minutes = sorted({r[-1]["minutes"] for r in self.images.values()})
        top = band("Every image and whom it contacts",
                   f"{len(somebody)} of {len(self.images)} images contacted somebody while recorded for {lengths(minutes)} minutes without a user. "
                   f"{len(nobody)} contacted nobody. Time is minutes and seconds after the start.", "board")
        body = f"""<form id="filter" class="filter" hidden>
<label>Search <input type="search" id="words" autocomplete="off"></label>
<label>Show <select id="kind"><option value="">all images</option><option value="somebody">contacts somebody</option><option value="nobody">contacts nobody</option></select></label>
<output id="count" for="words kind"></output>
</form>
{table(("Image and release", "#Time", "Contacts", "Why", "Since", "Turn off"), bodies, "bill index")}
<p>{UNSEEN}</p>"""
        return self.page("Images | who-dialed", "images.html", body, top=top, scripts=["site.js"])

    def explanation(self, name, version, block, seen):
        """seen: the recorded hosts this block is shown for."""
        hosts = block.get("hosts", [])
        other = ""
        if seen and hosts and not set(seen) & set(hosts):
            other = f"<p>Written for {esc(', '.join(hosts))}, another host of the same site.</p>"
        checked = f" (checked {esc(block['checked'])})" if block["checked"] else ""
        documented = {"yes": "Yes.", "partly": "Partly."}.get(block.get("documented"), f"We found no documentation of it{checked}.")
        documented += "".join(" " + a for a in (link(block.get("documentation"), "Documentation"),
                                                link(block.get("source"), "Source code")) if a)
        env = "\n".join(f"{k}={v}" for k, v in block["off_env"].items())
        off = esc(block.get("off", ""))
        if not off and not env:
            off = f"<strong>We found no setting that turns it off{checked}.</strong>"
        off += "".join(" " + a for a in (esc(block.get("off_note", "")),
                                         link(block.get("off_documentation"), "Settings documentation")) if a)
        if env:
            off += f"<pre data-copy>{esc(env)}</pre>"
        if block.get("off_recorded"):
            off += (f" We recorded {esc(block['off_recorded'])} with {'these lines' if env else 'this setting'}. "
                    f"It did not contact {esc(', '.join(hosts) or block['site'])}.")
        started = ""
        if block.get("started_in"):
            notes = {"yes": "The release notes name it.", "vague": "The release notes mention it only vaguely.",
                     "no": "The release notes do not mention it."}.get(block.get("release_notes"), "")
            date = f" ({esc(block['started_on'])})" if block.get("started_on") else ""
            started = f"{esc(block['started_in'])}{date}. {link(block.get('change'), 'The change')} {notes}"
        gone = ""
        if block.get("stopped_in"):
            date = f" ({esc(block['stopped_on'])})" if block.get("stopped_on") else ""
            gone = f"{esc(block['stopped_in'])}{date}. {link(block.get('stopped_by'), 'The change')} {esc(block.get('stopped_note', ''))}"
        facts = (("Why", esc(block.get("why", ""))), ("When", esc(block.get("when", ""))),
                 ("What is sent", esc(block.get("sent", ""))), ("Turn it off", off), ("Started in", started),
                 ("Stopped in", gone), ("Documented", documented), ("Also contacted by", self.others(name, seen or hosts)))
        rows = "\n".join(f"<dt>{t}</dt><dd>{d.strip()}</dd>" for t, d in facts if d.strip())
        title = ", ".join(seen or hosts or [block["site"]])
        return (f'<section class="entry"><h3>{esc(title)}</h3>{other}\n<dl>\n{rows}\n</dl>\n'
                f'<p class="wrong">Checked {esc(block["checked"]) or "on an unknown date"}. {self.wrong(name, version, title)}</p></section>\n')

    def image(self, name):
        records, blocks = self.images[name], self.reasons.get(name, [])
        record, rows = records[-1], list(self.rows(name))
        version, minutes = record["version"], f"{record['minutes']:g}"

        lines = []
        for r in rows:
            c = r["contact"]
            named = ", ".join(NAMED_BY.get(n, n) for n in c["named_by"]) or "address only"
            host = esc(r["host"]) + not_in(r)
            if c["requests"]:
                host += f'<br><span class="release">{esc("; ".join(c["requests"]))}</span>'
            lines.append(cell("Time", clock(r["first_s"]), "num") + cell("Host", host, "host")
                         + cell("Port", esc(", ".join(c["ports"])), "num") + cell("Named by", esc(named))
                         + cell("Answer", ANSWERED.get(c["answered"], "not known")) + cell("Since", esc(r["since"])))
        bill = f'<p class="nobody">It contacted nobody in {minutes} minutes.</p>'
        if rows:
            bill = table(("#Time", "Host", "#Port", "Named by", "Answer", "Since"), [tbody(lines)], "bill calls")

        notes = [stopped(record), opened(record)]
        if record["asked_only"]:
            notes.append("Looked up in DNS, but not contacted: " + ", ".join(record["asked_only"]) + ".")
        if record["blocked_packets"]:
            notes.append("Also tried addresses that the recording blocks: "
                         + ", ".join(f"{net} ({n} packets)" for net, n in record["blocked_packets"].items()) + ".")
        settings = record["settings"]
        given = [f"{k}={v}" for k, v in settings.get("env", {}).items()] + settings.get("volumes", []) + settings.get("command", [])
        notes.append("Started with: " + " ".join(given) if given else "Started with its default settings.")

        entries, earlier = "", ""
        for block in blocks:
            seen = [r["host"] for r in rows if block in r["blocks"]]
            seen += [h for h in record["asked_only"] if h in block.get("hosts", []) and h not in seen]
            if seen:
                entries += self.explanation(name, version, block, seen)
                continue
            by = [old["version"] for old in records[:-1]
                  if any(block in explain(site, host, blocks) for _, site, host, _ in hosts_of(old))]
            said = f"Contacted by {', '.join(by)}, not by {version}." if by else "Not seen in any recording here."
            earlier += f"<p>{esc(said)}</p>\n" + self.explanation(name, version, block, [])
        for r in rows:
            if not r["blocks"]:
                others = self.others(name, [r["host"]])
                entries += (f'<section class="entry"><h3>{esc(r["host"])}</h3>\n<p><strong>No explanation yet.</strong> We recorded the contact, '
                            f'but nobody has written down why it happens. {f"Also contacted by {others}. " if others else ""}{self.wrong(name, version, r["host"])}</p></section>\n')
        if entries:
            entries = '<h2 id="why">Why, what is sent, how to turn it off</h2>\n' + entries
        if earlier:
            earlier = '<h2 id="earlier">Not contacted by the newest release</h2>\n' + earlier

        history = []
        for at in reversed(range(len(records))):
            old = records[at]
            changed = [f'{"New" if c["what"] == "new" else "Gone"}: {c["site"]}.' for c in changes_of(name, records[max(0, at - 1):at + 1])]
            history.append(cell("Release", esc(old["version"]), "host") + cell("Released", day(old["released"]) or "not known")
                           + cell("Recorded", day(old["recorded"]) or "not known") + cell("Minutes", f"{old['minutes']:g}", "num")
                           + cell("Contacts", esc(", ".join(old["sites"])) or "nobody")
                           + cell("Change", esc(" ".join(changed)) or ("none" if at else "first recording")))
        releases = table(("Release", "Released", "Recorded", "#Minutes", "Contacts", "Change"), [tbody(history)], "bill releases")

        top = band(f'{esc(name)} <span class="release">{esc(version)}</span>',
                   f"Recorded for {minutes} minutes without a user on {day(record['recorded']) or 'an unknown date'}, {esc(record['arch'])}. "
                   f"{UNSEEN} {self.wrong(name, version)}", "phone", track(rows, record["minutes"]))
        body = f"""{bill}
<p>{esc(" ".join(filter(None, notes)))}</p>
{entries}{earlier}<h2 id="releases">Releases</h2>
<p>A change is counted against the recorded release before it. Releases in between may not have been recorded.</p>
{releases}
<p>Image <code>{esc(record["ref"])}</code><br>Digest <code>{esc(record["digest"])}</code></p>
<p>Repeat it on your own machine:</p>
<pre data-copy>who-dialed record {esc(record["ref"])}</pre>"""
        return self.page(f"{name} {version} contacts | who-dialed", "", body, up="../", top=top, scripts=["site.js"], address=f"{quote(name)}.html")

    def sentence(self, change):
        hosts = ", ".join(change["hosts"])
        named = change["site"] if hosts == change["site"] else f"{change['site']} ({hosts})"
        if change["what"] == "new":
            return f"{change['version']} contacts {named}. {change['before']} did not."
        return f"{change['version']} no longer contacts {named}. {change['before']} did."

    def basis(self, change):
        return f"Recorded for {lengths(change['minutes'])} minutes without a user."

    def why(self, change):
        blocks = [b for host in change["hosts"] for b in explain(change["site"], host, self.reasons.get(change["image"], []))]
        key = "stopped_note" if change["what"] == "gone" else "why"
        return " ".join(dict.fromkeys(b.get(key) or b.get("why", "") for b in blocks)) or "No explanation yet."

    def changes_page(self):
        found = "".join(f"""<li class="{c["what"]}"><time>{c["date"] or "not known"}</time>
<div><h2><a href="image/{quote(c["image"])}.html">{esc(c["image"])}</a> <strong>{c["what"]}</strong></h2>
<p>{esc(self.sentence(c))}</p>
<p class="why">{esc(self.why(c))}</p></div></li>
""" for c in self.changes)
        minutes = lengths(sorted({m for c in self.changes for m in c["minutes"]}))
        length = f"Each release was recorded for {minutes} minutes without a user. " if found else ""
        top = band("Changes between recorded releases",
                   f'{length}Newest first, by release date, or by the day of the recording when the release date is not known. Also as an <a href="feed.xml">Atom feed</a>.', "paper")
        body = f"""{f'<ol class="changes">{chr(10)}{found}</ol>' if found else "<p>No change has been recorded yet.</p>"}
<p>Two releases are compared by site. If releases in between were not recorded, the change may have come with one of them. A recording can miss a contact that happens only sometimes.</p>"""
        return self.page("Changes | who-dialed", "changes.html", body, top=top)

    def libraries(self):
        """Contacts that a library inside the image makes, one table for each library."""
        found = {}
        for name, records in self.images.items():
            blocks = self.reasons.get(name, [])
            for block in (b for b in blocks if b.get("library")):
                seen = [at for at, record in enumerate(records)
                        if any(block in explain(site, host, blocks) for _, site, host, _ in hosts_of(record))]
                if not seen:
                    continue
                newest = release(records[-1])
                until = f"still in {newest}" if seen[-1] == len(records) - 1 else block.get("stopped_in") or f"not in {newest}"
                env = "<br>".join(f"<code>{esc(k)}={esc(v)}</code>" for k, v in block["off_env"].items())
                hosts, rows = found.setdefault(block["library"], ({}, []))
                hosts.update(dict.fromkeys(block.get("hosts", [])))
                rows.append(cell("Image", f'<a href="image/{quote(name)}.html">{esc(name)}</a>', "host")
                            + cell("From", esc(since(records[:seen[-1] + 1], block["site"], [block])))
                            + cell("Until", esc(until)) + cell("Turn off", env or "see the image"))
        parts = "".join(f"<h2>{esc(library)}</h2>\n<p>{esc(library)} contacts {esc(', '.join(hosts))}.</p>\n"
                        + table(("Image", "From", "Until", "Turn off"), [tbody(rows)], "bill libraries") + "\n"
                        for library, (hosts, rows) in sorted(found.items(), key=lambda item: (-len(item[1][1]), item[0])))
        top = band("Contacts that come with a library",
                   "These contacts are not in the code of the image itself. A library inside it makes them, often since an update of that library. "
                   "If you build an image with one of them, you can decide about the setting for your users.", "wires")
        return self.page("Contacts that come with a library | who-dialed", "libraries.html", parts or "<p>None has been found yet.</p>", top=top)

    def stack(self):
        top = band("Check my stack", "Paste a docker-compose.yml to see what its images contact on their own. It is read in this page. Nothing leaves your browser.", "phone")
        body = f"""<noscript><p><strong>This page needs JavaScript.</strong> The <a href="images.html">table of images</a> works without it.</p></noscript>
<form id="stack" hidden>
<label for="compose-file">docker-compose.yml</label>
<textarea id="compose-file" rows="14" spellcheck="false" autocomplete="off" autocapitalize="off" wrap="off"></textarea>
<button type="submit">Check</button>
</form>
<p id="summary" role="status"></p>
<div id="result"></div>
<h2>What this can and cannot tell</h2>
<p>The answer comes from recordings of about 15 minutes without a user, started with the default settings. Your settings may change what an image contacts. {UNSEEN} Variables are read with their default values, because your .env file is not here. Files named by include, extends or env_file are not read.</p>"""
        return self.page("Check my stack | who-dialed", "stack.html", body, top=top, scripts=["stack-data.js", "compose.js", "site.js", "stack.js"])

    def about(self):
        report = "Open an issue in the repository of this page and name the image, the release and the host."
        if self.repo:
            report = (f'Use the link "This is wrong" next to the entry, which opens a prefilled issue, or '
                      f'<a href="{esc(self.repo)}/issues/new">open an empty one</a>.')
        top = band("How it is measured", "Each image is started and left alone. We write down whom it contacts, release by release.", "jar")
        body = f"""<div class="text">
<h2>A recording</h2>
<ul>
<li>The image starts with its default settings in a network of its own. A small second container records the packets.</li>
<li>Private networks and mail ports are blocked, no port is opened, and nothing of the host is mounted.</li>
<li>Nobody uses the application. What is recorded is what it does by itself.</li>
<li>The usual length is 15 minutes. The length stands next to each result. We also let 52 images run longer, for 1 to 14 hours, 19 of them for at least 6. One contacted a further site after the first 15 minutes: Sonarr, thexem.info, after three hours.</li>
<li>The name of a host comes from the TLS greeting or the HTTP request of its connection, otherwise from the DNS answer before it. The bill says which.</li>
<li>"Answered" means that the other side accepted the connection and the image sent data. For UDP this is not known.</li>
<li>Hosts are grouped by registrable domain. So fra1.mirror.jellyfin.org and fra2.mirror.jellyfin.org are one site.</li>
</ul>
<h2>Limits</h2>
<ul>
<li>A recording is evidence for one release, one start and one length. It does not prove that a contact never happens.</li>
<li>{UNSEEN}</li>
<li>Several names can share one address. A connection that carries no name of its own gets the last name that was looked up for its address. Without a lookup only the address is shown.</li>
<li>The content of encrypted connections is not known. What is sent is described from documentation and source code.</li>
</ul>
<h2>Changes</h2>
<p>A change is computed: a site is in the recording of one release and not in the one before, or the reverse. "Since" is the release named in the explanation. Without one, it is what the recordings allow us to say. A site in brackets means that an older release contacted another host of the same site.</p>
<h2>Words</h2>
<ul>
<li>"Contacts" says that a connection was made or tried. It does not say that this is bad. Many contacts are useful, such as a check for updates.</li>
<li>"We found no setting that turns it off" has a date. There may be one that we missed.</li>
<li>"We found no documentation of it" has a date too, and can be wrong in the same way.</li>
<li>"No explanation yet" means that nobody has written one. It says nothing about the contact.</li>
</ul>
<h2>Settings that turn a contact off</h2>
<p>They come from the documentation and source code linked in each entry. Some also turn off something you want, so read the entry first.</p>
<h2 id="correct">Correct an entry</h2>
<p>{report} A link to documentation or source code, or a recording of your own, helps most. Explanations are in <code>reasons/&lt;image&gt;.toml</code>, recordings in <code>data/&lt;image&gt;/&lt;version&gt;.json</code>.</p>
<h2>This page</h2>
<p>It contacts nobody: no fonts, scripts, images or statistics from elsewhere. All results are also in <a href="api/index.json">one JSON file</a>.</p>
</div>"""
        return self.page("How it is measured | who-dialed", "about.html", body, top=top)

    # -- data --

    def feed(self):
        def stamp(date):
            return (date or "1970-01-01") + "T00:00:00Z"
        newest = max([c["date"] for c in self.changes] or [day(r[-1]["recorded"]) for r in self.images.values()])
        entries = ""
        for c in self.changes:
            key = json.dumps(["who-dialed", c["image"], c["version"], c["what"], c["site"]])
            what = "contacts" if c["what"] == "new" else "no longer contacts"
            entries += f"""<entry>
<title>{esc(c["image"])} {esc(c["version"])} {what} {esc(c["site"])}</title>
<id>{uuid.uuid5(uuid.NAMESPACE_URL, key).urn}</id>
<updated>{stamp(c["date"])}</updated>
<link rel="alternate" type="text/html" href="image/{quote(c["image"])}.html"/>
<content type="text">{esc(c["image"])} {esc(self.sentence(c))} {esc(self.why(c))} {esc(self.basis(c))}</content>
</entry>
"""
        return f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
<title>who-dialed: what container images start and stop contacting</title>
<id>{uuid.uuid5(uuid.NAMESPACE_URL, "who-dialed").urn}</id>
<updated>{stamp(newest)}</updated>
<author><name>who-dialed</name></author>
<link rel="alternate" type="text/html" href="changes.html"/>
<link rel="self" type="application/atom+xml" href="feed.xml"/>
{entries}</feed>
"""

    def api(self):
        images = []
        for name, records in self.images.items():
            newest = records[-1]
            contacts = [{"site": r["site"], "host": r["host"], "first_s": r["first_s"], "ports": r["contact"]["ports"],
                         "answered": r["contact"]["answered"], "not_in": r["not_in"], "since": r["since"], "explained": bool(r["blocks"]),
                         "turn_off": r["turn_off"], "off_env": {k: v for b in r["blocks"] for k, v in b["off_env"].items()}}
                        for r in self.rows(name)]
            images.append({"image": name, **{k: newest[k] for k in ("ref", "digest", "version", "released", "recorded", "minutes", "end")},
                           "contacts": contacts, "asked_only": newest["asked_only"],
                           "releases": [{"version": r["version"], "recorded": r["recorded"], "sites": list(r["sites"])} for r in records]})
        return json.dumps({"format": 1, "images": images, "changes": self.changes}, indent=1) + "\n"

    def stack_data(self):
        images = {}
        for name, records in self.images.items():
            releases = []
            for at, record in enumerate(records):
                contacts = []
                for r in self.rows(name, at - len(records)):
                    written_for = [h for b in r["blocks"] for h in b.get("hosts", [])]
                    contacts.append([r["host"], [b["number"] for b in r["blocks"]],
                                     "" if r["host"] in written_for else ", ".join(written_for)])
                releases.append({"version": record["version"], "digest": record["digest"], "minutes": record["minutes"],
                                 "recorded": day(record["recorded"]), "asked": list(record["asked_only"]),
                                 "note": stopped(record), "contacts": contacts})
            images[name] = {"refs": sorted({r["ref"] for r in records}) + self.aliases.get(name, []), "releases": releases,
                            "blocks": [{"off": b.get("off", ""), "env": b["off_env"], "note": b.get("off_note", ""), "checked": b["checked"]}
                                       for b in self.reasons.get(name, [])]}
        # A string for JSON.parse, so that no name can act as code or as a prototype.
        return f"window.WHO_DIALED = JSON.parse({json.dumps(json.dumps(images))});\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("data", "reasons", "images_toml", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--repo", default="", help='address of the public repository, for the links "This is wrong"')
    args = parser.parse_args(argv)
    if args.repo and not re.match(r"https?://", args.repo):
        parser.error("--repo must start with https://")
    images = load_records(args.data)
    if not images:
        raise SystemExit(f"no recordings in {args.data}")
    site = Site(images, load_reasons(args.reasons), load_aliases(args.images_toml), args.repo)

    files = {"index.html": front.index(site), "images.html": site.all_images(), "changes.html": site.changes_page(), "libraries.html": site.libraries(), "stack.html": site.stack(),
             "about.html": site.about(), "feed.xml": site.feed(), "api/index.json": site.api(), "stack-data.js": site.stack_data()}
    files |= {f"image/{name}.html": site.image(name) for name in images}
    for name, text in files.items():
        path = args.out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    for old in (args.out / "image").glob("*.html"):
        if f"image/{old.name}" not in files:
            old.unlink()
    for asset in ASSETS.iterdir():
        shutil.copyfile(asset, args.out / asset.name)
    print(f"{len(images)} images, {len(site.changes)} changes, written to {args.out}")


if __name__ == "__main__":
    main()
