Anki TiPunchLabs UI. Chaque fonction se désactive séparément ; l'écran redevient natif dès l'enregistrement
de cette configuration (le module rafraîchit la fenêtre principale).
Version : Outils > « Anki TiPunchLabs UI : à propos » affiche la version du module et celle d'Anki.

- `features.theme` : couleurs, polices et jetons TiPunch sur la barre d'outils, l'aperçu du paquet et les barres du bas.
- `features.deck_screen` : tableau de bord de l'écran des paquets (en-tête, tuiles, carte des paquets, bouton Étudier).
  Se met en retrait tout seul tant que Modern Stats Dashboard est activé.
- `features.reviewer` : barre du bas de l'écran de révision restylée (boutons de réponse avec intervalles et raccourcis natifs).
- `deck_screen_today_block` : les quatre tuiles (à revoir, nouvelles, en apprentissage, étudiées aujourd'hui ; chiffres natifs).
- `indicator_activity_7d` : réponses par jour sur les 7 derniers jours (aujourd'hui et les six jours d'avant).
- `indicator_retention_7d` : rétention réelle sur ces 7 jours, comptée comme dans les statistiques d'Anki.
- `indicator_session_estimate` : durée de séance estimée = cartes dues maintenant × secondes par carte récentes.
- `indicator_mature_per_deck` : part des cartes mûres (intervalle de 21 jours ou plus), par paquet principal.
- `dashboard_heatmap` : une carte de chaleur des 12 derniers mois sur l'écran des paquets (réponses par jour,
  comptées comme la bande des 7 jours et le graphique Révisions d'Anki). Calculée en arrière-plan avec les
  indicateurs. Se met seule en retrait quand le module Review Heatmap est activé.
- `review_session_progress` : écran de révision, barre d'outils : cartes répondues depuis l'ouverture de l'écran de
  révision / ce nombre plus les cartes encore en file (comptes d'Anki), avec une fine barre.
- `review_header` : écran de révision, barre d'outils : le paquet de la carte en cours et les comptes d'Anki
  (nouvelles + en apprentissage + à réviser). Ces deux fonctions suivent la préférence d'Anki
  « Afficher le nombre de cartes restantes ».
- `review_shortcuts_help` : écran de révision : `?` ou le bouton Raccourcis ouvre la liste des raccourcis d'Anki.
- `review_mark_star` : écran de révision, barre d'outils : une étoile indique si la note est marquée ; un clic
  lance l'action native d'Anki « Marquer la note » (comme `*`).
- `review_tag_chips` (désactivé par défaut) : écran de révision, barre d'outils : les étiquettes de la note en
  cours, en pastilles après le paquet (trois au plus, puis +n ; toutes au survol). Lecture seule ; « marked » est
  laissé à l'étoile quand l'étoile est affichée.
  Ces fonctions de révision ne tournent que si `features.reviewer` est actif ; celles de la barre d'outils
  demandent aussi `features.theme`.
- `card_code_blocks` (désactivé par défaut) : page de la carte en révision : un style de bloc à chasse fixe pour
  les `<pre>` et `<code>` déjà présents dans vos cartes. Seule une feuille de style est ajoutée ; les modèles et
  les champs ne sont pas modifiés, et tout style pre/code du type de note l'emporte. Demande
  `features.reviewer`. Non appliqué dans l'aperçu de carte ni dans l'éditeur de modèle.
- `notices_shown` : avertissements de conflit déjà affichés une fois (tenu par le module).

Les indicateurs sont en lecture seule et calculés en arrière-plan. Les modèles de cartes ne sont jamais
modifiés. Le module n'écrit rien lui-même dans votre collection ; l'étoile ne fait que lancer l'action native
d'Anki « Marquer la note ».
