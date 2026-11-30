# Geländeformer – 3D-printable molds from real mountain terrain (candle holders, ice cubes, chocolate, laser contours)

**Real terrain from anywhere on Earth, turned into 3D-printable molds.** Pick a mountain on the map; the app downloads the elevation data (swisstopo 2 m in Switzerland, Copernicus 30 m worldwide) and builds ready-to-print STL files, a preview and a step-by-step PDF guide. English or German, light or dark.

![Ice cube tray with the Matterhorn, Mount Fuji, Mount Everest and Kilimanjaro](docs/ice_tray.jpg)

| | |
|---|---|
| ![Chocolate mold with six famous summits](docs/chocolate.jpg) | ![Concrete candle holder with the Matterhorn](docs/candle_holder.jpg) |
| **Chocolate mold:** hexagon pralines with the Matterhorn, Mount Fuji, Mount Everest, Kilimanjaro, K2 and Denali | **Candle holder:** one-piece concrete mold, the Matterhorn with a tealight beside the summit |
| ![Contour lines of Mount Fuji](docs/contour_lines.jpg) | ![Picking a mountain on the map](docs/app.jpg) |
| **Contour lines:** Mount Fuji as a laser-ready SVG, layers by colour | **The map:** pick any mountain, drag the pink dot to set the scale |

- **Four modes:** concrete candle holder, silicone ice cube tray, silicone chocolate mold, contour lines for the laser
- **Ready to make:** STL files for every printed part, the amount of concrete, silicone or chocolate needed, and a PDF guide from printing to demolding
- **Equal summits:** every cube or praline ends at the same height; flatter mountains get a higher base, too-high terrain keeps its summit and loses its valleys
- **Download:** `Gelaendeformer.exe` under *Releases* (Windows, no installation). Your settings can be saved and loaded again.

### First real cast: Eiger, Mönch and Jungfrau

| | | |
|---|---|---|
| ![The printed TPU mold with the terrain upside down and the tealight post](docs/cast_1_mold.jpg) | ![The mold filled with Raysin 200](docs/cast_2_poured.jpg) | ![The finished candle holder with a burning tealight](docs/cast_3_candle.jpg) |
| The mold, printed in TPU 95A | Filled with Raysin 200 | The finished candle holder |

What was used:

- **Raysin 200** as casting compound
- **Glorex mold release agent** (Formentrennmittel) on the inside of the mold
- **TPU 95A** for the printed mold: it bends, so the cast comes out easily
- A **storm lighter** to quickly burn off the fine TPU strings before casting
- A **massage gun** held against the mold to vibrate the air bubbles out of the fresh casting

## Download and install (Windows)

1. Download **`Gelaendeformer.exe`** from **[Releases](../../releases/latest)** and put it in a folder of its own.
2. Double-click it. If Windows says "Windows protected your PC", click **More info → Run anyway** (the file is not signed).
3. After 10–20 seconds the app opens in your browser. Keep the black window open and close it to quit.
4. Results appear in the folder `ausgabe/` next to the .exe, one subfolder per run, with STL files, preview images, the PDF guide and `einstellungen.json`.

An internet connection is needed for the map and the elevation data. Or run it from source with `Start.bat` (Python 3.10+).

## Frequently asked questions

**Can I make a 3D-printable mold of a real mountain, for example the Matterhorn?**
Yes. Search for the mountain on the map, choose a mode, and the app builds the STL files from real elevation data.

**Which elevation data does it use?**
swisstopo swissALTI3D (2 m) in Switzerland and Copernicus GLO-30 (30 m) worldwide; AWS Terrain Tiles are available as a fast alternative.

**What can I make?**
A one-piece concrete candle holder, a silicone ice cube tray, a silicone chocolate mold, or laser-ready contour lines (SVG for LightBurn).

**Which 3D printer and material do I need?**
Any FDM printer. The molds are printed in TPU 95A (flexible, easy demolding) or PETG for the frame parts, see the cast photos above.

**Is it free? Is it open source?**
Yes, MIT license. It runs on your PC in the browser; only the map and elevation data come from the internet.

**Can I use it in other languages?**
English and German are included. Other languages can be added by copying `app/lang/en.json`.

---

*Ausführliche Beschreibung auf Deutsch:*

Gelände von überall auf der Welt als Giessform, Eiswürfelform, Schokoladenform oder Höhenlinien-SVG.

## Starten

**Am einfachsten (ohne Python):** `Gelaendeformer.exe` unter *Releases* herunterladen, in einen eigenen Ordner legen (z. B. `Dokumente\Gelaendeformer`) und doppelklicken. Der erste Start dauert etwa 10–20 Sekunden, dann öffnet sich die App im Browser. Windows SmartScreen warnt eventuell, weil die Datei nicht signiert ist: „Weitere Informationen“ → „Trotzdem ausführen“.

