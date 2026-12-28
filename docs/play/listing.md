# Google Play store entry

Files to upload are in this folder. The app bundle is `android/out/Gelaendeformer-<version>-arm64.aab` after `python android/build.py arm64 aab`.

## Texts

**App name** (max. 30): `Geländeformer`

**Short description** (max. 80)

- English: `3D-printable molds from real mountains: candle holders, ice cubes, chocolate.`
- German: `3D-Druck-Formen aus echten Bergen: Kerzenhalter, Eiswürfel, Schokolade.`

**Full description, English**

```
Turn real mountains into 3D-printable molds.

Pick a mountain on the map. The app downloads the elevation data and builds print-ready STL files, a preview and a PDF guide.

• Candle holder in concrete, plaster or resin
• Wax candle
• Silicone ice cube tray
• Silicone chocolate mold
• Contour lines for the laser cutter

The app calculates on your phone. It needs the internet for maps and elevation data. No account, no ads, no tracking.

Large molds need much memory. Use a phone with 8 GB or more. The first start takes a few minutes. You need about 1.5 GB of free space.

Elevation data: swisstopo in Switzerland, Copernicus worldwide.
```

**Full description, German**

```
Mach aus echten Bergen Formen für den 3D-Drucker.

Wähle einen Berg auf der Karte. Die App lädt die Höhendaten und erstellt druckfertige STL-Dateien, eine Vorschau und eine PDF-Anleitung.

• Kerzenhalter aus Beton, Gips oder Harz
• Wachskerze
• Eiswürfelform aus Silikon
• Schokoladenform aus Silikon
• Höhenlinien für den Lasercutter

Die App rechnet auf deinem Handy. Für Karten und Höhendaten braucht sie Internet. Kein Konto, keine Werbung, kein Tracking.

Grosse Formen brauchen viel Speicher. Empfohlen ist ein Handy mit 8 GB oder mehr. Der erste Start dauert einige Minuten. Du brauchst etwa 1.5 GB freien Platz.

Höhendaten: swisstopo in der Schweiz, Copernicus weltweit.
```

## Graphics

| Field | File |
|---|---|
| App icon 512 × 512 | `icon-512.png` |
| Feature graphic 1024 × 500 | `feature-1024x500.png` |
| Phone screenshots | `screenshot-*.png` |

## Settings in the Play Console

- Category: Tools. Free, no ads, no in-app purchases.
- Privacy policy: `https://github.com/Hokahn/gelandeformer/blob/main/docs/privacy.md`
- Website: `https://github.com/Hokahn/gelandeformer`
- Contact email: your developer email (not stored here).
- Target audience: 18 and over is the simplest choice (no rules for children).
- App access: everything works without sign-in.
- Content rating questionnaire: category "Utility", answer no to violence, sex, gambling, user content and location sharing.
- Data safety: the developer collects nothing. The place search text and the chosen map area go to outside services (see the privacy policy). Declare this as "In-app search history", shared, not collected by the developer, needed for app functionality, encrypted in transit. You sign this form, so read it before you send it.
- Signing: in "App signing" choose to use your own key (export with Google's PEPK tool from `Documents/App-Schluessel`) if the Play version and the GitHub APK shall be able to replace each other. Otherwise let Google create the key.

## Before production

A new personal account needs a closed test with 12 testers for 14 days without a break.
