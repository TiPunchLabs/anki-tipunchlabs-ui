"""Anki TiPunchLabs UI: hooks-only TiPunch Labs reskin of Anki 26.09. AGPL-3.0-or-later."""

from __future__ import annotations

try:
    from .main import setup

    setup()
except Exception as exc:  # noqa: BLE001 - never break Anki start-up; report and stay native
    import traceback

    print(f"[anki-tipunchlabs-ui] disabled at start-up: {exc!r}", flush=True)
    traceback.print_exc()
