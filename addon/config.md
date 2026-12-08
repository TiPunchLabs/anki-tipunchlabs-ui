Anki Modern UI (POC). Each feature can be switched off independently; the screen returns to native
after a refresh (the add-on refreshes the main window when this configuration is saved).
Version: Tools > "Anki Modern UI: about" shows this add-on's version and the running Anki version.

- `features.theme`: TiPunch tokens, fonts and colours on the toolbar, overview and bottom bars.
- `features.deck_screen`: deck screen dashboard (header, indicator tiles, deck card, study action).
  Steps back automatically while Modern Stats Dashboard is enabled.
- `features.reviewer`: restyled reviewer bottom bar (answer buttons keep native intervals and shortcuts).
- `deck_screen_today_block`: the four indicator tiles (due, new, learning, studied today; native figures).
- `indicator_activity_7d`: answers per day over the last 7 days (today and the six days before).
- `indicator_retention_7d`: true retention over the same 7 days, as Anki's Statistics screen counts it.
- `indicator_session_estimate`: estimated session time = cards due now x recent seconds per card.
- `indicator_mature_per_deck`: share of cards with an interval of 21 days or more, per top-level deck.
- `notices_shown`: conflict notices already shown once (kept by the add-on).

The indicators are read-only and computed in the background. Card templates are never edited and nothing
is written to your collection.