**Aus dem Quellcode:** Doppelklick auf **Start.bat**. Beim ersten Start wird eine Python-Umgebung eingerichtet (ein paar Minuten, braucht Python 3.10+ von python.org). Danach öffnet sich die App im Browser (http://127.0.0.1:8765). Die .exe selbst bauen: `build_exe.bat`.

In beiden Fällen das schwarze Fenster offen lassen; zum Beenden schliessen. Eine Internetverbindung wird gebraucht (Karte und Höhendaten).

Zu jedem Durchgang gibt es eine PDF-Anleitung (`Anleitung.pdf`) mit Vorschau, Massen, Teileliste, Materialmenge und den Schritten vom Drucken bis zum Entformen. Seite 1 zeigt Bild und Masse, ab Seite 2 folgt die Anleitung.

**Einstellungen wieder laden:** Jeder Durchgang speichert `einstellungen.json` (auch als Download im Ergebnis). Mit „Einstellungen laden …“ links oben holst du Modus, Ausschnitt, alle Werte, Kerzen, Berge bzw. Gipfel genau so zurück.

Alle Ergebnisse landen im Ordner `ausgabe/` neben der .exe bzw. dem Programmordner, je Durchgang ein Unterordner mit Datum und Uhrzeit. Darin liegt auch `einstellungen.json` mit allen verwendeten Werten.

## Höhendaten

| Quelle | Gebiet | Auflösung |
|---|---|---|
| Automatisch | swisstopo in der Schweiz, sonst Copernicus | |
| swisstopo swissALTI3D | Schweiz | 2 m |
| Copernicus GLO-30 | weltweit | 30 m |
| AWS Terrain Tiles | weltweit, schnell | je nach Gebiet 5–30 m |

Heruntergeladene Daten werden in `cache/` gespeichert, der zweite Durchgang im selben Gebiet ist schnell. Fehlen Daten (z. B. ausserhalb der Schweiz bei swisstopo), wird automatisch mit Copernicus ergänzt.
Gipfelnamen kommen von Wikidata, als Ersatz von OpenStreetMap.

## Modi

**Kerzenhalter** – einteilige Form für Beton/Zement, Gelände kopfüber am Formboden. Form (Kreis, N-Eck, Rechteck), Grösse, Massstab, Überhöhung (fix oder automatisch aus der Gesamthöhe), beliebig viele Kerzen frei platzierbar oder automatisch an flache, tiefe Stellen. Alle Kanten (Rand, Lochrand, Lochboden, Ecken) sind gerundet. Ausgabe: `Form.stl`, Vorschau des Giesslings als STL und Bild. Im Ergebnis steht, wie viel Beton bzw. Zement du brauchst (Volumen und Gewicht, auch mit 10 % Reserve).

Bewährt beim ersten Guss (Fotos oben): Form aus **TPU 95A** gedruckt, feine TPU-Fäden vor dem Giessen kurz mit einem **Sturmfeuerzeug** abgeflammt, innen **Glorex Formentrennmittel**, gegossen mit **Raysin 200**, und die Luftblasen mit einem an die Form gehaltenen **Massagegerät** herausvibriert.

**Eiswürfelform** – Silikonform mit frei wählbarem Raster (Spalten × Reihen). Berge mit „+ Berg“ hinzufügen (springt auf den nächsten Gipfel), Massstab pro Berg mit dem rosa Punkt oder als Zahl. Überhöhung automatisch (passend zur Würfelhöhe) oder fix. Alle Gipfel enden auf der gleichen Höhe: Zuerst gilt die Gesamthöhe, dann der Mindest-Sockel, dann die Überhöhung (automatisch zwischen „min.“ und „max.“, oder fix). Bleibt ein flacher Berg darunter, wird sein Sockel hochgezogen. Ist das Gelände für die Höhe zu hoch, werden die tiefsten Teile flach auf den Sockel gelegt, damit der Gipfel markant bleibt. Neben dem Massstab jedes Bergs legst du fest, wie oft er in der Form vorkommt. Ausgabe: Aussenform, PETG-Rahmen und Kern (Deckel) als STL, dazu Silikon-Vorschau und Bild. Im Ergebnis steht, wie viel Silikon du brauchst (Volumen und Gewicht, auch mit 10 % Reserve und je Komponente bei 1:1).

- Ausgerichtet wird mit 4 Metall-Zylinderstiften (Standard 4 × 20 mm, ISO 2338 / ISO 8734): Sie sitzen fest in Sacklöchern der Aussenform und gehen mit etwas Spiel durch Rahmen und Deckel. Die nötige Länge steht in `einstellungen.json`.
- Silikon haftet nicht an PETG. Der Rahmen hält deshalb über viele Löcher, die oben und unten angesenkt sind: Das Silikon fliesst hinein und bildet Nieten mit Köpfen auf beiden Seiten. Die Löcher sitzen über die ganze Fläche im Silikon verteilt, auch rundum am Rand und in den Ecken.
- Der Deckel ist 7 mm dick. Zum Entformen gibt es an jeder Seite zwei Hebelschlitze für einen flachen Schraubenzieher, je einen zwischen Deckel und Rahmen und zwischen Aussenform und Rahmen. Reihum ein wenig hebeln statt an einer Ecke.
- Einstellbar unter „Form-Details“: Silikonrand aussen, Eckenradius der Silikonplatte, Durchmesser der Metallstifte und die Gravur im Rahmen.

**Schokolade** – Silikonform für Pralinen mit kleinen Bergen, ohne Rahmen im Silikon. Mulden rund oder als N-Eck, Raster frei wählbar (Spalten × Reihen). Gedruckt werden nur Aussenform und Kern; Metallstifte, Hebelschlitze, gleiche Gipfelhöhe und Silikonmenge wie bei der Eiswürfelform. Im Ergebnis steht auch, wie viel Schokolade eine Füllung braucht.

**Höhenlinien** – SVG in Millimetern für LightBurn, Layer nach Farbe: Linien schwarz, Hauptlinien blau, Beschriftung magenta, Gipfel rot, Umriss grün. Offen (Linien) oder geschlossen (jede Linie als Kontur mit wählbarer Breite). Abstand in Meter oder Fuss, Hauptlinien, Beschriftung in Meter/Fuss/keine, Gipfel mit oder ohne Höhe, Gipfel in der Tabelle an- und abwählen. Zusätzlich eine 16-bit-Höhenkarte als PNG.

## Sprache und Darstellung

Oben links wählst du die Sprache (Deutsch oder Englisch) und die Darstellung (wie Windows, hell oder dunkel). Beides wird gespeichert. Auch Meldungen, Dateinamen und Vorschaubilder erscheinen in der gewählten Sprache.

**Weitere Sprache hinzufügen:** `app/lang/en.json` kopieren, zum Beispiel als `fr.json`, bei `"_name"` den Namen der Sprache eintragen und rechts alle Texte übersetzen. Links stehen die deutschen Originaltexte, die nicht verändert werden dürfen; Platzhalter wie `{n}` bleiben stehen. Die neue Sprache erscheint danach automatisch in der Auswahl. Bei der .exe legst du die Datei in einen Ordner `lang` neben die .exe.

## Bedienung auf der Karte

- Klick auf die Karte: Mitte setzen (Eiswürfel: aktiven Berg verschieben)
- Rosa Punkt am Rand ziehen: Grösse auf der Karte bzw. Massstab ändern
- Blaue Punkte: Kerzen verschieben
- Suche oben: Ort oder Berg finden
- Ebenen-Knopf oben rechts: OpenTopoMap, OpenStreetMap, swisstopo Karte oder Luftbild

Die Einstellungen werden im Browser gespeichert und beim nächsten Start wiederhergestellt.

## Lizenz und Quellen

Der Programmcode steht unter der [MIT-Lizenz](LICENSE).

Die Daten, die das Programm lädt, gehören den jeweiligen Anbietern. Bitte bei veröffentlichten Ergebnissen angeben:

- Höhendaten Schweiz: © swisstopo (swissALTI3D), [freie Geodaten des Bundes](https://www.swisstopo.admin.ch/de/nutzungsbedingungen-kostenlose-geodaten-und-geodienste)
- Höhendaten weltweit: Copernicus DEM GLO-30, © DLR e.V. 2010–2014 und © Airbus Defence and Space GmbH 2014–2018, bereitgestellt im Rahmen des Copernicus-Programms
- AWS Terrain Tiles: Mapzen / Tilezen und die dort genannten Quellen (SRTM, GMTED, ETOPO1 u. a.)
- Gipfelnamen: [Wikidata](https://www.wikidata.org) (CC0) und © [OpenStreetMap](https://www.openstreetmap.org/copyright)-Mitwirkende (ODbL)
- Hintergrundkarten: © OpenStreetMap-Mitwirkende, © OpenTopoMap (CC-BY-SA), © swisstopo

Verwendete Bibliotheken (alle mit freien Lizenzen): numpy, scipy, rasterio/GDAL, pyproj/PROJ, manifold3d, shapely, matplotlib, Pillow, Flask, requests, Leaflet.

<sub>Keywords: terrain mold, mountain mold, elevation data to STL, DEM to 3D print, topographic ice cube tray, chocolate mold, concrete candle holder, silicone mold, TPU mold, contour lines SVG, LightBurn, swisstopo, Copernicus DEM, Matterhorn, Mount Fuji, Python, Flask.</sub>
