#!/usr/bin/env bash
# Owner demo of the POC: a disposable Anki 26.09.5 with the add-on and fixture F on the laptop screen.
# Your own Anki, profile and add-ons are never used. Options: --theme dark, --dry-run.
set -euo pipefail
cd "$(dirname "$0")/.."
exec uv run python -m harness.demo "$@"
