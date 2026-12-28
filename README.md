# Geländeformer: 3D-printable molds from real mountain terrain

Geländeformer turns real terrain from anywhere on Earth into 3D-printable molds. You pick a mountain on the map. The app downloads the elevation data (swisstopo 2 m in Switzerland, Copernicus 30 m worldwide). Then it builds print-ready STL files, a preview and a step-by-step PDF guide. The interface is in English or German, in light or dark mode.

![Ice cube tray with the Matterhorn, Mount Fuji, Mount Everest and Kilimanjaro](docs/ice_tray.jpg)

| | |
|---|---|
| ![Chocolate mold with six famous summits](docs/chocolate.jpg) | ![Concrete candle holder with the Matterhorn](docs/candle_holder.jpg) |
| Chocolate mold: hexagon pralines with the Matterhorn, Mount Fuji, Mount Everest, Kilimanjaro, K2 and Denali | Candle holder: one-piece concrete mold, the Matterhorn with a tealight beside the summit |
| ![Contour lines of Mount Fuji](docs/contour_lines.jpg) | ![Picking a mountain on the map](docs/app.jpg) |
| Contour lines: Mount Fuji as a laser-ready SVG, layers by colour | The map: pick any mountain and drag the pink dot to set the scale |
| ![Wax candle preview, 3D view](docs/wax_candle.jpg) | ![Wax candle preview, top view with the catch ring](docs/wax_candle_top.jpg) |
| Wax candle: the mountain stands in the middle of a catch ring (computer preview, not cast yet) | Top view: flat rim, round ring for melted wax, wick position in blue |

![Master, cup and silicone mold of a candle holder](docs/silicone_parts.jpg)

The candle holder and the wax candle use a silicone mold by default. You print a master and a cup in PLA or PETG and pour silicone between them. The picture shows the master, the cup cut open and the finished silicone mold. This is a computer render, not a photo.

## What you can make

The app has five modes: a candle holder in concrete, plaster or resin, a wax candle, a silicone ice cube tray, a silicone chocolate mold and contour lines for the laser cutter. For each run you get the STL files of every printed part and the amount of concrete, silicone or chocolate you need. A PDF guide leads you from printing to demolding. You can save your settings and load them again.

Every cube or praline ends at the same height. A flatter mountain gets a higher base. If the terrain is too high, the mold keeps the summit and flattens the valleys.

## Contour lines on a laptop lid

The contour lines of Eiger, Mönch and Jungfrau, engraved on a laptop lid. The peaks carry their names.

| | |
|---|---|
| <img src="docs/laser-engraved-laptop.jpg" width="330" alt="A laptop lid with engraved contour lines and the peak names Eiger, Mönch and Jungfrau"> | <img src="docs/laser-engraved-contours-closeup.jpg" width="440" alt="Close-up of the engraved contour lines with the peaks Eiger, Mönch and Jungfrau"> |

## First real cast: Eiger, Mönch and Jungfrau

This first cast used a printed TPU mold. TPU was hard to demold, so the app now makes a silicone mold by default. The TPU mold is still available as the mold types hollow with cross or full.

| | | |
|---|---|---|
| ![The printed TPU mold with the terrain upside down and the tealight post](docs/cast_1_mold.jpg) | ![The mold filled with Raysin 200](docs/cast_2_poured.jpg) | ![The finished candle holder with a burning tealight](docs/cast_3_candle.jpg) |
| The mold, printed in TPU 95A | Filled with Raysin 200 | The finished candle holder |

Materials and tools of this cast:

- Casting compound: Raysin 200.
- Mold release agent: Glorex Formentrennmittel, on the inside of the mold.
- Mold material: TPU 95A (hard to demold, so the app now defaults to silicone).
- A storm lighter burns off the fine TPU strings before casting.
- A massage gun, held against the mold, vibrates the air bubbles out of the fresh casting.

## Android

![The Android app: the settings and a finished mold](docs/android.jpg)

1. Download the `arm64.apk` file from the [latest release](../../releases/latest) on your phone.
2. Open it and allow the installation.
3. The first start takes a few minutes. The app unpacks a small Linux system.
4. Downloaded files are in the Downloads folder of the phone.

The app runs on the phone itself. It needs no PC. Large molds need much memory. Use a phone with 8 GB or more.

Read the [privacy policy](docs/privacy.md) to see which services the app asks for maps and elevation data.

