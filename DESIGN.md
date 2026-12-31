# Design

**who-dialed** in one line: *what popular container images contact on their own, measured release by release.*

## What a visitor gets

1. **The images.** Whom each one contacts when nobody uses it, since which release, why, and how to turn it off: as a
   directory on the front page, as a table, and one page per image.
2. **The changes.** "Home Assistant 2026.11.0 started contacting hacs.xyz", newest first, also as an Atom feed.
3. **Check my stack.** Paste a `docker-compose.yml`; the page lists what it will contact and the settings that stop it.
   It runs in the browser, nothing is uploaded.
4. **The command.** `who-dialed record IMAGE` and `who-dialed compare OLD NEW` repeat any result on your own machine, or
   check an image that is not in the list. Needs Docker and Python, nothing else.

## How a recording is made

- The image starts with its default settings in a network of its own, held by a small probe container that records
  packets. Private networks and mail ports are blocked, no port is opened, nothing of the host is mounted.
- Nobody uses the application. What is recorded is what it does by itself.
- Default length 15 minutes. In longer runs of 52 images (1 to 14 hours, 19 of them at least 6) one further site
  appeared after that: Sonarr contacted thexem.info after three hours.
- The TCP ports the image opened are kept too. A release that opened none is not recorded: an image that failed to start
  contacts nobody, and that must not look like a quiet release.
- The name of a contacted host comes from the TLS greeting or the HTTP request of its connection, otherwise from the
  DNS answer before it. Which one it was, and whether the other side answered, is kept. A TLS name that nobody looked
  up is a cover (tunnels and encrypted greetings do that): then the name from DNS is used.
- Hosts are grouped by registrable domain, so `fra1.` and `fra2.mirror.jellyfin.org` are one site.

## Data

- `images.toml`: the images and the few settings they need to start.
- `data/<image>/<version>.json`: one recording. Git is the history.
- The version is the label of the image, or its tag when the label does not fit the tag (the label of a base image). A
  version that stays the same for years, such as `2`, gets the start of the digest.
- `reasons/<image>.toml`: why, what is sent, how to turn it off, with links to documentation or source. Drafted
  with AI models from public sources, dated. A script opens every link, and "not documented" is searched a second time.
- A change is computed, never written by hand: site in this release, not in the one before.

## Words we use, because they accuse people

- "contacts", never "spies" or "phones home". "Not documented" only after a second, independent search.
- "We found no setting that turns it off", with the date, not "cannot be turned off".
- A recording is evidence for one release, one start, one length. The page says so next to every result.
- Every entry has a link "this is wrong", which opens a prefilled issue.

## Limits stated on the page

Contacts that need a set-up application, a user or more than 15 minutes are not seen. A connection that carries no name
of its own gets the last name looked up for its address, or is shown as an address. The content of encrypted connections
is not known.

## Automation

A scheduled GitHub Actions run asks the registries for new versions of the listed images every six hours and records only
the new ones. A recording that says what the one before it said is committed to main at once (`site/settled.py`). The others
wait in one pull request with the computed changes, which a person merges. Pages are built from the data.

The finished pages also go to the branch `pages`. Google AI Studio runs Node and has no Python, so there `server.cjs` serves
that branch and reads it again every hour.

## Left out

Home monitoring, blocking, accounts, scoring or grading of projects, severity colours.

## Done means

1. `compare` on immich-machine-learning 3.2.4 and 3.3.0 reports `microsoft.com` as new, and 3.3.6 as gone.
2. The same recording run twice gives the same sites.
3. The page shows every recorded image, works without JavaScript for the table, on a phone and in dark mode.
4. "Check my stack" finds images in real compose files, including variables, anchors and digests, and says which images
   it does not know.
5. The scheduled run works in a dry run on Linux with one new release.
