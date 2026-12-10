"""The add-on's own strings in English and French, chosen from Anki's interface language (fallback English).

Native Anki strings are never translated here: main.py takes them from Anki's own `tr`. Terms follow Anki's
French interface (« paquet », « carte », « mûre »). The page title is the add-on's own: Anki's `actions_decks`
reads « Cartes » in French (26.09.5), which would mislabel a list of decks.
"""

from __future__ import annotations

STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "title": "Decks",
        "card_title": "My decks",
        "decks": "decks",
        "to_study": "to study today",
        "cards": "cards",
        "minutes": "min",
        "activity": "Reviews · 7 d",
        "retention": "True retention · 7 d",
        "estimate": "Session ≈ estimate",
        "mature": "Mature · interval ≥ 21 d",
        "heatmap": "Reviews · 12 months",
        "heatmap_summary": "{total} reviews · {active} active days",
        "heatmap_less": "Less",
        "heatmap_more": "More",
        "heatmap_months": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec",
        "menu_about": "Anki TiPunchLabs UI: about",
        "about_anki": "Anki {anki} (tested range 26.09.x: {tested})",
        "about_active": "Active features: {active}",
        "about_conflicts": "Conflicting add-ons enabled: {names}",
        "about_stepped_back": "Stepped back for them: {features}",
        "yes": "yes",
        "no": "no",
        "none": "none",
        "notice": "Anki TiPunchLabs UI: {names} is enabled.",
        "notice_step_back": " The TiPunchLabs UI deck screen steps back; the theme and the reviewer stay on.",
        "notice_step_back_heatmap": " The TiPunchLabs UI heatmap steps back; the rest of the deck screen stays on.",
        "progress_title": "{done} / {total}",
        "progress_detail": "{done} done · {remaining} left in this session",
        "help_button": "Shortcuts",
        "tags_title": "Note tags: {tags}",
        "help_window": "Anki TiPunchLabs UI: shortcuts",
        "help_title": "Shortcuts",
        "help_answer": "Answer",
        "help_card": "Card and note",
        "help_audio": "Audio and pace",
        "help_global": "Screens",
        "help_note": "Anki's own shortcuts, unchanged. Esc closes this window.",
    },
    "fr": {
        "title": "Paquets",
        "card_title": "Mes paquets",
        "decks": "paquets",
        "to_study": "à étudier aujourd'hui",
        "cards": "cartes",
        "minutes": "min",
        "activity": "Révisions · 7 j",
        "retention": "Rétention réelle · 7 j",
        "estimate": "Séance ≈ estimation",
        "mature": "Mûres · intervalle ≥ 21 j",
        "heatmap": "Révisions · 12 mois",
        "heatmap_summary": "{total} révisions · {active} jours actifs",
        "heatmap_less": "Moins",
        "heatmap_more": "Plus",
        "heatmap_months": "janv. févr. mars avr. mai juin juil. août sept. oct. nov. déc.",
        "menu_about": "Anki TiPunchLabs UI : à propos",
        "about_anki": "Anki {anki} (versions testées 26.09.x : {tested})",
        "about_active": "Fonctions actives : {active}",
        "about_conflicts": "Modules en conflit activés : {names}",
        "about_stepped_back": "Mis en retrait pour eux : {features}",
        "yes": "oui",
        "no": "non",
        "none": "aucune",
        "notice": "Anki TiPunchLabs UI : {names} est activé.",
        "notice_step_back": " L'écran des paquets de TiPunchLabs UI se met en retrait ; le thème et l'écran de révision restent actifs.",
        "notice_step_back_heatmap": " La carte de chaleur de TiPunchLabs UI se met en retrait ; le reste de l'écran des paquets reste actif.",
        "progress_title": "{done} / {total}",
        "progress_detail": "{done} faites · {remaining} restantes dans cette séance",
        "help_button": "Raccourcis",
        "tags_title": "Étiquettes de la note : {tags}",
        "help_window": "Anki TiPunchLabs UI : raccourcis",
        "help_title": "Raccourcis",
        "help_answer": "Réponse",
        "help_card": "Carte et note",
        "help_audio": "Audio et rythme",
        "help_global": "Écrans",
        "help_note": "Les raccourcis d'Anki, inchangés. Échap ferme cette fenêtre.",
    },
}


def lang_of(code: str | None) -> str:
    """'fr' for any French locale code (fr, fr_FR, fr-CA…), 'en' otherwise."""
    return "fr" if (code or "").lower().replace("-", "_").split("_")[0] == "fr" else "en"


def current() -> str:
    """Language of the running Anki's interface."""
    try:
        from anki import lang

        return lang_of(lang.current_lang)
    except ImportError:
        return "en"


def t(key: str, lang: str | None = None, **values: object) -> str:
    """One string in `lang` (default: Anki's interface language), formatted with `values`."""
    table = STRINGS.get(lang or current(), STRINGS["en"])
    text = table.get(key, STRINGS["en"][key])
    return text.format(**values) if values else text
