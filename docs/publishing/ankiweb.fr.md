# Publier Anki TiPunchLabs UI sur AnkiWeb

[English](ankiweb.md) | Français

Ce guide explique comment publier le module sur la page des modules partagés d'AnkiWeb
(https://ankiweb.net/shared/addons), puis comment le mettre à jour.

Chaque information indique sa source :

- **[docs]** : documentation officielle d'Anki ;
- **[tiers]** : outils tiers qui remplissent le même formulaire ;
- **[à vérifier]** : non consultable sans connexion, à vérifier sur la page elle-même.

Les sources sont listées en fin de document.

## 1. Avant le premier envoi

1. **Compte AnkiWeb** : créez-le sur https://ankiweb.net (c'est le même compte que pour la synchronisation).
   - Les comptes récents doivent attendre avant de pouvoir partager un module. L'envoi est alors refusé avec le
     message « too new for this activity », et AnkiWeb ne communique pas la durée de ce délai **[tiers : forums
     Anki]**.
   - Créez ou utilisez le compte bien avant la date de publication prévue.
2. **Licence** : le parcours documenté ne demande pas de licence.
   - Indiquez-la dans la description, avec un lien vers le dépôt.
   - Le module est sous licence MIT (`LICENSE`, également livré dans le paquet sous le nom `LICENSE.txt`). Les
     polices incluses sont sous SIL OFL 1.1, et leurs fichiers de licence sont dans le paquet.
   - Les pages de test AGPL de `tests/fixtures/pages/` ne sont pas dans le paquet : la description peut se contenter
     d'indiquer MIT, plus OFL pour les polices.
3. **Code source public** (recommandé) : si la description renvoie vers GitHub, rendez d'abord le dépôt public.
   Sinon, le lien mène à une erreur 404.
4. **Captures d'écran** : elles se trouvent dans `docs/images/`. Une fois le dépôt public, la description peut les
   afficher par URL (section 6).

## 2. Construire le paquet

```bash
cd anki-tipunchlabs-ui
git switch main && git pull                      # construire depuis le commit publié
uv run python scripts/build_ankiaddon.py         # -> dist/anki_tipunchlabs_ui-<version>.ankiaddon + .sha256
unzip -l dist/anki_tipunchlabs_ui-*.ankiaddon    # vérifier le contenu (section 3)
```

Le script n'empaquette que les fichiers de `addon/` suivis par git au commit `--ref` (`HEAD` par défaut) :

- les fichiers sont à la racine du zip, sans dossier englobant ;
- les membres sont triés, avec un horodatage et des permissions fixes ;
- un même commit donne toujours le même sha256.

Conservez le fichier `.sha256` avec la version publiée.

## 3. Ce que le paquet doit contenir, et ce qu'il ne doit pas contenir

| Règle | Source | Ce que fait la construction |
|---|---|---|
| `.ankiaddon` = un zip dont le nom se termine par `.ankiaddon` | [docs] | Le script le nomme `<package>-<human_version>.ankiaddon` |
| `__init__.py` à la racine du zip, sans dossier de premier niveau (`monmodule/__init__.py` est refusé) | [docs] | Chemins relatifs à `addon/` |
| Aucun dossier `__pycache__` : AnkiWeb refuse les zip qui en contiennent | [docs] | Seuls les fichiers suivis par git sont lus, et `__pycache__/` est ignoré |
| Pas de `meta.json` | [docs : Anki le crée à l'installation pour stocker la configuration de l'utilisateur] | Non suivi, donc jamais empaqueté |
| `manifest.json` avec un `name` non vide | [docs : Anki utilise ce nom plutôt que le titre AnkiWeb] | `addon/manifest.json` |
| `config.json` (valeurs par défaut) et `config.md` (affiché dans la fenêtre de configuration) | [docs] | Inclus |
| Rien de privé : ni chemins locaux, ni profils, ni collections, ni captures, ni tests, ni harness | règle du projet | Seul `addon/` est empaqueté |
| Pas de données utilisateur dans le dossier du module : tout sauf `user_files/` est remplacé à la mise à jour | [docs] | Le module garde ses réglages dans `meta.json` (géré par Anki) et ne stocke aucun fichier |

Le contenu attendu de la version 0.2.0 figure dans le rapport de publication : les modules Python, `config.*`,
`manifest.json`, `LICENSE.txt`, `web/*.css|js`, et `web/fonts/*.woff2` avec les deux licences OFL.

## 4. Champs de manifest.json

Fichier actuel :

```json
{
  "package": "anki_tipunchlabs_ui",
  "name": "Anki TiPunchLabs UI",
  "min_point_version": 260900,
  "human_version": "0.2.0"
}
```

- `package` : nom du dossier, utilisé seulement pour une installation **depuis un fichier**.
  - Une installation depuis AnkiWeb utilise l'identifiant numérique AnkiWeb comme nom de dossier, par exemple
    `addons21/1234567890/` **[docs]**.
  - Le module retrouve son propre dossier via `__name__` et `addonFromModule` : il fonctionne dans les deux cas.
- `name` : le nom affiché dans Outils > Modules complémentaires **[docs]**.
- `conflicts` (facultatif) : les paquets en conflit avec celui-ci. `mod` (facultatif) : la date de mise à jour
  **[docs]**. `homepage` (facultatif) est pris en charge depuis Anki 2.1.50 **[docs : notes de version]**. Ces champs
  ne sont pas utilisés pour l'instant.
- `min_point_version` et `human_version` : lus par Anki pour la compatibilité et l'affichage. Augmentez
  `human_version` à chaque version.

Une installation par fichier et une installation depuis AnkiWeb donnent deux dossiers différents. Anki les voit
comme deux modules distincts : un utilisateur qui passe de l'un à l'autre doit supprimer le premier, et sa
configuration ne suit pas.

## 5. Formulaire d'envoi

Sur https://ankiweb.net/shared/addons, connectez-vous, puis cliquez sur **Upload** **[docs]**. Les champs
ci-dessous sont documentés par des outils qui envoient le même formulaire **[tiers]**. Leurs libellés exacts sont
**[à vérifier]**.

| Champ | Valeur | Remarques |
|---|---|---|
| Titre | `Anki TiPunchLabs UI` | Moins de 80 caractères. Les titres doivent être uniques sur AnkiWeb [tiers] |
| Tags | `theme dashboard reviewer heatmap ui` | Séparés par des espaces [tiers] |
| Page d'assistance | `https://github.com/TiPunchLabs/anki-tipunchlabs-ui/issues` | Doit commencer par `http` [tiers]. Nécessite un dépôt public |
| Description | Coller `docs/publishing/ankiweb-description.md` | « Markdown and basic HTML are supported » [tiers]. Moins de 65 535 octets : au-delà, l'envoi est refusé, pas tronqué [tiers] |
| Versions prises en charge (branches) | `26.09.0` à `26.11.x` | Un fichier par branche. Format `<min>-<max>`, `+` pour « et suivantes » [tiers]. Widget exact [à vérifier] |
| Fichier | `dist/anki_tipunchlabs_ui-<version>.ankiaddon` | |

**Versions prises en charge** : nous recommandons une seule branche, de 26.09.0 à la dernière version 26.11 testée.
Elle correspond à la vérification de compatibilité du module, qui ne garde que le thème après la 26.11.x.

- La version maximale déclarée sur AnkiWeb empêche le téléchargement sur une version d'Anki plus récente, et
  désactive le module quand l'utilisateur met Anki à jour **[docs : notes 2.1.20]**.
- Relevez ce maximum après avoir testé une nouvelle version d'Anki. Une mise à jour des métadonnées suffit
  (section 7).

Après l'envoi :

- AnkiWeb attribue au module un identifiant numérique, qui sert aussi de code d'installation (l'URL est
  `https://ankiweb.net/shared/info/<id>`). Reportez-le dans les trois README à la place de `<ANKIWEB_CODE>`.
