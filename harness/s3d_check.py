"""S3d checks in disposable instances: the French interface run and the install-from-package run.

fr: one launch with Anki's interface in French (prefs defaultLang fr_FR): deck screen and overview in both themes
    and sizes, the first question, the about text; probes of the add-on's own strings and of native ones.
install: launch 1 has the harness driver only and installs the built .ankiaddon through AddonManager.install (what
    Tools > Add-ons > Install from file runs); launch 2 restarts the same base and smokes every screen: deck screen
    and overview in both themes and sizes, the first question with its bottom bar, the about text. The installed
    files are then compared with the package members.
Usage: uv run python -m harness.s3d_check <run> fr | install <package.ankiaddon>
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from harness import base as basemod
from harness import snapshot
from harness.paths import ADDON_SRC, FIXTURES
from harness.s3a_check import gl_evidence, visit
from harness.s3c_check import _phase, dash, focus_main, screens, to_decks, wait_decks
from harness.session import Session

ABOUT = {"fr": "Anki TiPunchLabs UI : à propos", "en": "Anki TiPunchLabs UI: about"}
STRINGS_JS = """(() => { const q = s => document.querySelector(s);
  return {title: q('.amu-head__title') && q('.amu-head__title').innerText,
          sub: q('.amu-head__sub') && q('.amu-head__sub').innerText,
          caption: q('caption') && q('caption').innerText,
          tiles: [...document.querySelectorAll('#amu-today .amu-tile__label')].map(e => e.innerText),
          extras: [...document.querySelectorAll('#amu-extras .amu-tile__label')].map(e => e.innerText),
          study: q('#amu-study') && q('#amu-study').innerText,
          native_header: [...document.querySelectorAll('tr th, tr td.count')].map(e => e.innerText).slice(0, 6),
          studiedToday: q('#studiedToday') && q('#studiedToday').innerText}; })()"""


def about(s: Session, lang: str, report: dict[str, Any]) -> None:
    """Open the about box from the Tools menu, read it, close it."""
    report["about_menu"] = s.drive("trigger_menu", text=ABOUT[lang])["result"]
    time.sleep(1.5)
    report["about"] = s.drive("window_text", title="Anki TiPunchLabs UI")["result"]
    s.drive("close_window", title="Anki TiPunchLabs UI")
    time.sleep(1.0)
    focus_main(s)


def oracle_and_dashboard(s: Session, report: dict[str, Any]) -> None:
    report["oracle"] = s.drive("oracle")["result"]
    report["dashboard"] = dash(s)
    report["strings"] = s.eval("deckbrowser", STRINGS_JS)
    report["controller"] = s.drive("controller_state")["result"]


def _finish(s: Session, report: dict[str, Any]) -> None:
    (s.out / "s3d-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    focus_main(s)
    report["exit_code"] = s.quit()
    doc = s.snapshot("end")
    report["logical_sha256"] = doc["logical_sha256"]
    report["net_effect"] = snapshot.net_effect(json.loads((FIXTURES / "F" / "snapshot-fixture.json").read_text()), doc)


def run_fr(run_name: str) -> dict[str, Any]:
    """French interface: own strings in French, native strings Anki's own French."""
    report: dict[str, Any] = {"run": run_name, "mode": "fr"}
    with Session(
        run_name, FIXTURES / "F" / "collection.anki2", addons={"anki_tipunchlabs_ui": ADDON_SRC}, driver=True, lang="fr_FR"
    ) as s:
        s.start()
        phases: list[tuple[str, Callable[[], None]]] = [
            ("start", lambda: (report.update(gl=gl_evidence(s)), wait_decks(s, True))),
            ("strings", lambda: oracle_and_dashboard(s, report)),
            ("screens", lambda: screens(s, report, True)),
            ("review", lambda: (visit(s, "fr", report), to_decks(s, True))),
            ("about", lambda: about(s, "fr", report)),
        ]
        report["n_phases"] = len(phases)
        try:
            for name, fn in phases:
                if not _phase(report, name, fn):
                    break
        finally:
            _finish(s, report)
    (s.out / "s3d-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    return report


def installed_vs_package(folder: Path, pkg: Path) -> dict[str, Any]:
    """sha256 of every package member against the installed file (Anki adds meta.json; Python adds caches)."""
    with zipfile.ZipFile(pkg) as zf:
        want = {n: hashlib.sha256(zf.read(n)).hexdigest() for n in zf.namelist()}
    have = {
        str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in folder.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    }
    extra = sorted(set(have) - set(want))
    return {
        "members": len(want),
        "missing": sorted(set(want) - set(have)),
        "differ": sorted(n for n in want if n in have and have[n] != want[n]),
        "extra": extra,
        "ok": set(want) <= set(have) and all(have[n] == want[n] for n in want) and extra in ([], ["meta.json"]),
    }


def run_install(run_name: str, pkg: Path) -> dict[str, Any]:
    """Install from the package (launch 1), restart and smoke every screen (launch 2)."""
    pkg = pkg.resolve()
    report: dict[str, Any] = {
        "run": run_name,
        "mode": "install",
        "package": str(pkg),
        "package_sha256": hashlib.sha256(pkg.read_bytes()).hexdigest(),
    }
    with Session(f"{run_name}-1", FIXTURES / "F" / "collection.anki2", driver=True) as s1:
        s1.start()
        report["before_install"] = s1.drive("state")["result"]
        report["install"] = s1.drive("install_package", path=str(pkg), timeout=60)["result"]
        time.sleep(1.0)
        report["after_install"] = s1.drive("state")["result"]
        focus_main(s1)
        report["exit_code_1"] = s1.quit()
        base = s1.base
    folder = base / "addons21" / "anki_tipunchlabs_ui"
    report["meta"] = json.loads((folder / "meta.json").read_text()) if (folder / "meta.json").exists() else None
    with Session(f"{run_name}-2", None, reuse_base=base, driver=True) as s:
        s.start()
        phases: list[tuple[str, Callable[[], None]]] = [
            ("start", lambda: (report.update(gl=gl_evidence(s)), wait_decks(s, True))),
            ("loaded", lambda: oracle_and_dashboard(s, report)),
            ("screens", lambda: screens(s, report, True)),
            ("review", lambda: (visit(s, "pkg", report), to_decks(s, True))),
            ("about", lambda: about(s, "en", report)),
        ]
        report["n_phases"] = len(phases)
        try:
            for name, fn in phases:
                if not _phase(report, name, fn):
                    break
        finally:
            _finish(s, report)
    report["files"] = installed_vs_package(folder, pkg)
    report["base_listing_end"] = len(basemod.listing(base))
    (s.out / "s3d-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    return report


if __name__ == "__main__":
    mode = sys.argv[2]
    rep = run_fr(sys.argv[1]) if mode == "fr" else run_install(sys.argv[1], Path(sys.argv[3]))
    print(json.dumps({k: rep.get(k) for k in ("run", "mode", "phases", "exit_code", "logical_sha256")}, indent=2))
    ok = all(v == "ok" for v in rep.get("phases", {}).values()) and len(rep.get("phases", {})) == rep["n_phases"]
    if mode == "install":
        ok = ok and rep["files"]["ok"] and rep["install"].get("type") == "InstallOk"
    sys.exit(0 if ok else 1)
