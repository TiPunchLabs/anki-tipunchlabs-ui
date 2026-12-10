# Anki TiPunchLabs UI

🇬🇧 English | [🇫🇷 Français](README.fr.md) | [🇪🇸 Español](README.es.md)

A TiPunchLabs reskin and light dashboard for Anki Desktop, built as a hooks-only add-on: no fork of Anki,
no card template edits, and no writes to your collection beyond Anki's own actions that you trigger.

![Deck screen, light theme](docs/images/deck-screen-light.png)

## Screenshots

| | Light | Dark |
|---|---|---|
| Deck screen | ![Deck screen, light](docs/images/deck-screen-light.png) | ![Deck screen, dark](docs/images/deck-screen-dark.png) |
| Deck overview | ![Overview, light](docs/images/overview-light.png) | ![Overview, dark](docs/images/overview-dark.png) |
| Review (answer side) | ![Reviewer, light](docs/images/reviewer-light.png) | ![Reviewer, dark](docs/images/reviewer-dark.png) |

The screenshots come from a synthetic test collection, not from real study data.

## Features

- **Theme**: TiPunchLabs colours, fonts (Space Grotesk, JetBrains Mono) and spacing on the top toolbar, the deck
  overview and the bottom bars, in light and dark mode.
- **Deck screen dashboard**: a header, four "today" tiles (due, new, learning, studied), a 7-day strip
  (answers per day, true retention), an estimated session time, the mature share per top-level deck, and a
  12-month calendar heatmap. All figures are Anki's own, computed read-only in the background.
- **Review screen**: a restyled bottom bar (answer buttons keep Anki's intervals and shortcuts), the current deck and
  the remaining counts in the toolbar, session progress, a star showing whether the note is marked (clicking it runs
  Anki's own Mark Note), and a shortcuts help window (`?`).
- **Optional extras** (off by default): tag chips in the review toolbar, and a monospace block style for the
  `<pre>`/`<code>` already in your cards.
- English and French interface strings, following Anki's language.

Card templates and fields are never edited.

## Compatibility

- Minimum Anki version: **26.09** (`min_point_version` 260900 in `addon/manifest.json`).
- Tested on Anki **26.09.5** (Linux).
- Built-in capability gate:
  - Before 26.09, nothing is changed.
  - From 26.09 through 26.11.x, every feature can run.
  - Above 26.11.x, only the theme stays on until a newer version of the add-on is tested.
  - A feature also stays off when a hook it needs is missing.
- If Anki's experimental Svelte reviewer is enabled, the review screen is left native.

## Install

- **From AnkiWeb** (once published): Tools > Add-ons > Get Add-ons, then paste the code `<ANKIWEB_CODE>`.
- **From a file**: download `anki_tipunchlabs_ui-<version>.ankiaddon` from the
  [GitHub releases](https://github.com/TiPunchLabs/anki-tipunchlabs-ui/releases) (or build it, see below), then
  Tools > Add-ons > Install from file. Restart Anki.

## Configuration

Tools > Add-ons > Anki TiPunchLabs UI > Config. Every key is documented in [`addon/config.md`](addon/config.md)
(French: [`addon/config.fr.md`](addon/config.fr.md)). The screen refreshes when you save.
Tools > "Anki TiPunchLabs UI: about" shows the add-on version, the Anki version and the active features.

## Turning features off

- Each area has its own kill switch in the config: `features.theme`, `features.deck_screen`, `features.reviewer`.
  Set one to `false` and that screen goes back to native.
- The smaller extras (heatmap, session progress, review header, shortcuts help, star, tag chips, code blocks) each
  have their own `true`/`false` key.
- To turn everything off, disable the add-on in Tools > Add-ons and restart Anki.

## Known conflicts

- **Modern Stats Dashboard** (AnkiWeb 1063901297): it draws its own deck screen dashboard, so this add-on's deck screen
  steps back. The theme and the review screen stay on.
- **Review Heatmap** (AnkiWeb 1771074083): only this add-on's heatmap steps back.
- A notice is shown once when a conflict is detected.

## Building from source

Requires [uv](https://docs.astral.sh/uv/) and Python 3.13.

```bash
uv sync
uv run python scripts/build_ankiaddon.py          # writes dist/anki_tipunchlabs_ui-<version>.ankiaddon + .sha256
```

The build is reproducible. It packages only the files under `addon/` that git tracks at the given commit
(`--ref`, default `HEAD`), so caches and local files cannot slip in.

## Tests

```bash
uv sync
PLAYWRIGHT_BROWSERS_PATH=scratch/ms-playwright uv run playwright install chromium   # once
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

- `tests/` holds unit tests and Playwright tests that load the add-on's CSS into captured pages.
- `harness/` drives a disposable Anki instance on a private Xvfb display. It is used for visual checks and is
  Linux only.

## Contributing and security

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md). Changes are listed in
[CHANGELOG.md](CHANGELOG.md).

## License

MIT, Copyright (c) 2026 TiPunchLabs (see [`LICENSE`](LICENSE)).

### Licensing exceptions

- `tests/fixtures/pages/`: test pages captured from Anki. They embed Anki's own CSS and markup, so they stay under
  AGPL-3.0-or-later (Ankitects), as explained in [`tests/fixtures/pages/NOTICE`](tests/fixtures/pages/NOTICE).
  They are test data only and are never shipped in the add-on package.
- `addon/web/fonts/`: Space Grotesk and JetBrains Mono, under the SIL Open Font License 1.1 (licence texts next to
  the fonts).
