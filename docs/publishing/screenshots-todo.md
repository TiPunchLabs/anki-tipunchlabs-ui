# Screenshots: what exists and what is optional

The six images in `docs/images/` come from the repository's test harness: a disposable Anki 26.09.5 on a private Xvfb
display, with the synthetic fixture collection (`harness/fixture.py`) and default add-on config. They were not taken
from a real profile or collection. The READMEs and `ankiweb-description.md` reference all six.

| File | Screen | Theme | Size |
|---|---|---|---|
| `deck-screen-light.png`, `deck-screen-dark.png` | Deck screen dashboard (tiles, deck list, 7-day strip) | light / dark | 1280×720 (from 1920×1080) |
| `overview-light.png`, `overview-dark.png` | Deck overview (Python deck) | light / dark | 1280×800 |
| `reviewer-light.png`, `reviewer-dark.png` | Review screen, cloze answer side, toolbar extras, answer bar | light / dark | 1280×800 |

Optional extra shots that the automated run did not capture. They are not referenced anywhere yet, so add the
reference when you take one:

1. `heatmap-dark.png`: deck screen scrolled down to the 12-month heatmap, dark theme, window 1280×800. The heatmap
   must have visible activity (fixture collection or a demo collection, never your own).
2. `code-blocks-light.png`: review screen with `card_code_blocks: true` in the config, on a card containing a
   `<pre><code>` block, light theme, 1280×800.
3. `shortcuts-help.png`: the shortcuts help window opened with `?` on the review screen, any theme.

Rule for every screenshot: synthetic data only. No real deck names, no profile name, no sync or account
information.

How the existing images were produced (reproducible, Linux):

```bash
AMU_EVIDENCE=/tmp/amu-shots uv run python -m harness.matrix pub-light addon light
AMU_EVIDENCE=/tmp/amu-shots uv run python -m harness.matrix pub-dark addon dark
# then crop each 1280 shot to the window (1280x800+0+0); the deck screen uses decks-1920.png resized to 1280x720
```