- Aucune file de validation n'est documentée : le module semble en ligne dès qu'il est accepté [tiers].

## 6. Captures d'écran et images

- Le parcours documenté ne comporte pas de champ pour envoyer des images [tiers].
- Pour en afficher, référencez-les par URL dans la description, en Markdown `![alt](https://...)` ou en HTML
  `<img src="https://...">`. Le rendu par AnkiWeb est **[à vérifier]** : regardez l'aperçu après l'enregistrement.
- Utilisez les URL brutes GitHub des fichiers `docs/images/*.png` une fois le dépôt public, par exemple
  `https://raw.githubusercontent.com/TiPunchLabs/anki-tipunchlabs-ui/main/docs/images/deck-screen-light.png`.
- Gardez des images légères : celles de `docs/images/` sont des PNG en 1280×720 ou 1280×800, de moins de 100 Ko chacun.
- Montrez uniquement des données synthétiques, jamais une capture d'une vraie collection ou d'un vrai profil.

## 7. Mettre à jour un module publié

1. Augmentez `human_version` dans `addon/manifest.json`, ajoutez une entrée dans `CHANGELOG.md`, puis fusionnez sur
   `main`.
2. Reconstruisez le paquet (section 2) et vérifiez son contenu et son sha256.
3. Sur AnkiWeb, ouvrez le module depuis vos éléments partagés et envoyez le nouveau fichier sur le **même
   identifiant**. Un envoi sans identifiant crée un autre module, avec un autre code d'installation [tiers].
