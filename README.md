<p align="center">
  <a href="https://who-dialed.emreocel.com/"><img src="docs/images/banner.webp" alt="who-dialed. You started it. Who did it call?" width="100%"></a>
</p>

<p align="center">
  <b>English</b> · <a href="README.tr.md">Türkçe</a>
</p>

<p align="center">
  <a href="https://github.com/emreocell/who-dialed/actions/workflows/test.yml"><img src="https://img.shields.io/github/actions/workflow/status/emreocell/who-dialed/test.yml?branch=main&label=tests&style=flat-square&labelColor=0b0e14&color=0b7a4e" alt="Tests"></a>
  <a href="https://who-dialed.emreocel.com/"><img src="https://img.shields.io/badge/website-open-0b7a4e?style=flat-square&labelColor=0b0e14" alt="Website"></a>
  <a href="https://who-dialed.emreocel.com/feed.xml"><img src="https://img.shields.io/badge/changes-Atom_feed-0b7a4e?style=flat-square&labelColor=0b0e14&logo=rss&logoColor=white" alt="Atom feed of changes"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/python-3.11+,_no_dependencies-0b7a4e?style=flat-square&labelColor=0b0e14&logo=python&logoColor=white" alt="Python 3.11 or newer, no dependencies"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-0b7a4e?style=flat-square&labelColor=0b0e14" alt="License: MIT"></a>
</p>

<p align="center">
  <a href="https://who-dialed.emreocel.com/">Website</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#features">Features</a> ·
  <a href="#what-we-found">What we found</a> ·
  <a href="#catch-it-before-you-release">For maintainers</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#good-to-know">Limits</a>
</p>

You start a container on your server. Nobody has opened it yet. Whom does it contact in the first 15 minutes?

**who-dialed** starts popular self-hosted images one by one, records every connection they make on their own, and writes down who was contacted, why, and which setting stops it. New releases are recorded too, so you can see the release in which a contact began.

## Quick start

