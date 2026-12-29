# Notes for further development: Geländeformer

Local web app (Flask) that turns real terrain into molds and laser files. Windows .exe in Releases (v2.2.0 at the time of writing).

## Layout

| File | Content |
|---|---|
| `app/server.py` | web server, jobs, `/api/defaults` |
| `app/common.py` | outlines, `Terrain` grid (mm, row 0 = north), fillet and mesh helpers |
| `app/candle.py` | candle holder, automatic lift, plaster saver insert and holder. Wax candle: `generate_wax`, the catch ring is `_groove`, `_level_foot` removes the surrounding terrain first |
| `app/icetray.py` | ice cube tray and chocolate mold, sliding lid |
| `app/contours.py` | contour lines SVG |
| `app/static/app.js` | UI. `F` holds all fields, `STD` the few shown outside the Expert section |
| `app/lang/en.json` | German source text to English. German strings are the keys |

A new parameter needs: the `DEFAULTS` of its module, a field in `F`, entries in `en.json`, and text in the README.

## Test, build, release

1. `pip install -r requirements.txt`
2. Self-checks: run `python candle.py` and `python icetray.py` inside `app/`. They need elevation data (internet or `cache/`).
3. UI: `NO_BROWSER=1 PORT=8765 python app/server.py`
4. Build: `build_exe.bat` (needs `.venv`). With `--specpath` outside the repo, give absolute paths for `--add-data`, `--paths` and the script.
5. Release: tag `vX.Y.Z` with `Gelaendeformer.exe` as asset. Publishing the release starts `.github/workflows/macos.yml`, which builds, tests and attaches the two macOS zip files.

## Android

`python android/build.py arm64 x86_64` builds the APK: a WebView shell (`android/Main.java`) starts the unchanged server in a proot Linux system on the phone. `android/build.py` and `Main.java` are identical in the Enclosure Generator repository, so change both. The signing key is outside the repository in `Documents/Apps/Schluessel/App-Schluessel`; updates need it. Candle holder needs up to 2.7 GB of memory. Tested on the x86_64 emulator only.

The target is Android 16 (API 36). proot works there because it runs from the native library folder. `python android/build.py arm64 aab` also builds the bundle for Google Play. Raise `version` and `versionCode` in `android/app.json` for each release. Store texts and pictures are in `docs/play/`, the privacy policy is `docs/privacy.md`. Update it when the app asks a new service.

## Pitfalls that already caused bugs

- Copernicus tiles leave a thin strip of missing pixels at the seams (1° lines, for example 8°E at the Eiger). `dem._close_seams` interpolates it. Filling it from Terrain Tiles leaves a trench of tens of metres.

- The cast is turned over about x inside the mold, so its outline is mirrored in y. The outer wall must use `cs.mirror((0, 1))`.
- `Terrain.edge_dist` is signed (negative outside). The drafted walls reach beyond the outline, and the rim fillet needs this.
- The cast solid starts at z = -1 to open the mold. Cut at z = 0 before you measure volume.
- `blend` must stay above 0.

## Open

- Silicone mold (default `body` 'silikon', `_silicone` in `candle.py`): master with flange plus cup, silicone between them, `sil` 6 mm for shell, rim and ribs. Not printed or cast yet. Open: air in the candle pegs, leaks at the flange shelf, how well the silicone shell stands on its ribs. The TPU molds were hard to demold.
- Hollow mold (`_hollow` in `candle.py`, default `body` 'cross' with `shell` 3 mm ('full' = solid block), at least that thick everywhere): not printed yet. A cross of two ribs stands it up. The open underside needs tree supports under the flanks and the rim. Check that TPU holds without sagging.
- Wax candle: not printed, cast or burned yet. Open: how well steep and flat mountains burn, and how long TPU takes warm wax.
- Not yet printed or cast: plaster saver with holder, sliding lid, repaired molds with an odd number of corners.
- The candle pad height comes from the pad area, not its rim. Steep slopes can still show a step.
- The plaster saver keeps only the largest piece of the insert and saves little on small holders.
- MakerWorld pages are not linked in the README yet.
- The repository name is `gelandeformer`, the program is `Gelaendeformer`.

## Rules for this repository

- It is public (MIT). Publish only under the name Hokahn. Before every push, check files, images and built programs for real names, e-mail addresses and local user paths. Remove image metadata.
- Commit as `Hokahn <101795462+Hokahn@users.noreply.github.com>`.
- README text is plain English: short sentences, active voice, no dashes or semicolons.
- The owner writes in German (Swiss spelling) and likes to see a sketch or picture before a larger change.
