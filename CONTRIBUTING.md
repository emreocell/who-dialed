# Contributing

## An entry is wrong

Open an issue with the image, the host and what is wrong. A link to documentation or source code settles most cases.
Maintainers of a listed project are welcome to correct the wording of their own entry.

## Explain a contact

Entries live in `reasons/<image>.toml`, one `[[site]]` block per host:

```toml
[[site]]
site = "qdrant.io"
hosts = ["telemetry.qdrant.io"]
why = "Sends anonymized Qdrant usage statistics to the Qdrant team."
when = "At startup, then one hour after each attempt."
sent = "Anonymized data: a random process ID, build and configuration details."
documented = "yes"            # yes, partly or no
documentation = "https://…"
source = "https://…"          # a link to the line, with a version tag in the address
library = "…"                 # optional, when a library inside the image makes the contact
off = "Set QDRANT__TELEMETRY_DISABLED=true."
off_env = { QDRANT__TELEMETRY_DISABLED = "true" }
off_recorded = "v1.21.0"      # only after you recorded this release with these lines
off_note = "…"                # optional, for example a setting that exists but does not work here
```

- Every claim needs a link that somebody else can open.
- Write `documented = "no"` or leave `off` empty only after you searched the documentation, the release notes and the
  source code. The search is repeated independently before the entry is merged.
- Drafts written with an AI model are fine. Open every link yourself before you send them.
- Say what the software does. Do not guess why its authors chose it.

## Add an image

Add a block to `images.toml` with the fewest settings the image needs to start, and record it:

```console
python -m who_dialed update --only my-image
```

Please leave out images that need the Docker socket, a device, an account or a paid licence, and peer-to-peer programs:
they contact many strangers by design, from the address of whoever records them.

A release that opens no TCP port is taken for a failed start and not recorded. Set `listens = false` for an image that
needs none.

An image that needs a database gets one with `needs`. It shares the network of the image, so its contacts would count as
those of the image. Use only companions that are in the list themselves and contacted nobody. A test checks this.

Never add a setting that changes telemetry, update checks or any other outgoing connection. The defaults are measured.

## Change the code

```console
pip install pytest ruff
python -m pytest -q
ruff check .
python -m unittest discover -s site/tests
node --test site/tests/compose.test.js site/tests/server.test.js
```

The tests need neither Docker nor a network. The tool and the page have no dependencies, and we would like to keep it
that way.