Build it yourself with `python android/build.py`. You need the Android SDK, a JDK and uv. The APK contains [PRoot](https://github.com/termux/proot) (GPL 2.0), talloc (LGPL 3.0), Python and an Ubuntu base system.

## Download and install (Windows)

1. Download `Gelaendeformer.exe` from the [latest release](../../releases/latest). Put it in its own folder.
2. Double-click it. If Windows says "Windows protected your PC", click More info, then Run anyway. The file is not signed.
3. Wait 10 to 20 seconds. The app opens in your browser. Keep the black window open. Close it to quit.
4. Find the results in the folder `ausgabe/` next to the .exe. Each run has its own subfolder with the STL files, preview images, the PDF guide and `einstellungen.json`.

The app needs an internet connection for the map and the elevation data. To run it from source, double-click `Start.bat` (Python 3.10 or newer).

## Download and install (macOS)

You need macOS 15 (Sequoia) or newer.

1. Download one zip file from the [latest release](../../releases/latest). Take `Gelaendeformer-macOS-arm64.zip` for a Mac with an Apple chip (M1 or newer). Take `Gelaendeformer-macOS-intel.zip` for a Mac with an Intel chip.
2. Unzip it. Put `Gelaendeformer` in its own folder.
3. Double-click it. macOS blocks the first start, because the file is not signed. Open System Settings, then Privacy & Security, and click Open Anyway.
4. The app opens in your browser. Keep the Terminal window open. Close it to quit.
5. Find the results in the folder `ausgabe/` next to the program.

## Frequently asked questions

### Can I make a 3D-printable mold of a real mountain, for example the Matterhorn?

Yes. Search for the mountain on the map, choose a mode, and the app builds the STL files from real elevation data.

### Which elevation data does it use?

It uses swisstopo swissALTI3D (2 m) in Switzerland and Copernicus GLO-30 (30 m) worldwide. AWS Terrain Tiles are a fast alternative.

### What can I make?

You can make a one-piece concrete candle holder, a one-piece mold for a wax candle, a silicone ice cube tray, a silicone chocolate mold or laser-ready contour lines (SVG for LightBurn).

### Which printer and material do I need?

Any FDM printer works. For the candle holder and the wax candle you print the master and the cup in PLA or PETG, and you need two-part silicone. Ice cube tray and chocolate mold use PETG frames. The optional TPU 95A mold of the candle holder was hard to demold. The cast photos above show it.

### Is it free and open source?

Yes, under the MIT license. The app runs on your PC in the browser. Only the map and the elevation data come from the internet.

### Can I add a language?

English and German are included. Copy `app/lang/en.json` to add another language.

## Details

### Start

Easiest way (no Python): download `Gelaendeformer.exe` from Releases, put it in its own folder (for example `Documents\Gelaendeformer`) and double-click it. The first start takes 10 to 20 seconds. Then the app opens in your browser.

From source: double-click `Start.bat`. The first start sets up a Python environment, which takes a few minutes and needs Python 3.10 or newer from python.org. Then the app opens in your browser at http://127.0.0.1:8765. Build the .exe yourself with `build_exe.bat`.

In both cases, keep the black window open and close it to quit. The app needs an internet connection for the map and the elevation data.

Every run has a PDF guide (`Anleitung.pdf`) with a preview, dimensions, a parts list, the amount of material and the steps from printing to demolding. Page 1 shows the picture and the dimensions. The guide starts on page 2.

Load settings again: every run saves `einstellungen.json` (also as a download in the result). Click Load settings at the top left. It restores the mode, the area, all values, the candles, the mountains and the peaks exactly as they were.

All results go to the folder `ausgabe/` next to the .exe or the program folder, one subfolder per run with date and time. The folder also holds `einstellungen.json` with all values used.

### Elevation data

| Source | Area | Resolution |
|---|---|---|
| Automatic | swisstopo in Switzerland, Copernicus elsewhere | |
| swisstopo swissALTI3D | Switzerland | 2 m |
| Copernicus GLO-30 | worldwide | 30 m |
| AWS Terrain Tiles | worldwide, fast | 5 to 30 m, depending on the area |

The app stores downloaded data in `cache/`. The second run in the same area is fast. If data is missing (for example outside Switzerland with swisstopo), the app adds Copernicus data automatically. Peak names come from Wikidata, with OpenStreetMap as a fallback.

### The five modes

Candle holder: a mold for concrete or cement, with the terrain upside down at the bottom of the mold. You set the shape (circle, polygon, rectangle), the size, the scale and the vertical exaggeration (fixed, or automatic from the total height). You can place any number of candles freely, or let the app put them on flat, low spots. All edges (rim, candle hole rim, candle hole floor, corners) are rounded. You set how much concrete stays below each candle hole (default 8 mm). If the terrain is too low for the hole depth, the app raises the whole surface, so no collar forms around the candle. The result shows by how much. The output is `Master.stl` and `Becher.stl` (silicone mold) or `Form.stl` (printed mold) and a preview of the cast as STL and image. The result shows how much concrete or cement you need (volume and weight, also with a 10 % reserve).

Plaster saver (Expert section): the app also builds a rough, low-poly insert, `Insert.stl`, that you print in PETG or PLA and leave inside the cast. It keeps at least 5 mm of plaster (adjustable) to the sides and the terrain, and 10 mm to the candle holes. A removable holder, `Holder.stl`, rests on the mold rim. Its three pins keep the insert 3 mm (adjustable) below the fill level, so plaster covers it. Fill the mold half, dip the insert in on the holder, top up and weigh the holder down, because the insert floats. After setting, pull the holder off and fill the three small holes in the underside.

First cast (photos above) with a TPU mold: print the mold in TPU 95A. A storm lighter burns off the fine TPU strings before casting. Put Glorex mold release agent on the inside. Cast with Raysin 200. A massage gun held against the mold vibrates the air bubbles out.

Wax candle: a mold for a candle in the shape of a mountain. The terrain lies upside down at the bottom of the mold, and the wick runs through a small hole under the summit. The first wick sits in the middle. Drag it under a summit, or add more wicks with + Wick, one for each summit. A rounded ring around the mountain catches melted wax. A checkbox switches the ring off. Then the foot of the mountain is no longer round and follows the valleys. In the Expert section you set the width of the ring (x) and the thickness of the wax under it (y). The base height sets the height of the flat rim and of the foot of the mountain. With the ring on, the app levels the ground around the mountain. It takes the smooth surface of the surrounding terrain away, so the foot is not steep. The shapes keep your exaggeration, but the mountain is lower than the full height from the valley floor. Raise the exaggeration if you want it taller. The result shows how much wax you need and how long the wick must be. A PDF guide leads you from printing to the finished candle. This mode is new and not yet cast in real life.

Silicone mold (candle holder and wax candle, default): you print two parts in PLA or PETG, the master and the cup. The master is the cast itself, with a flat flange on its base. The cup is the negative of the mold. Pour about three quarters of the silicone into the cup. Press the master in. The flange drops into a pocket in the cup rim. This centers the master all around and stops it at the fill level. A tab on the flange and a notch in the pocket stop it from turning. Two holes in the flange let the silicone rise and let the air out. After curing, pull the master off and lift the silicone mold out of the cup. The mold looks like the hollow TPU mold: a shell that follows the terrain, with a low poly outside and a cross of two ribs underneath. Shell, rim and ribs have the same thickness, the silicone wall (6 mm by default). The result shows how much silicone you need. Print both parts with about 10 % infill. Sand the master and seal it, because layer lines show in the silicone. The candle holes become silicone pegs, where an air bubble can stay. Press the master in slowly. This is new and not yet cast in real life.

Hollow mold (candle holder and wax candle): in the mold type you can still choose hollow with cross or full like a solid block. These are printed molds, best in TPU. The hollow mold is a thin shell that follows the terrain. Two crossing ribs underneath stiffen it and let it stand. It stays open between the ribs. The outside is low poly (3 mm by default). Print the mold with tree supports. In the Expert section you set the wall thickness and the low poly size of the outside. TPU molds were hard to demold in the first cast.

Low poly: every 3D mode has a Low poly slider from 0 to 50 mm. 0 keeps the original terrain. A larger value rebuilds the terrain from a coarser grid, so the surface shows flat facets and the files get smaller.

Ice cube tray: a silicone mold with a grid of your choice (columns x rows). Add mountains with + Mountain (it jumps to the next peak). Set the scale of each mountain with the pink dot or as a number. The vertical exaggeration is automatic (it fits the cube height) or fixed. All summits end at the same height. The total height counts first, then the minimum base, then the exaggeration (automatic between min and max, or fixed). If a flat mountain stays below, the app raises its base. If the terrain is too high for the height, the app lays the lowest parts flat on the base, so the summit stays sharp. Next to the scale of each mountain you set how often it appears in the mold. The output is the outer mold, the PETG frame and the core (lid) as STL, with a silicone preview and an image. The result shows how much silicone you need (volume and weight, with a 10 % reserve, and per component for a 1:1 mix).

- Alignment uses 4 metal dowel pins (default 4 x 20 mm, ISO 2338 and ISO 8734). They sit tight in blind holes of the outer mold and pass with some play through the frame and the lid. The needed length is in `einstellungen.json`.
- Silicone doesn't stick to PETG. So the frame holds through many holes with countersinks at the top and bottom. The silicone flows in and forms rivets with heads on both sides. The holes are spread over the whole area in the silicone, also around the edge and in the corners.
- The lid is 7 mm thick. For demolding, each side has two pry slots for a flat screwdriver, one between lid and frame and one between outer mold and frame. Pry a little all around instead of at one corner.
- You can set these under Mold details: the outer silicone rim, the corner radius of the silicone plate, the diameter of the metal pins and the engraving in the frame.
- Optional sliding lid: tick Sliding lid (PETG) under Mold details. The app adds a fourth printed part, `4_Lid_PETG.stl`. The lid slides along the long side over the open ice. Its two rails have lips that hook under the PETG frame, which sticks out 12 mm from the silicone. A closed end wall stops the lid, and a thumb notch at the open end helps you pull it off. All corners and the top edge are rounded. You set the clearance, the plate thickness, the wall thickness, the lip width and the edge rounding. Print the lid upside down in PETG without supports. Fill the cups to about 90 %, because water expands when it freezes. The lid keeps out dust and smells and stops spills, but it doesn't seal.

Chocolate: a silicone mold for pralines with small mountains, without a frame in the silicone. The cavities are round or polygons, and the grid is yours to choose (columns x rows). You print only the outer mold and the core. Metal pins, pry slots, equal summit height and silicone amount work as in the ice cube tray. The result also shows how much chocolate one fill needs.

Contour lines: an SVG in millimetres for LightBurn, with layers by colour. Lines are black, index lines blue, labels magenta, peaks red and the outline green. The lines are open (lines) or closed (each line as a contour with a width you set). You set the interval in metres or feet, the index lines, the labels (metres, feet or none), and peaks with or without height. You select peaks in the table. You also get a 16-bit height map as PNG.

### Language and look

At the top left, you choose the language (German or English) and the look (like Windows, light or dark). The app saves both. Messages, file names and preview images also use the chosen language.

To add a language, copy `app/lang/en.json`, for example as `fr.json`. Enter the name of the language at `"_name"` and translate all texts on the right. The German original texts on the left must stay as they are. Placeholders such as `{n}` stay. The new language then appears in the list. For the .exe, put the file in a folder `lang` next to the .exe.

### Use the map

- Click on the map to set the centre (ice cube tray: moves the active mountain).
- Drag the pink dot at the edge to change the size on the map or the scale.
- Drag the blue dots to move candles.
- Use the search at the top to find a place or a mountain.
- The layer button at the top right switches between OpenTopoMap, OpenStreetMap, swisstopo map or aerial photo.

The panel shows a few standard fields. All other values (edge radius, draft angle, margin around candles, pins, lid and more) are in the Expert section below them.

The app saves the settings in the browser and restores them at the next start.

## License and sources

The program code is under the [MIT License](LICENSE).

The data that the program downloads belongs to the providers. Please credit them when you publish results:

- Elevation data for Switzerland: © swisstopo (swissALTI3D), [open government data](https://www.swisstopo.admin.ch/en/terms-of-use-free-geodata-and-geoservices)
- Elevation data worldwide: Copernicus DEM GLO-30, © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under the Copernicus programme
- AWS Terrain Tiles: Mapzen, Tilezen and the sources named there (SRTM, GMTED, ETOPO1 and others)
- Peak names: [Wikidata](https://www.wikidata.org) (CC0) and © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors (ODbL)
- Background maps: © OpenStreetMap contributors, © OpenTopoMap (CC-BY-SA), © swisstopo

The program uses these libraries (all with free licenses): numpy, scipy, rasterio/GDAL, pyproj/PROJ, manifold3d, shapely, matplotlib, Pillow, Flask, requests and Leaflet.

<sub>Keywords: terrain mold, mountain mold, elevation data to STL, DEM to 3D print, topographic ice cube tray, chocolate mold, concrete candle holder, silicone mold, TPU mold, contour lines SVG, LightBurn, swisstopo, Copernicus DEM, Matterhorn, Mount Fuji, Python, Flask.</sub>
