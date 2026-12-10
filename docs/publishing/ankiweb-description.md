<!--
Paste everything below the "--- paste below ---" line into the AnkiWeb Description field. The field takes Markdown
and basic HTML (per third-party tools: check the preview).
The images are raw GitHub URLs. They only resolve once the repository is public and this file is on main.
If AnkiWeb does not render images, delete the "Screenshots" block: the link to the README shows them.
--- paste below ---
-->
**Anki TiPunchLabs UI** gives Anki Desktop a modern look and a light dashboard. It is a reskin built only on
Anki's hooks: card templates are not edited, and nothing is written to your collection.

![Deck screen](https://raw.githubusercontent.com/TiPunchLabs/anki-tipunchlabs-ui/main/docs/images/deck-screen-light.png)

### What it changes

- **Theme**: new colours, fonts and spacing on the toolbar, deck overview and bottom bars, in light and dark mode.
- **Deck screen dashboard**:
  - today's due, new, learning and studied cards;
  - a 7-day activity and retention strip, and an estimated session time;
  - the mature share per deck and a 12-month heatmap.

  Every figure is Anki's own, computed read-only in the background.
- **Review screen**:
  - a cleaner answer bar that keeps Anki's intervals and shortcuts;
  - the current deck and remaining counts, and session progress;
  - a star to mark the note (runs Anki's own Mark Note);
  - a shortcuts help window (press `?`).
- **Optional** (off by default): tag chips while reviewing, and monospace blocks for `<pre>`/`<code>` in your
  cards.

### Screenshots

![Review, dark](https://raw.githubusercontent.com/TiPunchLabs/anki-tipunchlabs-ui/main/docs/images/reviewer-dark.png)

More screenshots (light and dark) are in the [README](https://github.com/TiPunchLabs/anki-tipunchlabs-ui#screenshots).

### Compatibility

- Anki **26.09 and later**, tested on 26.09.5.
- On untested newer versions, only the theme stays on.
- If Anki's experimental Svelte reviewer is on, the review screen stays native.

### Turning things off

Open Tools > Add-ons > Anki TiPunchLabs UI > Config.

- `features.theme`, `features.deck_screen` and `features.reviewer` each switch a whole area back to native.
- Every smaller extra has its own switch.
- Disabling the add-on restores Anki completely.

### Known conflicts

- **Modern Stats Dashboard**: our deck screen steps back automatically.
- **Review Heatmap**: our heatmap steps back.

### Languages

The interface is in English and French, following Anki's language.

### Support, source and licence

- Bug reports and questions: [GitHub issues](https://github.com/TiPunchLabs/anki-tipunchlabs-ui/issues). Please
  include your Anki version and the add-on version (Tools > "Anki TiPunchLabs UI: about").
- Source code: https://github.com/TiPunchLabs/anki-tipunchlabs-ui
- Licence: AGPL-3.0-or-later. Bundled fonts (Space Grotesk, JetBrains Mono) are under the SIL Open Font
  License 1.1.
