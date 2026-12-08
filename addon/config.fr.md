Anki Modern UI. Chaque fonction se désactive séparément ; l'écran redevient natif dès l'enregistrement
de cette configuration (le module rafraîchit la fenêtre principale).
Version : Outils > « Anki Modern UI : à propos » affiche la version du module et celle d'Anki.

- `features.theme` : couleurs, polices et jetons TiPunch sur la barre d'outils, l'aperçu du paquet et les barres du bas.
- `features.deck_screen` : tableau de bord de l'écran des paquets (en-tête, tuiles, carte des paquets, bouton Étudier).
  Se met en retrait tout seul tant que Modern Stats Dashboard est activé.
- `features.reviewer` : barre du bas de l'écran de révision restylée (boutons de réponse avec intervalles et raccourcis natifs).
- `deck_screen_today_block` : les quatre tuiles (à revoir, nouvelles, en apprentissage, étudiées aujourd'hui ; chiffres natifs).
- `indicator_activity_7d` : réponses par jour sur les 7 derniers jours (aujourd'hui et les six jours d'avant).
- `indicator_retention_7d` : rétention réelle sur ces 7 jours, comptée comme dans les statistiques d'Anki.
- `indicator_session_estimate` : durée de séance estimée = cartes dues maintenant × secondes par carte récentes.
- `indicator_mature_per_deck` : part des cartes mûres (intervalle de 21 jours ou plus), par paquet principal.
- `notices_shown` : avertissements de conflit déjà affichés une fois (tenu par le module).

Les indicateurs sont en lecture seule et calculés en arrière-plan. Les modèles de cartes ne sont jamais
modifiés et rien n'est écrit dans votre collection.
