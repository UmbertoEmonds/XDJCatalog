# XDJ Catalog

<p align="center"><img src="docs/screenshot.png" width="640" alt="Phone page: track list with XDJ numbers, BPM and Camelot keys, and the compatible-tracks filter"></p>

A Mac app that catalogs everything you can play on a **Pioneer XDJ-R1** — rekordbox USB sticks, burned CDs, store-bought CDs — and publishes it as an offline-capable phone page.

The XDJ-R1 only has a one-line display, and the remotebox tablet app that used to browse it is no longer installable. XDJ Catalog gives you the full list on your phone instead, with **the exact number the XDJ screen shows** for each track (playlist position for USB, track number for CDs), plus BPM and key to prepare your mix.

## Features

- **Plug and forget**: insert a USB stick or a CD, the app does the rest and the phone page updates itself.
- **rekordbox USB sticks**: reads `PIONEER/rekordbox/export.pdb` directly (no dependency) — positions match the XDJ display, BPM and key come from rekordbox.
- **Audio CDs**: identified via MusicBrainz DiscID and CD-TEXT, numbered (`CD-001`…), ripped and analyzed with Essentia.
- **Data CDs** (MP3/WAV/AIFF): listed from files and tags.
- **Honest values**: rekordbox is the source of truth; Essentia estimates are flagged as such, doubtful positions are shown as doubtful.
- **Phone page**: published over HTTPS on Netlify, installable on the home screen (iPhone and Android), works offline, full-screen.
  - Search, sort by XDJ order / BPM / key / title
  - Camelot + classical key notation, color-coded
  - **Compatible tracks**: tap a track, then the wheel icon to see harmonically compatible tracks (same key, relative major/minor, ±1 on the Camelot wheel, BPM within ±6 %)
- **Read-only**: never writes to your rekordbox database.

## Requirements

- macOS 12+ (Apple Silicon or Intel), Python 3.10+, [Homebrew](https://brew.sh)
- Optional: `libcdio` (installed by the script) for CD-TEXT
- Optional: a [Netlify](https://www.netlify.com) personal access token to publish the phone page

## Install

```sh
git clone https://github.com/UmbertoEmonds/XDJCatalog.git
cd XDJCatalog
./install.sh
```

This creates a Python virtualenv, installs dependencies and builds **XDJ Catalogue.app** in `/Applications` (or `~/Applications`).

## Usage

1. Launch **XDJ Catalogue**.
2. Plug in a rekordbox USB stick or insert a CD — the catalog updates automatically.
3. Paste your Netlify token in the app once; the page is published and republished on each change. The token is stored in the macOS Keychain.
4. Open the page URL on your phone and add it to the home screen for full-screen, offline use.

At home, the page is also served on your local network (`http://<mac-ip>:8000/`).

Your catalog and generated site live in `data/`, which is git-ignored.

## Development

```sh
.venv/bin/python -m pytest
```

| Path | Role |
|------|------|
| `xdjcat/` | App engine: USB/CD detection, rekordbox PDB reader, CD lookup and ripping, analysis, catalog store, site build, Netlify publishing |
| `ui/` | Mac window (pywebview) |
| `web/` | Phone page, manifest and service worker |
| `docs/` | Design specs and implementation plans (in French) |
| `rb_catalog.py`, `analyze_compare.py`, `template.html` | First prototype scripts |

## Acknowledgements

The rekordbox `export.pdb` format is documented by [Deep Symmetry's crate-digger](https://github.com/Deep-Symmetry/crate-digger).

## License

[MIT](LICENSE) © 2026 Umberto Emonds
