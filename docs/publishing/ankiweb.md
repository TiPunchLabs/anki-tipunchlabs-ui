# Publishing Anki TiPunchLabs UI on AnkiWeb

English | [Français](ankiweb.fr.md)

This guide walks through publishing the add-on on AnkiWeb's shared add-ons page
(https://ankiweb.net/shared/addons) and releasing updates.

Each fact below is labelled with its source:

- **[docs]**: official Anki documentation.
- **[3rd]**: third-party tools that drive the same form.
- **[confirm]**: could not be read without logging in. Check it on the page itself.

The sources are listed at the end.

## 1. Before the first upload

1. **AnkiWeb account.** Create one at https://ankiweb.net (the same account as Anki sync).
   - New accounts must wait before they can share add-ons. The upload is refused with a "too new for this activity"
     message, and AnkiWeb does not publish how long the wait is **[3rd: Anki forums]**.
   - Create or use the account well before the planned release.
2. **Licence.** AnkiWeb does not ask for a licence in the documented flow.
   - State the licence in the description and link to the repository.
   - The add-on is MIT (`LICENSE`, also shipped in the package as `LICENSE.txt`). The bundled fonts are under SIL
     OFL 1.1, and their licence files ship inside the package.
   - The AGPL test pages in `tests/fixtures/pages/` are not in the package, so the description only needs to say MIT
     plus OFL for the fonts.
3. **Public source (recommended).** If the description links to GitHub, make the repository public first.
   Otherwise the link gives a 404.
4. **Screenshots.** They live in `docs/images/`. Once the repository is public, the description can reference them
   by URL (section 6).

## 2. Build the package

```bash
cd anki-tipunchlabs-ui
git switch main && git pull                      # build from the commit you release
uv run python scripts/build_ankiaddon.py         # -> dist/anki_tipunchlabs_ui-<version>.ankiaddon + .sha256
unzip -l dist/anki_tipunchlabs_ui-*.ankiaddon    # check the contents (section 3)
```

The script packages only the files under `addon/` that git tracks at `--ref` (default `HEAD`).

- Files sit at the root of the zip, with no wrapping folder.
- Members are sorted, with a fixed timestamp and fixed permissions.
- The same commit always gives the same sha256.

Keep the `.sha256` file with the release.

## 3. What the package must and must not contain

| Rule | Source | How the build handles it |
|---|---|---|
| `.ankiaddon` = a zip with a name ending in `.ankiaddon` | [docs] | The script names it `<package>-<human_version>.ankiaddon` |
| `__init__.py` at the root of the zip, no top-level folder (`myaddon/__init__.py` is rejected) | [docs] | Paths are written relative to `addon/` |
| No `__pycache__` folders: "AnkiWeb can not accept zip files that contain `pycache` folders" | [docs] | Only git-tracked files are read, and `__pycache__/` is gitignored |
| No `meta.json` | [docs: Anki writes it on install to hold the user's config and state] | Not tracked, so never packaged |
| `manifest.json` with a non-empty `name` | [docs: if present, Anki uses it instead of the AnkiWeb title] | `addon/manifest.json` |
| `config.json` (defaults) and `config.md` (shown in the Config dialog) | [docs] | Shipped |
| Nothing private: no local paths, profiles, collections, screenshots, tests or harness | project rule | Only `addon/` is packaged |
| User data must not live in the add-on folder: everything except `user_files/` is replaced on upgrade | [docs] | The add-on keeps its settings in `meta.json` (managed by Anki) and stores no files |

Expected contents (version 0.2.0) are listed in the release report: Python modules, `config.*`, `manifest.json`,
`LICENSE.txt`, `web/*.css|js`, and `web/fonts/*.woff2` with the two OFL licence texts.

## 4. manifest.json fields

Current file:

```json
{
  "package": "anki_tipunchlabs_ui",
  "name": "Anki TiPunchLabs UI",
  "min_point_version": 260900,
  "human_version": "0.2.0"
}
```

- `package`: the folder name, used only when the add-on is installed **from a file**.
  - An AnkiWeb install uses the numeric AnkiWeb id as the folder name, for example `addons21/1234567890/` **[docs]**.
  - The add-on finds its own folder through `__name__` and `addonFromModule`, so it works under both names.
- `name`: the name shown in Tools > Add-ons **[docs]**.
- `conflicts` (optional): other packages that conflict with this one. `mod` (optional): when it was updated
  **[docs]**. `homepage` (optional) is supported since Anki 2.1.50 **[docs: changelog]**. Not used today.
- `min_point_version` and `human_version`: read by Anki for compatibility and display. Bump `human_version` for
  every release.

Installing a file and installing from AnkiWeb give two different folder names. Anki treats them as two different
add-ons: a user who switches from one to the other must remove the first one, and their config does not carry over.

## 5. Upload form

On https://ankiweb.net/shared/addons, log in, then click **Upload** **[docs]**. The form fields below are
documented by tools that submit the same form **[3rd]**. Their exact labels are **[confirm]**.

| Field | What to enter | Notes |
|---|---|---|
| Title | `Anki TiPunchLabs UI` | Fewer than 80 characters. Titles must be unique on AnkiWeb ("title must be unique") [3rd] |
| Tags | `theme dashboard reviewer heatmap ui` | Space-separated [3rd] |
| Support page | `https://github.com/TiPunchLabs/anki-tipunchlabs-ui/issues` | Must start with `http` [3rd]. Public repository needed |
| Description | Paste `docs/publishing/ankiweb-description.md` | "Markdown and basic HTML are supported" [3rd]. Keep it under 65,535 bytes: larger is rejected, not truncated [3rd] |
| Supported versions (branches) | `26.09.0` to `26.11.x` | One file per branch. Format `<min>-<max>`, `+` for "and later" [3rd]. Exact widget [confirm] |
| File | `dist/anki_tipunchlabs_ui-<version>.ankiaddon` | |

**Supported versions.** Recommended: one branch from 26.09.0 to the last tested 26.11 release. This matches the
add-on's capability gate, under which only the theme runs after 26.11.x.

- AnkiWeb's maximum version stops users on newer Anki from downloading the add-on, and disables it when they
  update Anki **[docs: 2.1.20 changes]**.
- Raise the maximum version after testing a new Anki release. This only needs a metadata update (section 7).

After the upload:

- AnkiWeb gives the add-on a numeric id, which is also its install code (the URL is
  `https://ankiweb.net/shared/info/<id>`). Put it in the three READMEs in place of `<ANKIWEB_CODE>`.
- No review queue is documented. The add-on appears to be live once accepted [3rd].

## 6. Screenshots and images

- The upload form has no image upload field in the documented flow [3rd].
- To show images, reference them by URL in the description, with Markdown `![alt](https://...)` or HTML
  `<img src="https://...">`. Whether AnkiWeb renders them is **[confirm]**: check the preview after saving.
- Use the raw GitHub URLs of `docs/images/*.png` once the repository is public, for example
  `https://raw.githubusercontent.com/TiPunchLabs/anki-tipunchlabs-ui/main/docs/images/deck-screen-light.png`.
- Keep the images small: the files in `docs/images/` are PNGs of 1280×720 or 1280×800, under 100 KB each.
- Show only synthetic data. Never use screenshots of a real collection or profile.

## 7. Updating a published add-on

1. Bump `human_version` in `addon/manifest.json` and add a `CHANGELOG.md` entry. Merge to `main`.
2. Rebuild (section 2), then check the contents and the sha256.
3. On AnkiWeb, open the add-on from your shared items and upload the new file to the **same add-on id**. A new
   upload with no id creates a different add-on, with a different install code [3rd].
4. Anki checks for add-on updates once a day, and users can also click "Check for Updates" **[docs: 2.1.20
   changes]**.
5. Title, description, tags and branches can be changed without uploading a file [3rd].

> Warning: an upload replaces the file on that id. AnkiWeb does not keep the previous version [3rd]. Keep each
> released `.ankiaddon` and its `.sha256`, for example as GitHub release assets.

## 8. Hiding or deleting

The documentation sources above do not describe hiding (unlisting) or deleting an add-on. Look for these options
on the add-on's edit page in your AnkiWeb account **[confirm]**. Deleting an add-on breaks installs that use its
code.

## 9. Checklist before each release

- [ ] Tests and lint are green on `main` (`uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`).
- [ ] `human_version` is bumped, and `CHANGELOG.md` is updated with the date.
- [ ] Tried in a real Anki 26.09.x, light and dark: deck screen, overview, review, config dialog, about dialog.
- [ ] Built from the merged commit, `unzip -l` checked (no `__pycache__`, no `meta.json`, no wrapping folder),
      sha256 recorded.
- [ ] The description is up to date (version, compatibility, licence), and image URLs resolve.
- [ ] Uploaded to the same AnkiWeb id. Supported versions are correct.
- [ ] Optional: GitHub release with the `.ankiaddon` and its `.sha256`, and a `v<version>` tag.
- [ ] After the first upload: `<ANKIWEB_CODE>` is replaced in README.md, README.fr.md and README.es.md.

## Sources (accessed 2026-12-10)

- Anki docs, Sharing Add-ons: https://docs.ankiweb.net/addons/sharing (zip layout, `__pycache__`, manifest keys,
  Upload button).
- Anki docs, Add-on Folders: https://docs.ankiweb.net/addons/addon-folders (numeric folder name for AnkiWeb
  installs, meta.json, data deleted on upgrade).
- Anki docs, Add-on Config: https://docs.ankiweb.net/addons/addon-config (config.json, config.md, meta.json,
  user_files).
- Anki docs, Hooks and Filters: https://docs.ankiweb.net/addons/hooks-and-filters (`setWebExports`,
  `addonFromModule`).
- Anki 2.1.20 changes (daily update check, max supported version):
  https://docs.ankiweb.net/releases/changes/changes/2.1.20-29. `homepage` key in 2.1.50:
  https://docs.ankiweb.net/releases/changes/changes/2.1.50-59.
- Upload form fields (third party):
  - https://github.com/danny900714/upload-anki-addon (action.yml inputs: title, tags, support-page, branches,
    description);
  - https://pypi.org/project/ankiweb-api/ (1.0.0: description limit, metadata-only updates, unique titles,
    replaced files).
- Account age restriction: https://forums.ankiweb.net/t/anki-add-on-problem-r/68849.
- Not readable without logging in: https://ankiweb.net/shared/addons (the page renders client-side, so a fetch
  returned no text).
