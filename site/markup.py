"""Pieces of HTML that all pages share."""
import html
import re
from math import sqrt

NAMED_BY = {"dns": "DNS answer", "tls": "TLS greeting", "http": "HTTP request"}
ANSWERED = {True: "answered", False: "no answer", None: "not known"}
UNSEEN = "Contacts that need a set-up application, a user or more time are not seen."
PROJECT = "https://emreocel.com/en/projects/who-dialed/"
PAGES = (("images.html", "Images"), ("changes.html", "Changes"), ("libraries.html", "Libraries"), ("about.html", "Method"))


def esc(value):
    return html.escape(str(value))


def not_in(row):
    return f' <strong class="new">not in {esc(row["not_in"])}</strong>' if row["not_in"] else ""


def lengths(minutes):
    return " and ".join(dict.fromkeys(f"{m:g}" for m in minutes))


def clock(seconds):
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


def link(url, text):
    return f'<a href="{esc(url)}">{esc(text)}</a>' if re.match(r"https?://", url or "") else ""


def stopped(record):
    end = record["end"]
    return "" if end == "running" else f"The image stopped before the end ({end}), so less was seen."


def first_sentence(text):
    return re.split(r"(?<=[a-z0-9)]\.)\s+(?=[A-Z])", text, maxsplit=1)[0]


def cell(label, content, kind="", span=1):
    """Roles are written out because the phone layout takes the table display away."""
    return (f'<td role="cell" data-label="{label}"' + (f' class="{kind}"' if kind else "")
            + (f' colspan="{span}"' if span > 1 else "") + f">{content}</td>")


def table(columns, bodies, kind):
    """columns: headings, a leading # marks a column of numbers. bodies: finished <tbody> elements."""
    heads = "".join(f'<th role="columnheader" scope="col"{" class=num" if c[0] == "#" else ""}>{c.lstrip("#")}</th>' for c in columns)
    return (f'<table role="table" class="{kind}">\n<thead role="rowgroup"><tr role="row">{heads}</tr></thead>\n'
            + "\n".join(bodies) + "\n</table>")


def tbody(rows, attrs=""):
    return f'<tbody role="rowgroup"{attrs}>\n' + "\n".join(f'<tr role="row">{row}</tr>' for row in rows) + "\n</tbody>"


def count(number, word):
    return f"{number} {word}{'' if number == 1 else 's'}"


def track(rows, minutes):
    """The length of a recording as a line, with a mark where each contact began. Early times get more room."""
    seconds = minutes * 60
    place = lambda second: f"{sqrt(min(second, seconds) / seconds) * 100:.2f}%"
    marks = "".join(f'<i class="{"mark new" if r["not_in"] else "mark"}" style="--at:{place(r["first_s"])}"></i>' for r in rows)
    ticks = "".join(f'<span style="--at:{place(s)}">{clock(s)}</span>' for s in (0, 30, 120, 300, 600) if s < seconds * 0.8)
    return f'<div class="track" aria-hidden="true"><div>{marks}</div>{ticks}<span style="--at:100%">{clock(seconds)}</span></div>'


def band(title, text, picture, more=""):
    """The top of a page: a picture with the heading on it."""
    return f"""<div class="band {picture}"><div class="in">
<h1>{title}</h1>
<p>{text}</p>
{more}</div></div>
"""


def page(title, current, body, up="", scripts=(), top="", repo="", address=""):
    """top: finished HTML over the full width, above the body. address: of a page that is not in the menu, from its folder."""
    links = PAGES + (((repo, "GitHub"),) if repo else ())
    menu = "".join(f'<a href="{url if url == repo else up + url}"{" aria-current=page" if url == current else ""}>{text}</a>' for url, text in links)
    code = "".join(f'<script src="{up}{name}" defer></script>\n' for name in scripts)
    here = " aria-current=page" if current == "stack.html" else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="connect-src 'none'; img-src 'self'; font-src 'self'; media-src 'none'; frame-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<meta name="referrer" content="no-referrer">
<title>{esc(title)}</title>
<link rel="canonical" href="{address or current or "./"}">
<link rel="icon" href="{up}mark.svg">
<link rel="stylesheet" href="{up}style.css">
<link rel="alternate" type="application/atom+xml" title="Changes" href="{up}feed.xml">
{code}</head>
<body>
<a class="skip" href="#main">Skip to the content</a>
<header class="bar">
<a class="name" href="{up or "./"}">who-dialed</a>
<nav aria-label="Pages">{menu}</nav>
<a class="go" href="{up}stack.html"{here}>Check my stack</a>
<button type="button" class="more" popovertarget="menu">Menu</button>
</header>
<nav id="menu" popover aria-label="Pages, on a small screen">{menu}</nav>
<main id="main">
{top}<div class="in">
{body}
</div>
</main>
<footer class="in"><p>A recording is evidence for one release, one start and one length. <a href="{up}about.html">How it is measured</a></p>
<p><a href="{PROJECT}">About the project on emreocel.com</a> <a href="{up}feed.xml">Atom feed</a> <a href="{up}api/index.json">All data as JSON</a></p></footer>
</body>
</html>
"""
