"""S3d final pass verdict: reads every run report of one pass prefix and states, check by check, what is green.

Green means:
- every launch exited 0 and completed all its phases;
- software GL in every recorded process (gldriver6 software, the full SOFTWARE_ENV, no NVIDIA library mapped);
- normalized end state: native = add-on for the S3a, S3b and S3c pairs (0 differences);
- S3b comparator: shortcuts, kill switch and R8 ground ok; card pages equal except the Image Occlusion pages, the
  known viewport reservation (R2, D-S3B-VIEWPORT), named here and never hidden;
- S3c comparator: AC1 (deck screen and, since S3d, overview bands), AC2 figures, AC3 actions, AC4, AC5 timings;
- S3d French run: the add-on's own strings in French, native strings Anki's own French, about in French;
- S3d install run: installed by AddonManager.install, files equal to the package members, every screen themed
  after the restart, the about text names the package version;
- S4a review extras (harness.s4a_judge): figures equal Anki's, bars and card viewport unchanged, mark through the
  native action, help bound to free keys only, each kill switch, French strings; native = add-on end state.
- S4b heatmap (harness.s4b_judge): per-day counts equal Anki's Reviews graph, layout in both themes and sizes,
  its switch, French strings, the Review Heatmap step-back, the background budget; native = add-on end state.
- S4c opt-in card styling (harness.s4c_judge): off by default, code blocks styled inside #qa only with the card
  content, ground and viewport unchanged, tag chips equal to the note's tags, their switches, French strings.
  The S3/S4a/S4b runs above use the default config, so they also show that both switches off change nothing.
Usage: uv run python -m harness.final_summary <evidence-dir> <prefix> <package> <out.json>
"""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path
from typing import Any

from harness import s3b_compare, s3c_compare, s4a_judge, s4b_judge, s4c_judge, snapshot

FR_OWN = {"title": "PAQUETS", "caption": "MES PAQUETS"}
FR_EXTRAS = ("RÉVISIONS · 7 J", "RÉTENTION RÉELLE · 7 J", "SÉANCE ≈ ESTIMATION", "MÛRES · INTERVALLE ≥ 21 J")


def _load(path: Path) -> dict[str, Any] | None:
    return json.loads(path.read_text()) if path.is_file() else None


def gl_ok(rep: dict[str, Any]) -> bool:
    """Software rendering in every process of the run."""
    gl = rep.get("gl") or {}
    return (
        bool(gl.get("processes"))
        and gl.get("gldriver6") == "software"
        and gl.get("all_processes_software_env") is True
        and not gl.get("nvidia_mapped_by")
    )


def run_ok(rep: dict[str, Any] | None) -> bool:
    """Exit 0 and, where the run has phases, all of them ok."""
    if not rep or rep.get("exit_code") != 0:
        return False
    phases = rep.get("phases")
    return phases is None or (all(v == "ok" for v in phases.values()) and len(phases) == rep.get("n_phases", len(phases)))


def normalized(n: dict[str, Any] | None, a: dict[str, Any] | None, runs: Path, pn: str, pa: str) -> dict[str, Any]:
    """Native and add-on end states, compared after normalization."""
    sn, sa = runs / pn / "snapshot-end.json", runs / pa / "snapshot-end.json"
    if not (sn.is_file() and sa.is_file()):
        return {"ok": False, "reason": "snapshot missing"}
    diff = snapshot.compare(json.loads(sn.read_text()), json.loads(sa.read_text()))
    return {"ok": not diff, "differences": len(diff), "first": diff[:5]}


THEME_SHEETS = {"toolbar": "toolbar.css", "overview": "overview.css", "bottom": "theme.css"}


def check_s3a(n: dict[str, Any], a: dict[str, Any]) -> dict[str, Any]:
    """S3a theme and its kill switch, on the screens the theme feature owns (toolbar everywhere, overview page and
    its bottom bar): themed in light and dark; with the theme off, no add-on sheet and the native ground."""
    problems = []
    for theme in ("light", "dark"):
        for screen in ("decks", "overview", "review"):
            if THEME_SHEETS["toolbar"] not in a[f"{theme}-{screen}"]["toolbar"].get("amuLinks", []):
                problems.append(f"{theme}-{screen}: toolbar not themed")
        for role in ("overview", "bottom"):
            if THEME_SHEETS[role] not in a[f"{theme}-overview"][role].get("amuLinks", []):
                problems.append(f"{theme}-overview: {role} not themed")
    owned = [
        ("decks", "toolbar"),
        ("overview", "toolbar"),
        ("review", "toolbar"),
        ("overview", "overview"),
        ("overview", "bottom"),
    ]
    for screen, role in owned:
        x, y = n[f"themeoff-{screen}"][role], a[f"themeoff-{screen}"][role]
        if y.get("amuLinks"):
            problems.append(f"themeoff-{screen}: {role} still carries {y['amuLinks']}")
        if x.get("bodyBg") != y.get("bodyBg"):
            problems.append(f"themeoff-{screen}: {role} ground {y.get('bodyBg')} != native {x.get('bodyBg')}")
    return {"ok": not problems and bool(a.get("kill_theme")), "problems": problems, "kill_theme": a.get("kill_theme")}