**Check your own stack.** Paste your `docker-compose.yml` into [this page](https://who-dialed.emreocel.com/stack.html). It lists whom your images contact and the lines that turn it off. The file stays in your browser.

**Or record an image yourself**, with Docker and Python 3.11 or newer:

```sh
uvx --from git+https://github.com/emreocell/who-dialed who-dialed record redis:8
```

<details>
<summary><b>Compare two releases</b></summary>
<br>

```console
$ who-dialed compare \
    ghcr.io/immich-app/immich-machine-learning:v3.2.4 \
    ghcr.io/immich-app/immich-machine-learning:v3.3.0 --minutes 3
new   0:13  mobile.events.data.microsoft.com tcp/443    answered
New (1)
  microsoft.com  mobile.events.data.microsoft.com
Gone (0)
Unchanged (0)
```

</details>

<details>
<summary><b>All commands</b></summary>
<br>

| | |
| --- | --- |
| `who-dialed record IMAGE` | Records one image and prints each host when it is first contacted. |
| `who-dialed compare OLD NEW` | Records two releases side by side. Exit code 3 means that the new one contacts a new site. |
| `who-dialed update` | Looks up the images in `images.toml` and records every release that has no recording yet. |

Settings the image needs go in with `-e NAME=value` and `--volume /path`. To try an opt-out, record once without it and once with it. In a clone of this repository, `python -m who_dialed` does the same without installing anything.

</details>

## Features

<table>
  <tr>
    <td width="50%"><img src="docs/images/bill.webp" alt="The first 15 minutes of LocalAI as a printed phone bill, with github.com after three seconds and huggingface.co after twelve"><br><b>Read the bill.</b> Each first contact with its time, its reason and how to turn it off.</td>
    <td width="50%"><img src="docs/images/board.webp" alt="A telephone switchboard on which twelve images are plugged into github.com"><br><b>See who shares a line.</b> Choose a site, and the images that contact it light up.</td>
  </tr>
  <tr>
    <td><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/stack-dark.webp"><img src="docs/images/stack-light.webp" alt="Check my stack with a compose file of three services. Two contact somebody, one contacted nobody."></picture><br><b>Check your stack.</b> Paste a compose file and get the lines to add.</td>
    <td><picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/directory-dark.webp"><img src="docs/images/directory-light.webp" alt="The directory of all images, like a phone book, with the number of hosts each one contacts"></picture><br><b>Look up an image.</b> Or a host, and find everyone who contacts it.</td>
  </tr>
</table>

| | |
| --- | --- |
| **Release by release** | A change is computed from two recordings. Nobody writes it by hand. |
| **Explained** | Why a host is contacted and what is sent, as far as documentation and source code say, with links to both. |
| **Opt-outs, tried** | Where we could, we started the image again with the setting and say whether the contact was gone. |
| **A feed** | Every contact that began or stopped, as an [Atom feed](https://who-dialed.emreocel.com/feed.xml). |
| **By library** | [Libraries](https://who-dialed.emreocel.com/libraries.html) that make the contact inside several images, with the setting for each. |
| **Open data** | One JSON file per release in [`data/`](data), and [everything in one file](https://who-dialed.emreocel.com/api/index.json). |

## What we found

| | |
| --- | --- |
| Images recorded, in 222 releases | 149 |
| Contacted somebody before anyone had opened them | 57 |
| Contacted nobody | 92 |
| Contacts without any documentation that we found | 9 of 87 |
| Images started again with an opt-out, and the contact was gone | 34 of 40 |

<sub>State of 26 December 2026. The list says who was called. It does not say that the call was wrong.</sub>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/timeline-dark.webp">
  <img src="docs/images/timeline-light.webp" alt="When the contact began. ONNX Runtime contacts microsoft.com: Immich machine learning since 3.3.0, gone in 3.3.6, and LibreTranslate since 1.10.0. Liquibase contacts liquibase.com: Keycloak since 26.4.0, Metabase since 0.55.10, gone in 0.63.1.3, and Traccar since 6.9.0, gone in 6.10.0." width="100%">
</picture>

**In five images the contact came with a library.** The library had switched on usage reporting by default, the image took in the update, and the release notes of the image did not mention it. For Keycloak somebody else [measured the same](https://github.com/keycloak/keycloak/issues/56089#issuecomment-7968786238) a few days before us.

<details>
<summary><b>The five as a table</b></summary>
<br>

| Image | Library inside | Contacts | From release | Until |
|---|---|---|---|---|
| Immich machine learning | ONNX Runtime | Microsoft | 3.3.0, October 2026 | 3.3.6 |
| LibreTranslate | ONNX Runtime | Microsoft | 1.10.0, November 2026 | still in `latest` of 22 December 2026 |
| Keycloak | Liquibase | liquibase.com | 26.4.0, September 2025 | still in 26.8.4 |
| Metabase | Liquibase | liquibase.com | 0.55.10, July 2025 | 0.61.9, 0.62.5.2, 0.63.1.3 |
| Traccar | Liquibase | liquibase.com | 6.9.0, August 2025 | 6.10.0 |

We recorded releases on both sides of each change: one contacts this company, the other does not. The [list by library](https://who-dialed.emreocel.com/libraries.html) has the setting for each image.

</details>

**Updates change this in both directions.** Within a year 5 more images began to contact a new site, for example Portainer with 2.41.0 and Home Assistant with 2026.11.0. Tautulli went the other way: since 2.18.0 it no longer contacts Google Analytics before you have finished its setup.

**A setting does not always do what its name says.** We started 40 images again with a setting that sounds as if it stops the contact. In 34 of them the contact was gone. In Radarr, Sonarr and Prowlarr it stays when analytics are off. Directus without a license ignores `TELEMETRY=false`, which its documentation says too.

**It can be simple.** Pocket ID lists every service it contacts by itself on [one page](https://pocket-id.org/docs/advanced/hardening), each with the setting that stops it. A fresh start made two of these contacts, and with both settings it made none.

**Most of it is ordinary.** About a third of the contacts are update checks, and about one in six sends usage statistics. The others fetch things such as models, icons, plugin lists or prices. 28 of the 87 are documented only in part.

## Catch it before you release

In September 2026 the machine learning image of Immich took in an update of ONNX Runtime, a library which had started to send telemetry by default. From release 3.3.0 on the image contacted Microsoft seconds after it started. The maintainers switched it off in [3.3.6](https://github.com/immich-app/immich/releases/tag/v3.3.6) and wrote: "Unfortunately we missed that".

If you publish an image, let your workflow compare the new build with the released one:

```yaml
- uses: emreocell/who-dialed@v1
  with:
    old: ghcr.io/me/app:latest
    new: app:${{ github.sha }}      # an image you just built on this runner
    options: -e MODE=demo           # settings the image needs to start
    allow: example.org              # sites you added on purpose
```

The step fails when the new build contacts a site that the released one does not, and writes the list into the job summary. For Immich it would have taken 13 seconds.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/flow-dark.webp">
  <img src="docs/images/flow-light.webp" alt="A new release and the one before it are each recorded for 15 minutes: alone, with default settings, with private networks blocked, without a user. The comparison says whom the image contacts, why and how to turn it off, feeds a list of contacts that began or stopped, and lets a check fail before users notice." width="100%">
</picture>

1. A small probe container opens a network of its own. It blocks private addresses, mail and file sharing, and records the packets that leave.
2. The image joins that network and starts with its default settings. No port is opened, nothing of your machine is mounted.
3. Nobody uses it. After 15 minutes both containers are removed. A release that opened no port is not recorded, because it may have failed to start.
4. The name of a host comes from the TLS greeting or the HTTP request of its connection, otherwise from the DNS answer before it. Hosts are grouped by registrable domain with the [Public Suffix List](https://publicsuffix.org/).

The explanations were drafted with AI models from documentation and source code. Each one links its sources, so you can check it, and wrong ones can be [corrected](CONTRIBUTING.md).

A scheduled workflow looks for new releases every six hours. A release that contacts whom the one before it contacted goes to the site by itself. A new or missing contact waits in a pull request until a person has looked at it. The job that runs other people's images has no secrets and cannot write to this repository.

## Good to know

- A recording is evidence for one release, one start and 15 minutes. Contacts that need a user, a finished setup or more time are not seen.
- More time changed little: 52 images also ran longer, for 1 to 14 hours, 19 of them for at least 6. One contacted a further site after the first 15 minutes: Sonarr, thexem.info, after three hours.
- We made 256 of the recordings twice, hours apart. 255 contacted the same sites both times. The other one shows the limit: Metabase checks for updates twice a day at a random time, and only one of its two recordings caught it.
- The content of encrypted connections is not known. What is sent comes from documentation and source code.
- Several names can share one address. A connection that carries no name of its own gets the last name that was looked up for its address. Without a lookup only the address is shown.
- Images run on amd64 and from one network. A service may answer differently elsewhere.
- "We found no setting" means that we searched and found none on the date shown. It does not mean that none exists.

## Documentation

[Design and method](DESIGN.md) · [Recordings](data) · [Explanations](reasons) · [List of images](images.toml) · [Contributing](CONTRIBUTING.md)

Related work: [phonehome](https://github.com/12burb/phonehome) lists telemetry and update calls of thousands of applications from their source code. The paper on [DockerGym](https://www.securitee.org/files/dockergym_raid2025.pdf) recorded the traffic of many Docker Hub images once. This project repeats a small measurement for every release.

## Contributing

Add an image, correct an explanation, or try an opt-out. [CONTRIBUTING.md](CONTRIBUTING.md) shows how, and most of it is one entry in a text file.

## License

[MIT](LICENSE), for the code, the recordings and the explanations. The [Public Suffix List](https://publicsuffix.org/) keeps its own license, MPL-2.0. The fonts, Manrope and Geist Mono, are under the [Open Font License](site/assets/OFL.txt). The pictures of telephones were made with an image model.

Image names and trademarks belong to their owners. This project is not connected to any of them.

<p align="center">
  <br>
  <sub>Made by <a href="https://github.com/emreocell">Emre Öcel</a> · <a href="https://emreocel.com">emreocel.com</a></sub>
</p>
