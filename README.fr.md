# Anki TiPunchLabs UI

[🇬🇧 English](README.md) | 🇫🇷 Français | [🇪🇸 Español](README.es.md)

Un habillage TiPunchLabs et un tableau de bord léger pour Anki Desktop, sous forme de module complémentaire qui
passe uniquement par les hooks d'Anki. Il ne s'agit pas d'un fork d'Anki : aucun modèle de carte n'est modifié, et
rien n'est écrit dans votre collection en dehors des actions d'Anki que vous déclenchez vous-même.

![Écran des paquets, thème clair](docs/images/deck-screen-light.png)

## Captures d'écran

| | Clair | Sombre |
|---|---|---|
| Écran des paquets | ![Écran des paquets, clair](docs/images/deck-screen-light.png) | ![Écran des paquets, sombre](docs/images/deck-screen-dark.png) |
| Aperçu d'un paquet | ![Aperçu, clair](docs/images/overview-light.png) | ![Aperçu, sombre](docs/images/overview-dark.png) |
| Révision (réponse) | ![Révision, clair](docs/images/reviewer-light.png) | ![Révision, sombre](docs/images/reviewer-dark.png) |

Les captures proviennent d'une collection de test synthétique, pas de vraies données de révision.

## Fonctionnalités

- **Thème** : couleurs, polices (Space Grotesk, JetBrains Mono) et espacements TiPunchLabs sur la barre d'outils,
  l'aperçu des paquets et les barres du bas, en mode clair comme en mode sombre.
- **Tableau de bord des paquets** :
  - un en-tête et quatre tuiles « aujourd'hui » (à revoir, nouvelles, en apprentissage, étudiées) ;
  - un bandeau sur 7 jours (réponses par jour, rétention réelle) et une estimation de la durée de séance ;
  - la part de cartes mûres par paquet principal et une carte de chaleur sur 12 mois.

  Tous les chiffres sont ceux d'Anki. Ils sont calculés en lecture seule, en arrière-plan.
- **Écran de révision** :
  - une barre du bas redessinée : les boutons de réponse gardent les intervalles et les raccourcis d'Anki ;
  - le paquet en cours et les compteurs restants dans la barre d'outils, ainsi que la progression de la séance ;
  - une étoile qui indique si la note est marquée (un clic lance l'action « Marquer la note » d'Anki) ;
  - une fenêtre d'aide des raccourcis (`?`).
- **Options supplémentaires** (désactivées par défaut) : les étiquettes de la note sous forme de pastilles, et un
  style de bloc à chasse fixe pour les `<pre>`/`<code>` déjà présents dans vos cartes.
- Interface en anglais et en français, selon la langue d'Anki.

Les modèles et les champs des cartes ne sont jamais modifiés.

## Compatibilité

- Version minimale d'Anki : **26.09** (`min_point_version` 260900 dans `addon/manifest.json`).
- Testé sur Anki **26.09.5** (Linux).
- Le module vérifie lui-même ce que la version d'Anki permet :
  - avant la 26.09, il ne change rien ;
  - de la 26.09 à la 26.11.x, toutes les fonctions sont actives ;
  - au-delà, seul le thème reste actif tant qu'une version plus récente du module n'a pas été testée.
- Une fonction reste aussi désactivée si un hook dont elle a besoin manque.
- Si le nouvel écran de révision expérimental d'Anki (Svelte) est activé, l'écran de révision reste natif.

## Installation

- **Depuis AnkiWeb** (une fois le module publié) : Outils > Modules complémentaires > Obtenir des modules, puis
  collez le code `<ANKIWEB_CODE>`.
- **Depuis un fichier** :
  1. Téléchargez `anki_tipunchlabs_ui-<version>.ankiaddon` dans les
     [versions publiées sur GitHub](https://github.com/TiPunchLabs/anki-tipunchlabs-ui/releases), ou construisez-le
     (voir plus bas).
  2. Ouvrez Outils > Modules complémentaires > Installer depuis un fichier.
  3. Redémarrez Anki.

## Configuration

Ouvrez Outils > Modules complémentaires, sélectionnez Anki TiPunchLabs UI, puis cliquez sur Configuration. Chaque
clé est décrite dans [`addon/config.fr.md`](addon/config.fr.md) (en anglais : [`addon/config.md`](addon/config.md)).
L'écran se rafraîchit à l'enregistrement.

Le menu Outils > « Anki TiPunchLabs UI : à propos » affiche la version du module, celle d'Anki et les fonctions
actives.

## Désactiver une fonction

- Chaque zone a son propre interrupteur dans la configuration : `features.theme`, `features.deck_screen` et
  `features.reviewer`. Passez-en un à `false` et l'écran correspondant redevient natif.
- Les options plus petites ont chacune leur clé `true`/`false` : carte de chaleur, progression, en-tête de révision,
  aide des raccourcis, étoile, étiquettes, blocs de code.
- Pour tout couper, désactivez le module dans Outils > Modules complémentaires, puis redémarrez Anki.

## Conflits connus

- **Modern Stats Dashboard** (AnkiWeb 1063901297) dessine son propre tableau de bord. Notre écran des paquets
  s'efface alors, mais le thème et l'écran de révision restent actifs.
- **Review Heatmap** (AnkiWeb 1771074083) : seule notre carte de chaleur s'efface.
- Un message s'affiche une seule fois quand un conflit est détecté.

## Construire depuis les sources

Prérequis : [uv](https://docs.astral.sh/uv/) et Python 3.13.

```bash
uv sync
uv run python scripts/build_ankiaddon.py          # écrit dist/anki_tipunchlabs_ui-<version>.ankiaddon + .sha256
```

La construction est reproductible. Seuls les fichiers de `addon/` suivis par git au commit donné (`--ref`, `HEAD`
par défaut) sont empaquetés : aucun cache ni fichier local ne peut s'y glisser.

## Tests

```bash
uv sync
PLAYWRIGHT_BROWSERS_PATH=scratch/ms-playwright uv run playwright install chromium   # une seule fois
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

- `tests/` contient des tests unitaires, ainsi que des tests Playwright qui appliquent le CSS du module à des pages
  capturées.
- `harness/` pilote une instance jetable d'Anki sur un affichage Xvfb privé. Il sert aux vérifications visuelles et
  ne fonctionne que sous Linux.

## Contribuer, sécurité

Voir [CONTRIBUTING.md](CONTRIBUTING.md) et [SECURITY.md](SECURITY.md). L'historique des changements se trouve dans
[CHANGELOG.md](CHANGELOG.md).

## Licence

MIT, Copyright (c) 2026 TiPunchLabs (voir [`LICENSE`](LICENSE)).

### Exceptions de licence

- `tests/fixtures/pages/` : pages de test capturées dans Anki. Elles contiennent le CSS et le balisage d'Anki, et
  restent donc sous AGPL-3.0-or-later (Ankitects), comme l'explique
  [`tests/fixtures/pages/NOTICE`](tests/fixtures/pages/NOTICE). Ce sont uniquement des données de test, jamais
  livrées dans le paquet du module.
- `addon/web/fonts/` : Space Grotesk et JetBrains Mono, sous SIL Open Font License 1.1 (les textes de licence sont
  à côté des polices).
