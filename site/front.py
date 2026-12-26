"""The front page. Everything on it comes from the recordings and the explanations."""
import re
from datetime import date, timedelta
from urllib.parse import quote

from markup import clock, count, esc, first_sentence, page
from records import day, hosts_of, release

BILLS = ("localai", "home-assistant", "n8n", "libretranslate", "jellyfin", "postgres")  # recordings to print, when they are there
NAMES = {"immich-machine-learning": "Immich machine learning", "libretranslate": "LibreTranslate"}
COLUMNS, ROWS = 12, 5  # the sockets in board.webp, in pixels of the picture:
FIRST, STEP = (138.2, 160.5), (127.8, 99.8)
LINES, SOCKET = 9, 34  # called sites with a place at the foot of the board, and where a cord leaves its plug


def title(name):
    return NAMES.get(name, name.replace("-", " ").capitalize())


def href(name):
    return f"image/{quote(name)}.html"


# ---- the calls in the first scene ----

def ticker(site, wanted=14):
    """One contact each of some images, spread over all of them."""
    calls = [(name, hosts_of(records[-1])[0]) for name, records in site.images.items() if records[-1]["sites"]]
    chosen = calls[::max(1, len(calls) // wanted)][:wanted]
    return "".join(f'<li><time>{clock(first_s)}</time> <span><a href="{href(name)}">{esc(name)}</a> contacted <em>{esc(host)}</em></span></li>\n'
                   for name, (first_s, _, host, _) in chosen)


# ---- the printed bill ----

def sheet(site, name):
    record, rows = site.images[name][-1], list(site.rows(name))
    lines = "".join(f"""<li style="--n:{n}"><time>{clock(r["first_s"])}</time><em>{esc(r["host"])}</em>
<span>{esc(first_sentence(r["blocks"][0].get("why", ""))) if r["blocks"] else "No explanation yet."}</span><i>{esc(r["turn_off"])}</i></li>
""" for n, r in enumerate(rows)) or '<li class="none" style="--n:0"><em>nobody</em></li>'
    hosts = f"{count(len(rows), 'host')} contacted" if rows else "Nobody contacted"
    return f"""<div class="sheet"><p><a href="{href(name)}">{esc(name)}</a> <span>{esc(release(record))}</span></p>
<ol>
{lines}</ol>
<p><strong>{hosts}</strong> <span>{record["minutes"]:g} minutes, recorded {day(record["recorded"])}</span></p></div>"""


def bills(site):
    names = [n for n in BILLS if n in site.images] or list(site.images)[:5]
    picks = "\n".join(f'<div class="pick"><input type="radio" name="bill" id="bill-{n}"{" checked" if not n else ""}><label for="bill-{n}">{esc(name)}</label>\n{sheet(site, name)}</div>'
                      for n, name in enumerate(names))
    return f"""<section class="dark" id="bill">
<div class="in"><div class="say"><h2>Fifteen minutes.<br>Nobody at the keyboard.</h2>
<p>These are real recordings. Each line is the first time that the image contacted a host, why it did, and what turns it off.</p></div>
<fieldset class="printer"><legend>Choose a recording</legend>
{picks}
<div class="machine"></div>
</fieldset></div>
</section>"""


# ---- when a library began to make contacts ----

def lanes(site):
    """For each library: its site and its images, with the release that began the contact, the one that ended it, and all recorded ones."""
    found = {}
    for name, records in site.images.items():
        for block in site.reasons.get(name, []):
            dated = [r for r in records if day(r["released"])]
            if not (block.get("library") and block.get("started_on") and len(dated) > 1):
                continue
            begun, ended = block["started_on"], block.get("stopped_on", "")
            dots = [(day(r["released"]), r["version"], block["site"] in r["sites"]) for r in dated]
            wrong = [version for when, version, calls in dots if calls != (begun <= when and not (ended and when >= ended))]
            if wrong:
                raise ValueError(f"{name} {wrong[0]}: the recording does not fit started_on and stopped_on")
            found.setdefault(block["library"], []).append(
                {"image": name, "site": block["site"], "begun": begun, "ended": ended, "dots": dots,
                 "since": block["started_in"], "gone": block.get("stopped_in", "")})
    shared = {library: images for library, images in found.items() if len(images) > 1}
    return dict(sorted(shared.items(), key=lambda item: item[0], reverse=True))


def timeline(site):
    groups = lanes(site)
    if not groups:
        return ""
    images = [lane for group in groups.values() for lane in group]
    first = date.fromisoformat(min(i["begun"] for i in images)) - timedelta(days=28)
    last = date.fromisoformat(max(d[0] for i in images for d in i["dots"]))
    begin = date(first.year, (first.month - 1) // 3 * 3 + 1, 1)
    marks = [begin]
    while marks[-1] <= last:
        marks.append(date(marks[-1].year + (marks[-1].month == 10), (marks[-1].month + 2) % 12 + 1, 1))
    end = marks.pop()

    def place(day_):
        return round((date.fromisoformat(str(day_)) - begin) / (end - begin) * 100, 2)

    parts = ""
    for library, group in groups.items():
        parts += f'<h3>{esc(library)} <span>contacts {esc(group[0]["site"])}</span></h3>\n<ul>\n'
        for lane in group:
            start, stop = place(lane["begun"]), place(lane["ended"]) if lane["ended"] else 100
            dots = "".join(f'<i class="{"on" if calls else "off"}" style="--at:{place(when)}%" title="{esc(version)}, {when}"></i>'
                           for when, version, calls in lane["dots"] if when >= str(begin))
            since, gone = f"since {esc(lane['since'].lstrip('v'))}", f"gone in {esc(lane['gone'].lstrip('v'))}" if lane["gone"] else ""
            near = gone and stop - start < 24  # no room for two labels over the bar
            if near:
                since += f", {gone}"
            side = "left" if start > 60 else ""
            tags = f'<span class="{side}" style="--at:{start}%">{since}</span>' + (f'<span class="soft" style="--at:{stop}%">{gone}</span>' if gone and not near else "")
            parts += (f'<li><a href="{href(lane["image"])}">{esc(title(lane["image"]))}</a><div class="lane">'
                      f'<div class="span{"" if lane["ended"] else " still"}" style="--at:{start}%;--to:{stop}%"></div>{dots}{tags}</div></li>\n')
        parts += "</ul>\n"
    axis = "".join(f'<span style="--at:{place(m)}%">{m:%b}{f" {m.year}" if n == 0 or m.month == 1 else ""}</span>' for n, m in enumerate(marks))
    new = sum(c["what"] == "new" for c in site.changes)
    return f"""<section class="in" id="libraries">
<div class="say"><h2>The release before did not do that.</h2>
<p>Between the recorded releases {new} contacts began and {len(site.changes) - new} stopped. These {len(images)} images have one thing in common: a library inside them makes the contact. <a href="libraries.html">All libraries</a></p></div>
<div class="chart"><p class="key"><span><i class="on"></i>recorded release that contacts it</span> <span><i class="off"></i>recorded release that does not</span></p>
{parts}<div class="axis" aria-hidden="true"><div class="lane">{axis}</div></div></div>
</section>"""


# ---- the switchboard ----

def label(name, x, y):
    """A paper strip under a socket. Long names take two lines."""
    words, lines = re.split(r"(?<=-)", name), [""]
    for word in words:
        if len(lines[-1] + word) > 15:
            lines.append("")
        lines[-1] += word
    lines = [line for line in lines if line]
    text = "".join(f'<tspan x="{x:.0f}" y="{y + 52 + 15 * n:.0f}">{esc(line)}</tspan>' for n, line in enumerate(lines))
    wide = max(map(len, lines)) * 7.9 + 10
    return f'<rect x="{x - wide / 2:.0f}" y="{y + 38:.0f}" width="{wide:.0f}" height="{5 + 15 * len(lines)}" rx="2"/><text>{text}</text>'


def switchboard(site):
    called = {}
    for name, records in site.images.items():
        for host_site in records[-1]["sites"]:
            called.setdefault(host_site, []).append(name)
    shared = sorted((item for item in called.items() if len(item[1]) > 1), key=lambda item: -len(item[1]))[:LINES]
    if not shared:
        return ""
    callers = [n for n, r in site.images.items() if r[-1]["sites"]]
    first = {n for _, names in shared for n in names}
    seats = sorted(sorted(callers, key=lambda n: n not in first)[:COLUMNS * ROWS])
    at = {n: (FIRST[0] + STEP[0] * (i % COLUMNS), FIRST[1] + STEP[1] * (i // COLUMNS)) for i, n in enumerate(seats)}
    names = "".join(f'<a href="{href(n)}">{label(n, *at[n])}</a>\n' for n in seats)
    lines = ""
    for number, (host_site, images) in enumerate(shared):
        foot = 1672 * (number + 0.5) / len(shared)
        cords = ""
        for n in sorted((n for n in images if n in at), key=lambda n: at[n][1]):
            x, y = at[n]
            path = f"M{x:.0f} {y + SOCKET:.0f}C{x:.0f} {y + SOCKET + 90 + (800 - y) * 0.45:.0f} {foot:.0f} 700 {foot:.0f} 948"
            cords += (f'<path class="shade" pathLength="1" d="{path}"/><path class="cord" pathLength="1" d="{path}"/><path class="gloss" pathLength="1" d="{path}"/>'
                      f'<path class="braid" d="{path}"/><use href="#plug" x="{x:.1f}" y="{y:.1f}"/><g class="lit">{label(n, x, y)}</g>\n')
        breakable = esc(host_site).replace(".", ".<wbr>")
        lines += (f'<div class="pick"><input type="radio" name="line" id="line-{number}"{" checked" if not number else ""}>'
                  f'<label for="line-{number}" style="--n:{number};--of:{len(shared)}"><em>{breakable}</em> {count(len(images), "image")}</label>\n'
                  f'<svg viewBox="0 0 1672 941" aria-hidden="true">{cords}</svg></div>\n')
    alone = len(called) - len(shared)
    return f"""<section class="dark" id="board">
<div class="in"><div class="say"><h2>{len(callers)} images on the switchboard.</h2>
<p>Choose a line to see which images contact it. {f"The other {alone} sites are each contacted by " + ("one image." if all(len(v) == 1 for k, v in called.items() if k not in dict(shared)) else "few images.") if alone else ""} <a href="images.html">See every contact</a></p></div></div>
<div class="scroll" tabindex="0" role="region" aria-label="Switchboard"><fieldset class="switchboard"><legend>Choose a contacted site</legend>
<svg class="seats" viewBox="0 0 1672 941"><defs>
<linearGradient id="brass"><stop stop-color="#5b4214"/><stop offset=".28" stop-color="#e9cf8a"/><stop offset=".5" stop-color="#b48a3a"/><stop offset="1" stop-color="#3f2c0b"/></linearGradient>
<g id="plug"><ellipse cx="7" cy="16" rx="19" ry="26" fill="#000" opacity=".45"/><rect x="-13" y="-16" width="26" height="34" rx="6" fill="url(#brass)"/><rect x="-9" y="16" width="18" height="24" rx="4" fill="url(#brass)"/><path d="M-13-4h26M-13 3h26" stroke="#4a350f" stroke-width="1.5"/></g>
</defs>{names}</svg>
{lines}</fieldset></div>
</section>"""


# ---- what to do with it ----

def cards(site):
    example = ""
    for name in ("immich-machine-learning", *site.images):
        block = next((b for b in site.reasons.get(name, []) if b["off_env"] and b.get("library") and b.get("off_recorded")), None)
        if block:
            env = "".join(f"\n<mark>      {esc(k)}: \"{esc(v)}\"</mark>" for k, v in block["off_env"].items())
            example = (f'<pre aria-label="Example of a compose file with the line to add">services:\n  photos-ml:\n    image: {esc(name)}:{esc(block["off_recorded"])}\n'
                       f'<mark>    environment:</mark>{env}</pre>')
            break
    latest = "".join(f'<li><time>{c["date"]}</time> <a href="{href(c["image"])}">{esc(c["image"])}</a> {"contacts" if c["what"] == "new" else "no longer contacts"} {esc(c["site"])}</li>\n'
                     for c in site.changes[:4])
    action = re.sub(r"^https?://[^/]+/", "", site.repo) or "who-dialed"
    return f"""<section class="in" id="use">
<div class="cards">
<div class="card green"><div><h2>Paste your compose file.</h2>
<p>See which of your images contact somebody and which lines turn it off. The page reads the file itself, nothing leaves your browser.</p>
<a class="button" href="stack.html">Check my stack</a></div>
{example}</div>
<div class="card"><h2>Hear about the next one.</h2>
<p>Popular images are recorded again when a release appears. Every contact that begins or stops goes into the <a href="feed.xml">feed</a>.</p>
<ul>{latest}</ul>
<a class="link" href="changes.html">All changes</a></div>
<div class="card night"><h2>Catch it before you publish.</h2>
<p>If you build an image, let your workflow compare the new build with the release. It fails when a new contact appears.</p>
<pre>- uses: {esc(action)}@v1
  with:
    old: ghcr.io/me/app:latest
    new: app:${{{{ github.sha }}}}</pre></div>
</div>
</section>"""


def method():
    return """<section class="scene jar" id="method"><div class="in">
<h2>Recorded under glass.</h2>
<ol>
<li><em>Alone</em> Each image starts with its default settings in a network of its own. Your private network and mail ports are blocked.</li>
<li><em>Untouched</em> Nobody opens the application. What is recorded is what it does by itself.</li>
<li><em>Compared</em> After 15 minutes the recording is held against the one of the release before.</li>
<li><em>Explained</em> Documentation and source code say why, and each explanation links to them.</li>
</ol>
<a class="button clear" href="about.html">Method and limits</a>
</div></section>"""


def directory(site):
    """All images as in a telephone book."""
    entries, letter = "", ""
    for name in sorted(site.images, key=str.lower):
        hosts = hosts_of(site.images[name][-1])
        if name[0].upper() != letter:
            letter = name[0].upper()
            entries += f'<li class="letter" aria-hidden="true">{esc(letter)}</li>\n'
        words = " ".join([name, *(host for _, _, host, _ in hosts)]).lower()
        entries += (f'<li data-kind="{"somebody" if hosts else "nobody"}" data-words="{esc(words)}"><a href="{href(name)}">{esc(name)}</a>'
                    f'<span></span><em>{len(hosts) or "nobody"}</em></li>\n')
    return f"""<section class="in" id="directory">
<div class="say"><h2>The directory.</h2>
<p>All {len(site.images)} images. The number says how many hosts the newest recorded release contacted on its own.</p></div>
<form id="filter" class="filter" hidden>
<label>Search <input type="search" id="words" autocomplete="off" placeholder="an image or a host"></label>
<label>Show <select id="kind"><option value="">all images</option><option value="somebody">contacts somebody</option><option value="nobody">contacts nobody</option></select></label>
<output id="count" for="words kind"></output>
</form>
<ul class="directory">
{entries}</ul>
</section>"""


def closing(site):
    source = f"uvx --from git+{site.repo} " if site.repo else ""
    command = f"{source}who-dialed record redis:8"
    code = f'<a class="button clear" href="{esc(site.repo)}">Source and data on GitHub</a>' if site.repo else ""
    return f"""<section class="scene wires" id="record">
<div class="plate"><svg viewBox="0 0 1672 941" aria-hidden="true"><circle r="4"/><circle r="4"/><circle r="4"/></svg></div>
<div class="in"><h2>Listen to one yourself.</h2>
<p>One command, with Docker and Python. No account, and the recording stays on your machine.</p>
<pre data-copy>{esc(command)}</pre>
{code}</div></section>"""


def index(site):
    top = f"""<section class="scene room" id="scene">
<div class="plate"><i class="led"></i><i class="handset"></i></div>
<div class="in"><h1>You started it.<br>Who did it call?</h1>
<p>who-dialed starts popular container images, leaves them alone for 15 minutes and writes down whom they contact, why, and how to turn it off.</p>
<p class="do"><a class="button" href="stack.html">Check my stack</a> <a class="button clear" href="#directory">Find an image</a></p>
</div>
<div class="wire"><ol class="ticker">
{ticker(site)}</ol><button type="button" id="still" hidden>Pause</button></div>
</section>
{bills(site)}
{timeline(site)}
{switchboard(site)}
{cards(site)}
{method()}
{directory(site)}
{closing(site)}
"""
    return page("who-dialed: what container images contact on their own", "", "", top=top, scripts=["site.js", "front.js"], repo=site.repo)