4. Anki vérifie les mises à jour des modules une fois par jour, et l'utilisateur peut aussi cliquer sur « Vérifier
   les mises à jour » **[docs : notes 2.1.20]**.
5. Le titre, la description, les tags et les branches peuvent être modifiés sans renvoyer de fichier [tiers].

> Attention : un envoi remplace le fichier associé à l'identifiant, et AnkiWeb ne conserve pas la version
> précédente [tiers]. Gardez chaque `.ankiaddon` publié et son `.sha256`, par exemple en pièces jointes d'une
> version GitHub.

## 8. Masquer ou supprimer

Les sources consultées ne décrivent ni le masquage ni la suppression d'un module. Cherchez ces options sur la page
de modification du module dans votre compte AnkiWeb **[à vérifier]**. Supprimer un module casse les installations
qui utilisent son code.

## 9. Liste de contrôle avant chaque version

- [ ] Tests et lint au vert sur `main` (`uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`).
- [ ] `human_version` augmenté, `CHANGELOG.md` daté.
- [ ] Essai dans un vrai Anki 26.09.x, en clair et en sombre : écran des paquets, aperçu, révision, fenêtres de
      configuration et « à propos ».
- [ ] Paquet construit depuis le commit fusionné, `unzip -l` vérifié (pas de `__pycache__`, pas de `meta.json`, pas
      de dossier englobant), sha256 noté.
- [ ] Description à jour (version, compatibilité, licence), et URL des images valides.
- [ ] Envoi sur le même identifiant AnkiWeb, avec les bonnes versions prises en charge.
- [ ] Facultatif : version GitHub avec le `.ankiaddon` et son `.sha256`, tag `v<version>`.
- [ ] Après le premier envoi : `<ANKIWEB_CODE>` remplacé dans README.md, README.fr.md et README.es.md.

## Sources (consultées le 2026-12-10)

Les mêmes que dans la version anglaise ([ankiweb.md](ankiweb.md#sources-accessed-2026-12-10)) :

- docs.ankiweb.net : Sharing Add-ons, Add-on Folders, Add-on Config, Hooks and Filters, notes de version 2.1.20
  et 2.1.50 ;
- github.com/danny900714/upload-anki-addon et pypi.org/project/ankiweb-api ;
- forums.ankiweb.net, sujet 68849.
