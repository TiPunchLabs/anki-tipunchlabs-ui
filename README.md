# Anki TiPunchLabs UI

A TiPunch Labs reskin and light dashboard for Anki Desktop, built as a hooks-only add-on:
no fork of Anki, no template edits, no collection writes beyond native user actions.

## Status

Proof of concept (S2). Not for daily use yet. Targets Anki 26.09.5 (point version 260905).

## Layout

- `addon/` - the add-on package (hooks, capability gate, per-feature kill switches, static CSS/JS, bundled fonts).
- `harness/` - isolated launch script with a mandatory preflight, fixture builder, snapshot/normalize/compare, scenario drivers.
- `tests/` - pytest (preflight, data adapters, normalizer) and Playwright fixture tests for the CSS.

## License

AGPL-3.0-or-later (see `LICENSE`). Bundled fonts are under the SIL Open Font License 1.1 (see `addon/web/fonts/`).
