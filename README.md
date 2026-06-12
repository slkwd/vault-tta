# Vault-TTA

A Vault-Tec/Fallout-style ASCII terminal client for the
[Traditional Tune Archive](https://tunearch.org) (TTA), a Semantic MediaWiki
devoted to traditional dance music.

Built with Python and [urwid](https://urwid.org). It is a pure HTTP client of
the MediaWiki Action API and Semantic MediaWiki, with an optional connection to
the experimental TTA AI Companion.

## Features

- **Login** via MediaWiki `clientlogin`
- **Search** with live suggestions, a properties panel (rhythm, key, region,
  composer, ...), annotation indicator, and "also known as" jump (`K`)
- **Preview** of tune pages and **Annotations** viewer
- **AI Companion** chat
- **Setup** screen for runtime options

## Requirements

- Python 3.12+ (developed on 3.14)
- `urwid`, `python-dotenv`
- Optional, for the full retro look: [cool-retro-term](https://github.com/Swordfish90/cool-retro-term)

## Quick start

```sh
python3 -m venv .venv
.venv/bin/pip install urwid python-dotenv
cp config/.env.example config/.env   # then edit endpoints if needed
.venv/bin/python main.py
```

Configuration lives in `config/.env` (see `config/.env.example`). The main
settings are `TTA_API_URL` (the MediaWiki API endpoint) and `TTA_RESPONSE_URL`
(the AI Companion endpoint).

## Keys

`F1` Help · `F2` Menu · `F3` Search · `F4` Setup · `F5` Companion · `F10` Quit
(on Mac keyboards use `fn` or enable "standard function keys"; legacy
fallbacks: `?`, `m`, `/`, `s`, `c`, `q`).

## Standalone macOS build

A self-contained app (no Python required) can be built with PyInstaller:

```sh
.venv/bin/pyinstaller --onedir --name vault-tta-bin \
  --add-data "config/.env:config" --collect-submodules urwid main.py
```

The `--collect-submodules urwid` flag is required (urwid uses lazy imports).
The packaged app also reads a user override at
`~/Library/Application Support/Vault-TTA/.env`.

## Notes

- `vault.py` is a small WebSocket bridge used to embed the terminal in the
  wiki site (server-side use; needs `aiohttp`).
- `assets/make_icon.py` generates the app icon (`Pillow` required).
