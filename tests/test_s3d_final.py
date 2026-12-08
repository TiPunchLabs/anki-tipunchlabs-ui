"""S3d final-pass summary and install comparison logic (synthetic reports, no Anki)."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from harness import final_summary as fs
from harness.s3d_check import installed_vs_package

GL = {"processes": [{"pid": 1}], "gldriver6": "software", "all_processes_software_env": True, "nvidia_mapped_by": []}


def test_gl_and_run_status() -> None:
    assert fs.gl_ok({"gl": GL})
    assert not fs.gl_ok({"gl": {**GL, "nvidia_mapped_by": [7]}})
    assert not fs.gl_ok({"gl": {**GL, "gldriver6": "auto"}})
    assert fs.run_ok({"exit_code": 0, "phases": {"a": "ok"}, "n_phases": 1})
    assert not fs.run_ok({"exit_code": 0, "phases": {"a": "ok"}, "n_phases": 2})
    assert not fs.run_ok({"exit_code": 124})
    assert not fs.run_ok(None)


def _fr(**over: object) -> dict:
    strings = {
        "title": "PAQUETS",
        "caption": "MES PAQUETS",
        "sub": "5 paquets · 204 à étudier aujourd'hui",
        "extras": ["Révisions · 7 j", "Rétention réelle · 7 j", "Séance ≈ estimation", "Mûres · intervalle ≥ 21 j"],
        "tiles": ["À réviser", "Nouvelles", "En cours", "Aujourd’hui"],
    }
    strings.update(over)
    return {
        "strings": strings,
        "about": {"text": "Anki 26.09.5 (versions testées 26.09.x : oui)\nFonctions actives : theme"},
        "about_menu": {"found": 1},
    }


def test_french_strings_check() -> None:
    assert fs.check_fr(_fr())["ok"]
    assert not fs.check_fr(_fr(caption="MY DECKS"))["ok"]
    assert not fs.check_fr(_fr(tiles=["Due", "New", "Learn", "Today"]))["ok"]
    bad = _fr()
    bad["about"]["text"] = "Active features: theme"
    assert not fs.check_fr(bad)["ok"]


def test_installed_files_against_package(tmp_path: Path) -> None:
    pkg = tmp_path / "p.ankiaddon"
    with zipfile.ZipFile(pkg, "w") as zf:
        zf.writestr("manifest.json", json.dumps({"human_version": "0.1.0"}))
        zf.writestr("web/a.css", "x")
    folder = tmp_path / "inst"
    (folder / "web").mkdir(parents=True)
    (folder / "manifest.json").write_text(json.dumps({"human_version": "0.1.0"}))
    (folder / "web" / "a.css").write_text("x")
    (folder / "meta.json").write_text("{}")
    (folder / "__pycache__").mkdir()
    (folder / "__pycache__" / "m.pyc").write_bytes(b"0")
    assert installed_vs_package(folder, pkg)["ok"]
    (folder / "web" / "a.css").write_text("y")
    res = installed_vs_package(folder, pkg)
    assert not res["ok"] and res["differ"] == ["web/a.css"]
    (folder / "web" / "a.css").write_text("x")
    (folder / "stray.py").write_text("")
    assert not installed_vs_package(folder, pkg)["ok"]


def test_only_image_occlusion_pages_fall_under_the_viewport_reservation(monkeypatch, tmp_path: Path) -> None:
    from harness import s3b_compare

    diffs = {"dark/Image Occlusion/question": ["qaHtml_sha256"], "dark/Cloze/question": ["qaHtml_sha256"]}
    monkeypatch.setattr(
        s3b_compare, "compare_cards", lambda n, a, d: {"pages": 26, "differences": diffs, "viewport_dependent": {}}
    )
    monkeypatch.setattr(s3b_compare, "compare_shortcuts", lambda n, a: {"driven": 51, "all_ok": True})
    monkeypatch.setattr(s3b_compare, "compare_kill", lambda n, a: {"ok": True})
    monkeypatch.setattr(s3b_compare, "check_ground", lambda a: {"ok": True})
    res = fs.check_s3b({}, {}, tmp_path, "p")
    assert not res["ok"] and list(res["other_differences"]) == ["dark/Cloze/question"]
    assert res["reservation_r2_io_pages"] == ["dark/Image Occlusion/question"]
    del diffs["dark/Cloze/question"]
    assert fs.check_s3b({}, {}, tmp_path, "p")["ok"]


def _s3a(themed: bool, off_links: list[str], off_bg: str = "rgb(44, 44, 44)") -> dict:
    on = ["fonts.css", "tokens.css", "theme.css", "toolbar.css", "overview.css"] if themed else []
    rep: dict = {"kill_theme": {"written": True}}
    for t in ("light", "dark"):
        for scr in ("decks", "overview", "review"):
            rep[f"{t}-{scr}"] = {"toolbar": {"amuLinks": on}, "overview": {"amuLinks": on}, "bottom": {"amuLinks": on}}
    for scr in ("decks", "overview", "review"):
        rep[f"themeoff-{scr}"] = {r: {"amuLinks": off_links, "bodyBg": off_bg} for r in ("toolbar", "overview", "bottom")}
    return rep


def test_s3a_theme_and_kill_switch() -> None:
    native = _s3a(False, [])
    assert fs.check_s3a(native, _s3a(True, []))["ok"]
    assert not fs.check_s3a(native, _s3a(True, ["toolbar.css"]))["ok"]
    assert not fs.check_s3a(native, _s3a(True, [], "rgb(0, 0, 0)"))["ok"]
    assert not fs.check_s3a(native, _s3a(False, []))["ok"]
