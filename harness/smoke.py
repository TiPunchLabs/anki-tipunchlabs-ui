"""Smoke test of the riskiest link: Xvfb, preflighted native launch, XTEST key, screenshot, DevTools."""

from __future__ import annotations

import json
import sys
import time

from harness import base as basemod
from harness import cdp, launch
from harness.paths import RUNS_EVIDENCE
from harness.x11 import X72, screenshot


def main(run: str) -> int:
    """Launch native Anki on an empty disposable base, probe it, then quit with Ctrl+Q."""
    launch.start_xvfb()
    b = basemod.make_base(run, fixture=None)
    env = {"ANKI_BASE": str(b), "ANKI_SINGLE_INSTANCE_KEY": basemod.new_key(run)}
    proc = launch.start_anki(run, devtools_port=9372, timeout_s=300, env_source=env)
    out = RUNS_EVIDENCE / run
    pages = cdp.wait_for_devtools(9372, timeout=90)
    time.sleep(6)
    roles = cdp.pages_by_role(9372)
    (out / "devtools-pages.json").write_text(
        json.dumps({k: v.get("url") for k, v in roles.items()}, indent=2)
    )
    screenshot(out / "01-start.png")
    x = X72()
    x.move(960, 400)
    print("focus:", x.focused_window_name())
    x.key("a")
    time.sleep(3)
    screenshot(out / "02-after-key-a.png")
    x.key("Escape")
    time.sleep(1)
    x.move(960, 400)
    x.key("ctrl+q")
    code = proc.wait(60)
    print("pages:", len(pages), "roles:", list(roles), "exit:", code)
    if code is None:
        proc.terminate()
        print("exit after terminate:", proc.wait(30))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