def check_s3b(n: dict[str, Any], a: dict[str, Any], runs: Path, p: str) -> dict[str, Any]:
    """S3b comparator; Image Occlusion card-page differences are the named R2 reservation."""
    cards = s3b_compare.compare_cards(n, a, (runs / f"{p}-b-n", runs / f"{p}-b-a"))
    shortcuts, kill, r8 = s3b_compare.compare_shortcuts(n, a), s3b_compare.compare_kill(n, a), s3b_compare.check_ground(a)
    io = {k: v for k, v in cards["differences"].items() if k.split("/")[1:2] == ["Image Occlusion"]}
    other = {k: v for k, v in cards["differences"].items() if k not in io}
    return {
        "ok": shortcuts["all_ok"] and kill["ok"] and r8["ok"] and not other,
        "pages": cards["pages"],
        "other_differences": other,
        "reservation_r2_io_pages": sorted(io) + sorted(cards["viewport_dependent"]),
        "shortcuts_driven": shortcuts["driven"],
        "shortcuts_all_ok": shortcuts["all_ok"],
        "kill_ok": kill["ok"],
        "r8_ok": r8["ok"],
    }


def check_s3c(n: dict[str, Any], a: dict[str, Any], c: dict[str, Any]) -> dict[str, Any]:
    """S3c comparator, overview band included."""
    parts = {
        "ac1_screens": s3c_compare.screens(n, a),
        "ac2_figures": s3c_compare.figures(n, a),
        "ac3_actions": s3c_compare.actions(n, a),
        "ac4_kill_conflict": s3c_compare.kill_and_conflict(n, a, c),
        "ac5_timings": s3c_compare.timings(a),
    }
    return {
        "ok": all(p["ok"] for p in parts.values()),
        **{k: {"ok": v["ok"], "problems": v.get("problems")} for k, v in parts.items()},
        "bands": [
            {k: r.get(k) for k in ("screen", "max_gap", "vh", "band_ok", "native_max_gap")}
            for r in parts["ac1_screens"]["rows"]
        ],
    }


def check_fr(r: dict[str, Any]) -> dict[str, Any]:
    """Own strings in French (CSS uppercases them), native strings Anki's own, about in French."""
    s = r.get("strings") or {}
    up = lambda v: (v or "").upper()
    problems = []
    if up(s.get("title")) != FR_OWN["title"]:
        problems.append(f"title {s.get('title')!r}")
    if up(s.get("caption")) != FR_OWN["caption"]:
        problems.append(f"caption {s.get('caption')!r}")
    if "PAQUETS" not in up(s.get("sub")) or "À ÉTUDIER AUJOURD'HUI" not in up(s.get("sub")):
        problems.append(f"subline {s.get('sub')!r}")
    if tuple(up(x) for x in s.get("extras") or ()) != FR_EXTRAS:
        problems.append(f"extras {s.get('extras')!r}")
    if [t.upper() for t in s.get("tiles") or []][:3] != ["À RÉVISER", "NOUVELLES", "EN COURS"]:
        problems.append(f"native tile labels {s.get('tiles')!r}")
    text = (r.get("about") or {}).get("text") or ""
    if "Fonctions actives" not in text or "versions testées" not in text:
        problems.append("about not in French")
    if not (r.get("about_menu") or {}).get("found"):
        problems.append("French about menu entry not found")
    return {"ok": not problems, "problems": problems, "strings": s, "about": text}


def check_install(r: dict[str, Any], pkg: Path) -> dict[str, Any]:
    """Installed from the package, every screen themed after the restart."""
    with zipfile.ZipFile(pkg) as zf:
        version = json.loads(zf.read("manifest.json"))["human_version"]
    problems = []
    if (r.get("install") or {}).get("type") != "InstallOk":
        problems.append(f"install {r.get('install')}")
    if not (r.get("files") or {}).get("ok"):
        problems.append(f"files {r.get('files')}")
    active = (r.get("controller") or {}).get("active") or []
    if sorted(active) != ["deck_screen", "reviewer", "theme"]:
        problems.append(f"active {active}")
    text = (r.get("about") or {}).get("text") or ""
    if f"Anki TiPunchLabs UI {version}" not in text:
        problems.append("about does not name the package version")
    scr = s3c_compare.screens({}, r)
    if not scr["ok"]:
        problems.append(f"screens {scr['problems']}")
    rev = r.get("pkg-review") or {}
    if not rev.get("bottom") or not rev.get("toolbar"):
        problems.append("review screen not probed")
    elif not (rev["bottom"].get("amuLinks") and rev["toolbar"].get("amuLinks")):
        problems.append("review screen bars not themed")
    return {
        "ok": not problems,
        "problems": problems,
        "version": version,
        "about": text,
        "files": r.get("files"),
        "review": {k: rev.get(k) for k in ("toolbar", "bottom")},
        "meta_name": (r.get("meta") or {}).get("name"),
    }


