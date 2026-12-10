# Contributing

Thanks for your interest. This is a small project, so the process is light.

- **Bugs and ideas**: open a GitHub issue. Include your Anki version (Help > About), your OS, the add-on version
  (Tools > "Anki TiPunchLabs UI: about") and, for display bugs, a screenshot.
- **Pull requests**: branch from `main`, keep each PR focused, and use
  [Conventional Commits](https://www.conventionalcommits.org/) messages (`feat:`, `fix:`, `docs:`, `chore:`...).
- **Before opening a PR**:

  ```bash
  uv sync
  uv run pytest
  uv run ruff check . && uv run ruff format --check .
  ```

- **Ground rules of the add-on**: it uses hooks only. It must not edit card templates or fields, and must not write
  to the collection except through Anki's own actions. Every feature keeps a config switch that brings the native
  screen back.
- **Licence**: by contributing, you agree that your contribution is released under the project's licence (see
  `LICENSE`).
