# Changelog

All notable changes to this project are listed here. Versions are the add-on's `human_version` (`addon/manifest.json`).
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Changed
- Licence changed from AGPL-3.0-or-later to MIT (Copyright 2026 TiPunchLabs). Exception: the test pages in
  `tests/fixtures/pages/` were captured from Anki and stay under AGPL-3.0-or-later (see their `NOTICE`). They are
  never shipped in the add-on. The package now includes `LICENSE.txt`.
- Project renamed from "Anki Modern UI" to "Anki TiPunchLabs UI". The add-on package id is now
  `anki_tipunchlabs_ui` (it was `anki_modern_ui`). The old id is a separate add-on for Anki: remove it after
  installing this one, and set your config again if you had changed it (#10).

### Added
- READMEs in English, French and Spanish, contributing and security notes, and an AnkiWeb publishing guide.

## [0.2.0] - 2026-12-09

### Added
- Review screen: session progress, current deck and remaining counts in the toolbar, a mark star that runs Anki's
  Mark Note, and a shortcuts help window (`?`) (#7).
- Deck screen: 12-month calendar heatmap, which steps back when Review Heatmap is enabled (#8).
- Opt-in card styling: monospace blocks for `<pre>`/`<code>` in cards and tag chips in the review toolbar, both off
  by default (#9).

## [0.1.0] - 2026-12-08

### Added
- Theme layer: TiPunchLabs tokens, bundled fonts (Space Grotesk, JetBrains Mono, SIL OFL 1.1), toolbar, overview and
  bottom bars, light and dark (#3).
- Reviewer bottom bar redesign; the bars adopt the card's background (#4).
- Deck screen dashboard: today tiles, 7-day activity and retention, session estimate, mature share per deck. It
  steps back when Modern Stats Dashboard is enabled (#5).
- French interface strings, an about dialog, and a reproducible `.ankiaddon` build (`scripts/build_ankiaddon.py`)
  (#6).
- Capability gate (Anki version, required hooks, known conflicts) with a kill switch per feature (#1).
- Test harness: an isolated, preflighted Anki launch on a private Xvfb display, a synthetic fixture collection, and
  Playwright CSS fixture tests (#1, #2).
