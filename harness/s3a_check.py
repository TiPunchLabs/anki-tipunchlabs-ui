"""S3a check in a disposable instance: theme, toolbar, overview and bottom bars, both themes, both sizes.

One launch per mode on fixture F, same native actions in both modes (so normalized end states compare):
light visit -> Preferences switch to dark at runtime (no restart: night-mode must be followed live) ->
dark visit -> kill switch (add-on mode: theme off through the config-updated action, live) -> visit again.
A visit = deck list, overview and the first question (no answer given) at 1280x800 and 1920x1080, with DOM
probes of the toolbar, main page and bottom bar; on the card page, the native Anki variables and the page
colours (F1: they must equal the native run's). Records the software-GL path: gldriver6, Anki's video driver,
each process's command line, software environment and GL libraries, and the WebGL renderer string.
Usage: uv run python -m harness.s3a_check <run> <native|addon>
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

from harness import snapshot
from harness.demo import descendants
from harness.paths import ADDON_SRC, FIXTURES
from harness.reviewer_driver import click_deck, wait_question
from harness.session import Session
from harness.software_gl import SOFTWARE_ENV

SIZES = ((1280, 800), (1920, 1080))
PROBE_JS = """(() => {
  const cs = s => { const e = document.querySelector(s); return e ? getComputedStyle(e) : null; };
  const decks = cs('#decks');
  return {
    night: document.documentElement.classList.contains('night-mode'),
    amuState: document.documentElement.dataset.amuState || null,
    amuLinks: [...document.querySelectorAll('link[href*="anki_tipunchlabs_ui"]')].map(l => l.href.split('/').pop()),
    bodyBg: getComputedStyle(document.body).backgroundColor,
    bodyFont: getComputedStyle(document.body).fontFamily.slice(0, 40),
    decksColor: decks ? decks.color : null,
    studyBg: cs('#study') ? cs('#study').backgroundColor : null,
    tableBg: cs('body > center > table') ? cs('body > center > table').backgroundColor : null,
  };
})()"""
CARD_VARS = (
    "--canvas",
    "--canvas-elevated",
    "--canvas-inset",
    "--fg",
    "--fg-subtle",
    "--fg-faint",
    "--fg-link",
    "--border",
    "--state-new",
    "--state-learn",
    "--state-review",
    "--button-bg",
    "--border-radius",
)
CARD_PAGE_JS = """(() => { const r = getComputedStyle(document.documentElement), qa = document.getElementById('qa');
  const vars = __VARS__; const out = {};
  for (const v of vars) out[v] = r.getPropertyValue(v).trim();
  return {vars: out, bodyBg: getComputedStyle(document.body).backgroundColor,
          bodyColor: getComputedStyle(document.body).color,
          qaColor: qa ? getComputedStyle(qa).color : null, qaFont: qa ? getComputedStyle(qa).fontFamily : null,
          amuLinks: [...document.querySelectorAll('link[href*="anki_tipunchlabs_ui"]')].map(l => l.href.split('/').pop())};
})()""".replace("__VARS__", json.dumps(list(CARD_VARS)))
WEBGL_JS = """(() => { const c = document.createElement('canvas');
  const g = c.getContext('webgl') || c.getContext('experimental-webgl');
  if (!g) return {webgl: false};
  const e = g.getExtension('WEBGL_debug_renderer_info');
  const out = {webgl: true, vendor: g.getParameter(e ? e.UNMASKED_VENDOR_WEBGL : g.VENDOR),
               renderer: g.getParameter(e ? e.UNMASKED_RENDERER_WEBGL : g.RENDERER)};
  const lose = g.getExtension('WEBGL_lose_context'); if (lose) lose.loseContext();
  return out; })()"""
GL_MARKERS = ("nvidia", "llvmpipe", "swrast", "libgallium", "libGLX_mesa", "libEGL_mesa", "libGLX_nvidia")


def gl_evidence(s: Session) -> dict[str, Any]:
    """gldriver6 content and the GL-related libraries mapped by the live Anki processes."""
    assert s.proc is not None
    procs: list[dict[str, Any]] = []
    for pid in descendants(s.proc.pid):
        p = Path(f"/proc/{pid}")
        try:
            cmd = (p / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace").strip()
            comm = (p / "comm").read_text().strip()
            maps = (p / "maps").read_text()
            env = dict(
                kv.split("=", 1) for kv in (p / "environ").read_bytes().decode(errors="replace").split("\0") if "=" in kv
            )
        except OSError:
            continue
        procs.append(
            {
                "pid": pid,
                "comm": comm,
                "cmdline": cmd[:600],
                "disable_gpu_flag": "--disable-gpu" in cmd,
                "gpu_process": "--type=gpu-process" in cmd,
                "software_env": {k: env.get(k) == v for k, v in SOFTWARE_ENV.items()},
                "gl_libs": sorted({ln.split()[-1] for ln in maps.splitlines() if any(m in ln for m in GL_MARKERS)}),
            }
        )
    return {
        "gldriver6": (s.base / "gldriver6").read_text().strip(),
        "processes": procs,
        "all_processes_software_env": all(all(p["software_env"].values()) for p in procs),
        "nvidia_mapped_by": [p["pid"] for p in procs if any("nvidia" in lib.lower() for lib in p["gl_libs"])],
        "anki_gl_state": _safe(lambda: s.drive("gl_state")["result"]),
        "webgl": _safe(lambda: s.eval("deckbrowser", WEBGL_JS)),
    }


def _safe(fn: Any) -> Any:
    """Informative probes must not abort a bounded run: record the error instead."""
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001 - evidence only
        return {"error": repr(exc)}


def probe_all(s: Session) -> dict[str, Any]:
    """Toolbar, main page and bottom bar probes (whatever main page is current)."""
    out = {}
    for role in ("toolbar", "deckbrowser", "overview", "bottom"):
        if role in s.roles():
            out[role] = s.eval(role, PROBE_JS)
    return out


def visit(s: Session, label: str, report: dict[str, Any]) -> None:
    """Deck list and overview at both sizes, with probes."""
    s.pointer_home()
    time.sleep(1.5)
    for w, h in SIZES:
        s.set_size(w, h)
        time.sleep(1.2)
        s.pointer_home()
        s.shot(f"{label}-decks-{w}")
    report[f"{label}-decks"] = probe_all(s)
    s.set_size(*SIZES[0])
    time.sleep(0.8)
    click_deck(s, "Python")
    s.wait_for(lambda: "overview" in s.roles(), 20, "overview")
    time.sleep(1.2)
    for w, h in SIZES:
        s.set_size(w, h)
        time.sleep(1.2)
        s.pointer_home()
        s.shot(f"{label}-overview-{w}")
    report[f"{label}-overview"] = probe_all(s)
    s.set_size(*SIZES[0])
    time.sleep(0.8)
    x, y = s.element_screen_xy("overview", "#study")
    s.x.click(x, y)
    wait_question(s)
    time.sleep(1.0)
    for w, h in SIZES:
        s.set_size(w, h)
        time.sleep(1.2)
        s.pointer_home()
        s.shot(f"{label}-question-{w}")
    report[f"{label}-review"] = {
        "toolbar": s.eval("toolbar", PROBE_JS),
        "bottom": s.eval("bottom", PROBE_JS),
        "card_page": s.eval("reviewer", CARD_PAGE_JS),
    }
    s.set_size(*SIZES[0])
    time.sleep(0.8)
    s.pointer_home()
    s.x.key("d")
    s.wait_for(lambda: "deckbrowser" in s.roles(), 20, "deck browser")


def run(run_name: str, mode: str) -> dict[str, Any]:
    """S3a check end to end (one launch)."""
    addons = {"anki_tipunchlabs_ui": ADDON_SRC} if mode == "addon" else None
    report: dict[str, Any] = {"run": run_name, "mode": mode}
    with Session(run_name, FIXTURES / "F" / "collection.anki2", addons=addons, driver=True) as s:
        s.start()
        report["gl"] = gl_evidence(s)
        visit(s, "light", report)
        report["switch_dark"] = s.drive("prefs_theme", index=2)
        time.sleep(2.5)
        s.pointer_home()
        s.shot("switch-dark-decks-1280")
        report["after-switch-no-redraw"] = probe_all(s)
        visit(s, "dark", report)
        if mode == "addon":
            conf = {"features": {"theme": False, "deck_screen": True, "reviewer": True}, "deck_screen_today_block": True}
            report["kill_theme"] = s.drive("write_config", addon="anki_tipunchlabs_ui", conf=conf)
        time.sleep(2.0)
        visit(s, "themeoff", report)
        report["exit_code"] = s.quit()
        doc = s.snapshot("end")
    fixture_doc = json.loads((FIXTURES / "F" / "snapshot-fixture.json").read_text())
    report["logical_sha256"] = doc["logical_sha256"]
    report["net_effect"] = snapshot.net_effect(fixture_doc, doc)
    (s.out / "s3a-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    return report


if __name__ == "__main__":
    rep = run(sys.argv[1], sys.argv[2])
    print(json.dumps({k: rep[k] for k in ("run", "mode", "exit_code", "logical_sha256")}, indent=2))
    print(json.dumps(rep["gl"], indent=2))
