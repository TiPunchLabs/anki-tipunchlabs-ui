"""S3d: the add-on's own strings follow Anki's interface language (French, English fallback)."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import pytest

from addon import dashboard, i18n

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "addon" / "main.py").read_text()


@pytest.mark.parametrize(
    ("code", "lang"), [("fr", "fr"), ("fr_FR", "fr"), ("fr-CA", "fr"), ("en_US", "en"), ("de", "en"), (None, "en")]
)
def test_language_from_anki_locale(code: str | None, lang: str) -> None:
    assert i18n.lang_of(code) == lang


def test_both_tables_have_the_same_keys_and_placeholders() -> None:
    en, fr = i18n.STRINGS["en"], i18n.STRINGS["fr"]
    assert en.keys() == fr.keys()
    for k in en:
        assert set(re.findall(r"{(\w+)}", en[k])) == set(re.findall(r"{(\w+)}", fr[k])), k


def test_french_strings_are_french() -> None:
    assert i18n.t("card_title", "fr") == "Mes paquets" and i18n.t("card_title", "en") == "My decks"
    assert i18n.t("mature", "fr").startswith("Mûres") and i18n.t("to_study", "fr") == "à étudier aujourd'hui"
    assert i18n.t("notice", "fr", names="X") == "Anki TiPunchLabs UI : X est activé."
    assert i18n.t("card_title", "xx") == "My decks"


def test_dashboard_labels_cover_every_own_label() -> None:
    for lang in ("en", "fr"):
        labels = dashboard.Labels(**{k: i18n.t(k, lang) for k in dashboard.OWN_LABELS})
        html = dashboard.stats(dashboard.Figures(1, 2, 3, 4, 60.0, 5, "Python", 9)) + dashboard.caption(labels)
        assert i18n.t("card_title", lang) in html
    fr = dashboard.Labels(**{k: i18n.t(k, "fr") for k in dashboard.OWN_LABELS})
    html = dashboard.stats(dashboard.Figures(1, 2, 3, 4, 60.0, 5, "Python", 9), fr) + dashboard.extras_placeholder(
        list(dashboard.EXTRAS_KEYS), fr
    )
    assert "5 paquets · 6 à étudier aujourd&#x27;hui" in html and "Rétention réelle" in html and "cartes · 1 min" in html


def test_native_labels_stay_native_and_own_labels_come_from_i18n() -> None:
    body = MAIN[MAIN.index("def labels(") : MAIN.index("def _query_extras(")]
    assert "actions_decks" not in body
    for native in (
        "tr.decks_review_header()",
        "tr.actions_new()",
        "tr.decks_learn_header()",
        "tr.statistics_today_title()",
        "tr.decks_study()",
    ):
        assert native in body
    assert "i18n.t(k) for k in dashboard.OWN_LABELS" in body
    own = set(dashboard.OWN_LABELS)
    native_keys = {"due", "new", "learning", "studied", "study"}
    fields = {f.name for f in __import__("dataclasses").fields(dashboard.Labels)} - {"none"}
    assert own | native_keys == fields and not own & native_keys


def test_notices_about_and_menu_are_translated() -> None:
    tree = ast.parse(MAIN)
    strings = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    assert not [s for s in strings if "is enabled" in s or "Active features" in s or s == "Anki TiPunchLabs UI: about"]
    assert 'i18n.t("menu_about")' in MAIN and "set_config_help_action" in MAIN


def test_config_help_exists_in_both_languages_with_the_same_keys() -> None:
    en = (ROOT / "addon" / "config.md").read_text()
    fr = (ROOT / "addon" / "config.fr.md").read_text()
    keys = lambda t: re.findall(r"`([a-z_.0-9]+)`", t)
    assert keys(en) == keys(fr)
    conf = json.loads((ROOT / "addon" / "config.json").read_text())
    documented = {k.removeprefix("features.") for k in keys(en)}
    assert documented == set(conf) - {"features"} | set(conf["features"])
    assert "Outils" in fr and "« Anki TiPunchLabs UI : à propos »" in fr