def main(argv: list[str]) -> int:
    ev, p, pkg, out = Path(argv[1]), argv[2], Path(argv[3]), Path(argv[4])
    runs = ev / "runs"
    rep = {
        name: _load(runs / f"{p}-{name}" / file)
        for name, file in (
            ("a-n", "s3a-report.json"),
            ("a-a", "s3a-report.json"),
            ("b-n", "s3b-report.json"),
            ("b-a", "s3b-report.json"),
            ("c-n", "s3c-report.json"),
            ("c-a", "s3c-report.json"),
            ("c-c", "s3c-report.json"),
            ("d-fr", "s3d-report.json"),
            ("d-pkg-2", "s3d-report.json"),
            ("4a-n", "s4a-report.json"),
            ("4a-a", "s4a-report.json"),
            ("4a-fr", "s4a-report.json"),
            ("4b-n", "s4b-report.json"),
            ("4b-a", "s4b-report.json"),
            ("4b-fr", "s4b-report.json"),
            ("4b-c", "s4b-report.json"),
            ("4c-a", "s4c-report.json"),
            ("4c-fr", "s4c-report.json"),
        )
    }
    res: dict[str, Any] = {
        "runs": {
            k: {"present": v is not None, "ok": run_ok(v), "gl_software": gl_ok(v) if v else False} for k, v in rep.items()
        },
    }
    res["normalized"] = {
        s: normalized(rep[f"{s}-n"], rep[f"{s}-a"], runs, f"{p}-{s}-n", f"{p}-{s}-a") for s in ("a", "b", "c", "4a", "4b")
    }
    res["s3a"] = check_s3a(rep["a-n"], rep["a-a"]) if rep["a-n"] and rep["a-a"] else {"ok": False}
    res["s3b"] = check_s3b(rep["b-n"], rep["b-a"], runs, p) if rep["b-n"] and rep["b-a"] else {"ok": False}
    res["s3c"] = (
        check_s3c(rep["c-n"], rep["c-a"], rep["c-c"]) if all(rep[k] for k in ("c-n", "c-a", "c-c")) else {"ok": False}
    )
    res["s3d_fr"] = check_fr(rep["d-fr"]) if rep["d-fr"] else {"ok": False}
    res["s3d_install"] = check_install(rep["d-pkg-2"], pkg) if rep["d-pkg-2"] else {"ok": False}
    four = (rep["4a-n"], rep["4a-a"], rep["4a-fr"])
    res["s4a"] = s4a_judge.judge(*four) if all(four) else {"ok": False, "problems": "report missing"}
    s4b = (rep["4b-n"], rep["4b-a"], rep["4b-fr"], rep["4b-c"])
    res["s4b"] = s4b_judge.judge(*s4b) if all(s4b) else {"ok": False, "problems": "report missing"}
    s4c = (rep["4c-a"], rep["4c-fr"])
    res["s4c"] = s4c_judge.judge(*s4c) if all(s4c) else {"ok": False, "problems": "report missing"}
    res["green"] = (
        all(r["ok"] and r["gl_software"] for r in res["runs"].values())
        and all(v["ok"] for v in res["normalized"].values())
        and all(res[k]["ok"] for k in ("s3a", "s3b", "s3c", "s3d_fr", "s3d_install", "s4a", "s4b", "s4c"))
    )
    out.write_text(json.dumps(res, indent=2, ensure_ascii=False))
    for k, v in res["runs"].items():
        print(f"run {k}: present={v['present']} ok={v['ok']} gl_software={v['gl_software']}")
    for k, v in res["normalized"].items():
        print(f"normalized {k}: ok={v['ok']} differences={v.get('differences')}")
    print(f"s3b: ok={res['s3b']['ok']} r2_io_pages={len(res['s3b'].get('reservation_r2_io_pages', []))}")
    for k in ("s3a", "s3c", "s3d_fr", "s3d_install", "s4a", "s4b"):
        print(f"{k}: ok={res[k]['ok']} problems={res[k].get('problems')}")
    s4c_problems = {run: {k: v for k, v in res["s4c"].get(run, {}).items() if v} for run in ("addon", "fr")}
    print(f"s4c: ok={res['s4c']['ok']} problems={res['s4c'].get('problems', s4c_problems)}")
    print(f"GREEN={res['green']}")
    return 0 if res["green"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
