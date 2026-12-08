#!/usr/bin/env bash
# Owner demo of the MVP: a disposable Anki 26.09.5 with the add-on and today's demo collection on the laptop
# screen (eDP-1), software rendering, launch preflight. Your own Anki, profile and add-ons are never used.
# Options: --theme dark, --lang en (default: French interface), --dry-run.
set -euo pipefail
cd "$(dirname "$0")/.."
exec uv run python -m harness.demo "$@"
