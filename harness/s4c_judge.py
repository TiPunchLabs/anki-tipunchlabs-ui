"""Judge of the S4c live check: opt-in code blocks and tag chips, from the add-on (EN) and French runs.

Usage: uv run python -m harness.s4c_judge <addon s4c-report.json> <fr s4c-report.json> <out.json>
Exit 0 when every problem list is empty.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


def _load_rules() -> Any:
    """addon/review_extras.py on its own (importing the add-on package would try to start it outside Anki)."""
    import importlib.util

    path = Path(__file__).resolve().parents[1] / "addon" / "review_extras.py"
    spec = importlib.util.spec_from_file_location("amu_review_extras", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


rx = _load_rules()

MONO = "AMU JetBrains Mono"
TITLE = {"en": "Note tags: ", "fr": "Étiquettes de la note : "}
THEMES = ("light", "dark")
WIDTHS = (1280, 1920)


def expected_chips(p: dict[str, Any]) -> list[str]:
    """The chips Anki's own tags call for (the add-on's rule, applied to the oracle's tags)."""
    t = rx.tag_chips(p["oracle"]["tags"] or [], star="mark_star" in p["oracle"]["on"])
    return [] if t is None else t["chips"] + ([f"+{t['more']}"] if t["more"] else [])


def styled(card: dict[str, Any]) -> list[str]:
    pre = card.get("pre") or {}
    out = []
    if not card.get("link") or card.get("amuLinks") != ["card_code.css"]:
        out.append(f"code stylesheet missing: {card.get('amuLinks')}")
    if MONO not in pre.get("font", "") or pre.get("align") != "left" or pre.get("borderLeft") != "2px":
        out.append(f"pre not styled: {pre}")
    return out


def native_card(card: dict[str, Any]) -> list[str]:
    out = []
    if card.get("link") or card.get("amuLinks") or card.get("amuNodes"):
        out.append(f"add-on on the card page: {card.get('amuLinks')} nodes={card.get('amuNodes')}")
    if card.get("pre") and MONO in card["pre"].get("font", ""):
        out.append("pre still styled")
    return out


def chips_on(p: dict[str, Any], lang: str) -> list[str]:
    t, out = p["toolbar"], []
    want = expected_chips(p)
    if t["chips"] != want or not want:
        out.append(f"chips {t['chips']} != {want}")
    if not t["visible"] or t["overlap"] or t["overflowX"]:
        out.append(f"chips layout visible={t['visible']} overlap={t['overlap']} overflow={t['overflowX']}")
    if not (t["title"] or "").startswith(TITLE[lang]):
        out.append(f"chips title {t['title']!r}")
    if any(h > 18 for h in t["chipHeights"]):
        out.append(f"chip taller than 18px: {t['chipHeights']}")
    if "drawn" in t and not t["drawn"] and (t["slotWidth"] or 0) >= 64:
        out.append(f"no chip drawn although the slot has {t['slotWidth']}px")
    return out


def deck_kept(on_p: dict[str, Any], off_p: dict[str, Any]) -> list[str]:
    """The chips never truncate the deck name further than it is without them."""
    a, b = on_p["toolbar"], off_p["toolbar"]
    if a.get("deckClipped") and not b.get("deckClipped"):
        return ["the chips truncate the deck name"]
    return []


def chips_off(p: dict[str, Any]) -> list[str]:
    t = p["toolbar"]
    return [f"chips shown: {t['chips']}"] if t["slot"] or t["chips"] else []


def judge_run(rep: dict[str, Any], lang: str, kill: bool) -> dict[str, list[str]]:
    pr = rep.get("probes", {})
    res: dict[str, list[str]] = {"phases": [], "default": [], "on": [], "screens": [], "off_equal": [], "kill": []}
    phases = rep.get("phases", {})
    if len(phases) != rep.get("n_phases") or any(v != "ok" for v in phases.values()) or rep.get("exit_code") != 0:
        res["phases"].append(f"phases={phases} exit={rep.get('exit_code')}")
        return res
    d = pr["default-q"]
    res["default"] += native_card(d["card"]) + chips_off(d)
    if "tag_chips" in d["oracle"]["on"]:
        res["default"].append("tag chips on by default")
    on = pr["on"]
    res["on"] += styled(on["card"]) + chips_on(on, lang)
    if on["card"]["ground"] != pr["before-on"]["card"]["ground"]:
        res["on"].append("card ground changed")
    for theme in THEMES:
        for w in WIDTHS:
            p = pr[f"{theme}-{w}"]
            c = p["card"]
            res["screens"] += [f"{theme}-{w}: {x}" for x in styled(c) + chips_on(p, lang)]
            if c["overflowX"] or not c["preBox"] or c["preBox"][0] < 0 or c["preBox"][1] > c["viewport"][0]:
                res["screens"].append(f"{theme}-{w}: code block outside the card: {c['preBox']} {c['viewport']}")
    for w in WIDTHS:
        on_p, off_p = pr[f"light-{w}"], pr[f"off-{w}"]
        res["off_equal"] += [f"off-{w}: {x}" for x in native_card(off_p["card"]) + chips_off(off_p)]
        a, b = on_p["card"], off_p["card"]
        res["off_equal"] += [f"{w}: {x}" for x in deck_kept(on_p, off_p)]
        if a["qaHtml"] != b["qaHtml"]:
            res["off_equal"].append(f"{w}: card content differs with the code blocks on")
        if (a["ground"], a["canvas"], a["viewport"]) != (b["ground"], b["canvas"], b["viewport"]):
            res["off_equal"].append(f"{w}: ground/variables/viewport differ: {a['viewport']} {b['viewport']}")
        if (on_p["toolbar"]["innerHeight"], on_p["bottom"]["innerHeight"]) != (
            off_p["toolbar"]["innerHeight"],
            off_p["bottom"]["innerHeight"],
        ):
            res["off_equal"].append(f"{w}: bar heights differ with the chips on")
    if kill:
        k = res["kill"]
        kc, kt, kr, ke = (pr[n] for n in ("kill-code", "kill-chips", "kill-reviewer", "kill-defaults-entry"))
        k += [f"kill-code: {x}" for x in native_card(kc["card"]) + chips_on(kc, lang)]
        k += [f"kill-chips: {x}" for x in chips_off(kt)]
        if not kt["card"]["link"]:
            k.append("kill-chips: code stylesheet gone with the chips switch")
        k += [f"kill-reviewer: {x}" for x in native_card(kr["card"]) + chips_off(kr)]
        if kr["oracle"]["on"]:
            k.append(f"kill-reviewer: extras still on {kr['oracle']['on']}")
        k += [f"defaults-entry: {x}" for x in native_card(ke["card"]) + chips_off(ke)]
    return res


def judge(addon: dict[str, Any], fr: dict[str, Any]) -> dict[str, Any]:
    out = {"addon": judge_run(addon, "en", kill=True), "fr": judge_run(fr, "fr", kill=False)}
    out["ok"] = not any(v for r in (out["addon"], out["fr"]) for v in r.values())
    return out


if __name__ == "__main__":
    a, f, dest = (Path(x) for x in sys.argv[1:4])
    res = judge(json.loads(a.read_text()), json.loads(f.read_text()))
    dest.write_text(json.dumps(res, indent=2, ensure_ascii=False))
    print(json.dumps(res, indent=2, ensure_ascii=False))
    sys.exit(0 if res["ok"] else 1)
