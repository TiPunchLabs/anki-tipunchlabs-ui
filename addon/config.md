Anki TiPunchLabs UI. Each feature can be switched off independently; the screen returns to native
after a refresh (the add-on refreshes the main window when this configuration is saved).
Version: Tools > "Anki TiPunchLabs UI: about" shows this add-on's version and the running Anki version.

- `features.theme`: TiPunch tokens, fonts and colours on the toolbar, overview and bottom bars.
- `features.deck_screen`: deck screen dashboard (header, indicator tiles, deck card, study action).
  Steps back automatically while Modern Stats Dashboard is enabled.
- `features.reviewer`: restyled reviewer bottom bar (answer buttons keep native intervals and shortcuts).
- `deck_screen_today_block`: the four indicator tiles (due, new, learning, studied today; native figures).
- `indicator_activity_7d`: answers per day over the last 7 days (today and the six days before).
- `indicator_retention_7d`: true retention over the same 7 days, as Anki's Statistics screen counts it.
- `indicator_session_estimate`: estimated session time = cards due now x recent seconds per card.
- `indicator_mature_per_deck`: share of cards with an interval of 21 days or more, per top-level deck.
- `dashboard_heatmap`: a calendar heatmap of the last 12 months on the deck screen (answers per day, counted
  like the 7-day strip and Anki's Reviews graph). Computed in the background with the indicators. Steps back by
  itself when the Review Heatmap add-on is enabled.
- `review_session_progress`: review screen, toolbar: cards answered since the review screen opened / that plus
  the cards still queued (Anki's own counts), with a thin bar.
- `review_header`: review screen, toolbar: the current card's deck and Anki's new + learning + review counts.
  These two follow Anki's "Show remaining card count" preference.
- `review_shortcuts_help`: review screen: `?` or the Shortcuts button opens a list of Anki's own shortcuts.
- `review_mark_star`: review screen, toolbar: a star showing whether the note is marked; clicking it runs
  Anki's own Mark Note action (same as `*`).
- `review_tag_chips` (off by default): review screen, toolbar: the current note's tags as chips after the deck
  (three at most, then +n; all of them on hover). Read-only; "marked" is left to the star when the star is shown.
  The review extras run only while `features.reviewer` is on; those in the toolbar also need `features.theme`.
- `card_code_blocks` (off by default): card page of the review screen: a monospace block style for `<pre>` and
  `<code>` already in your cards. Only a stylesheet is added; templates and fields are not edited, and any
  pre/code style of the note type wins. Needs `features.reviewer`. Not applied in the card preview or the
  card layout editor.
- `notices_shown`: conflict notices already shown once (kept by the add-on).

The indicators are read-only and computed in the background. Card templates are never edited. The add-on
itself writes nothing to your collection; the star only triggers Anki's own Mark Note action.
