# DiaDoris 0.2

[English](README_EN.md)

Fotos und Videoclips auf der Zeitachse mit Titeln und Ton zu einer Schau zusammenstellen.

## Voraussetzungen und Start

Das vollständige Paket in einen beschreibbaren Ordner entpacken. Unter Windows `DiaDoris.exe` starten.

## Erste Schritte

FFmpeg und die Windows-Blu-ray-Werkzeuge sind enthalten. Das Programm arbeitet
lokal und lädt beim Start keine Komponenten nach.

`examples/Example.dido` enthält ein bearbeitbares Beispiel mit selbst erzeugten
Stereo-Testgrafiken und einem leisen Testton. Eigene Dateien kommen zunächst in
Spur 1. Normale Bilder beginnen als 2D; eindeutige `_sbs`-/`-lr`-/`-rl`-Namen sowie
JPS/PNS als Full-SBS. Ohne eindeutiges Kürzel gilt bei JPS/PNS wie in TransCora
rechts zuerst. Die etablierten TransCora-Kürzel für Full-/Half-SBS/OU werden
ebenfalls erkannt. **Quelllayout** und **L/R tauschen** in den Eigenschaften prüfen.

Die Hauptspur bestimmt die Schaudauer. Übergänge zwischen Fotos liegen mittig
auf dem rechnerischen Bildwechsel: 3 × 8 Sekunden bleiben insgesamt 24 Sekunden.
Titel und die beiden Audiospuren besitzen feste Ankerbilder, Startversätze und
eigene Blenden. Am Schauende werden weiterlaufende Elemente begrenzt.

Videoclips auf Spur 1 erhalten einen Ausschnitt, unveränderte Geschwindigkeit
und einstellbaren Originalton. An Videogrenzen wird in dieser Testversion direkt
geschnitten; Video-/Tonblenden können innerhalb des Ausschnitts liegen. Es gibt
keine künstliche Zeit- oder Dateigrößenbegrenzung. Eingabe: gewöhnliche SDR-Videos
in 2D oder SBS/OU. HDR-Umwandlung und MVC/MV-HEVC-Videoimport sind noch nicht enthalten.

## Bedienung

### Gestaltung und Ausgabe

- Titel aus Text und Grafiken mit Position, Größe und stereoskopischer Tiefe.
  Hintergrund: transparent, einfarbig, zwölf Farbverläufe oder eigenes Bild.
- Safe Area, Raster mit 3/4/6/9/12 Unterteilungen, Mausausrichtung und pixelgenaue
  Tastaturbewegung. F1 erklärt die Befehle im jeweiligen Bereich.
- Lautstärke je Audioclip in dB. Gewählte Kommentare auf Audio 2 können Audio 1
  absenken. Die Pegelanzeige zeigt Sample-Spitzen von -60 bis 0 dBFS; ein Klick
  löscht gespeicherte Spitzen und Übersteuerungsmarkierungen.
- Exportvorgaben für Full-/Half-SBS/OU, Anaglyphen und Windows-Blu-ray-3D.
  Videobitrate in Mbit/s. Standard: Full-SBS mit 1920 × 1080 je Halbbild, MP4/H.264
  mit 20 Mbit/s und AAC-LC, Stereo, 48 kHz, 320 kbit/s.
- Die 17 Anaglyphenverfahren und die Blu-ray-ISO-/M2TS-Strecke stammen aus
  TransCora. CIELAB gehört nicht zur Videoausgabe.
- `.dido` speichert Verweise auf Originale. Die ZIP-Sicherung nimmt benötigte
  Medien mit; identische Dateien werden zusammengefasst, Namenskollisionen
  verhindert. Die normalen Projektverweise bleiben erhalten.

Die Vorschau verwendet eine reduzierte Auflösung. Der Export verwendet die
Originalressourcen und dasselbe Ablaufmodell. Blu-ray benötigt vorübergehend
eine verlustfrei komprimierte Zwischenfassung. Für die Tonvorschau entstehen
temporäre unkomprimierte Audiodateien.

### Grenzen der ersten Testversion

Praktische Prüfungen mit eigenen Projekten und Veranstaltungsplayern sind nötig.
Zoom bleibt ausgeschaltet und ist nicht implementiert. Schriften müssen auf dem
jeweiligen Rechner installiert sein; optionale Schriftensicherung folgt später.
Die Layouterkennung bleibt bewusst zurückhaltend. Eine Bildratenänderung lässt
ganze Stereobildpaare aus oder wiederholt sie, ohne Bewegungsinterpolation.
Eine Echtzeitgarantie für die Vorschau gibt es noch nicht.

## Eingabe und Ausgabe

Bei Full-SBS-Fotos mit ungerader Breite entfällt nur die mittlere Pixelspalte. Beide Halbbilder bleiben gleich breit, die Außenkanten bleiben erhalten.

Das Projektformat ist `.dido`. Beim Videoexport Quelllayout, Zielformat und Ton gemeinsam prüfen.

## Einstellungen und Datenablage

Die persönlichen Einstellungen stehen in `settings.json`. Die Wiederherstellung verwendet `recovery.dido`. Eine Schau als eigene `.dido`-Projektdatei speichern und die verwendeten Medien aufbewahren. Vor einem Wechsel vom bisherigen Benutzerordner `StereoTools/DiaDoris` die Einstellungen sichern.

## Tastenkürzel

Mit Tab und Umschalt+Tab zwischen den Bedienelementen wechseln. Die Leertaste schaltet das fokussierte Kontrollkästchen um. F1 öffnet die Bedienhilfe.

## Fehlerbehebung

Bei fehlender Ausgabe zuerst den Zielpfad und den freien Speicherplatz prüfen.

## Lizenzen und Quellen

Für den eigenen Programmcode und die eigene Dokumentation gilt die [MIT-Lizenz](LICENSE.txt). Für Komponenten und Modelle Dritter gelten deren jeweilige Bedingungen.

Lizenzhinweise im Ordner `licenses/`.

[Projektseite](https://github.com/muelli1975/DiaDoris)
