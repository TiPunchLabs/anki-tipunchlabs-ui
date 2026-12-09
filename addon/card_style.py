"""S4c opt-in code blocks: a stylesheet on the card page while `card_code_blocks` is on (default off).

The card page is the only page whose content the user owns, so this is the add-on's only rule inside `#qa`, and
it is opt-in. Nothing else changes: no template or field is edited, no script or element is added to the card,
only one `<link>` in the page head. The link carries an id so a saved config adds or removes it live on the
review screen; the next card page is built with or without it.
"""

from __future__ import annotations

import json
from typing import Any

SWITCH = "card_code_blocks"
CSS = "web/card_code.css"
LINK_ID = "amu-card-code"


def wanted(conf: dict[str, Any]) -> bool:
    """The switch, off unless the user turns it on."""
    return bool(conf.get(SWITCH, False))


def link_html(url: str) -> str:
    """The stylesheet link put in the card page's head."""
    return f'<link rel="stylesheet" id="{LINK_ID}" href="{url}">'


def toggle_js(url: str | None) -> str:
    """JS adding the link (url) or removing it (None) on a card page already shown."""
    lid = json.dumps(LINK_ID)
    return (
        f"(function(u){{var l=document.getElementById({lid});"
        "if(!u){if(l)l.remove();return;}"
        f"if(l)return;l=document.createElement('link');l.rel='stylesheet';l.id={lid};l.href=u;"
        f"document.head.appendChild(l);}})({json.dumps(url)});"
    )
