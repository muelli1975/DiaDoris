# DiaDoris 0.2 · Entwicklungsstand

[Programmordner, Dokumentation und Prüfablauf](docs/standards/Gestaltungs-und-Bedienstandard_0.17.md#programmordner-und-projektstruktur)

Maßgeblich ist der [gemeinsame Gestaltungs- und Bedienstandard 0.17](docs/standards/Gestaltungs-und-Bedienstandard_0.17.md). Er enthält die Regeln für Ausgabeprofile, Abstände, Bedienhilfen, Vorschau und Fensterstart. Die folgenden Nachweise sind versionsgebunden.

## Geltungsbereich und Nachweise

- [Startgeschwindigkeit und Bedienbarkeit](docs/standards/Gestaltungs-und-Bedienstandard_0.17.md#startgeschwindigkeit-und-bedienbarkeit) gelten für die Paketprüfung. Fassung 0.17 regelt die getrennte [Eingabe und Ausgabe](docs/standards/Gestaltungs-und-Bedienstandard_0.17.md#eingabe-und-ausgabe) und [ExifTool und Bildmetadaten](docs/standards/Gestaltungs-und-Bedienstandard_0.17.md#exiftool-und-bildmetadaten). Fassung 0.16 legt die beiden Varianten für [Status und Fortschritt](docs/standards/Gestaltungs-und-Bedienstandard_0.17.md#status-und-fortschritt) fest. Fassung 0.15 ergänzt die [Rückmeldung direkt am Auslöser](docs/standards/Gestaltungs-und-Bedienstandard_0.17.md#rückmeldung-direkt-am-auslöser). Weiterhin gelten die Regeln für den [sichtbaren Tastaturfokus](docs/standards/Gestaltungs-und-Bedienstandard_0.17.md#sichtbarer-tastaturfokus) und die [Sicherheitsabfrage beim Zurücksetzen](docs/standards/Gestaltungs-und-Bedienstandard_0.17.md#sicherheitsabfrage-beim-zurücksetzen). Der Tk-Baustein 0.15 verwendet die gemeinsame Zeichenroutine für Auswahlzeichen.

- Die [lokale Normfassung 0.17](docs/standards/Gestaltungs-und-Bedienstandard_0.17.md) entspricht dem [festen Stand in StereoFine](https://github.com/muelli1975/StereoFine/blob/b10b129e27bacd354520ff089af300351a285d30/docs/standards/Gestaltungs-und-Bedienstandard_0.17.md). Die Git-Dateikennung lautet `84aef565d4021b87aeab3b402563f0c77a0116e4`. Der Abgleich funktioniert ohne Netzwerk.
- Die Konstante `STANDARD` in [`ui_standard.py`](src/diadoris/ui_standard.py) nennt die Fassung des gemeinsamen Tk-Bausteins. Die Hintergrundgrafik der Schaltflächen misst wie bei RestoRenate 1.8 intern 64 × 64 Pixel. Das Bildelement fordert weiterhin 14 × 14 Pixel Platz an. Der Innenbereich enthält zwölf vollständige Strichfolgen für den Fokusrahmen. Für Kopfzeilen und das Anwendungsfenster ist der jeweilige Aufrufer zuständig.
- Die Windows-Messung 0.5 prüft in der Messfassung zusätzliche interne Zustände. Die reguläre Fassung wird von außen auf Fensterstart, Bedienung und Schließen geprüft. Maßgeblich sind die tatsächlich ausgeführten Fälle mit Archivprüfsumme. Eine bestandene Quellprüfung lässt noch keine Aussage über den Paketstart zu.
- `python tests/test_ui_actions.py` prüft Normkopie, Baustein, Pflichtaktionen und Gegenproben. Bei einer neuen Fassung Referenz, lokale Kopie und Prüfwerte gemeinsam aktualisieren. Vor dem Austausch die unten aufgeführten Besonderheiten am Programm nachprüfen.

## Besonderheiten und Prüffälle

Die untere Aktionszeile bleibt erreichbar. Die lokalen Tasten der Buttons haben Vorrang vor den globalen Kürzeln für Wiedergabe und Eigenschaften. Die vier Spuren und der Titeleditor behalten ihre Aufgaben.

### Maße und Vorrang der Eingaben

Alle folgenden Maße sind Ausgangswerte bei 96 DPI. `src/diadoris/windows_dpi.py` skaliert die Einzelmaße. Die Tabelle summiert die skalierten Spaltenbreiten. So fallen Rundung und Trefferflächen auch bei 125 und 150 Prozent zusammen.

- Die Spalten sind 245, 80, 116, 205, 75, 75, 180, 75, 75, 180, 75, 75 und 125 Pixel breit. Der Kopf benötigt 51 Pixel, die Hauptzeile 78 und die Zusatzzeile 46. Die Vorschaubilder benötigen 96 × 54 Pixel.
- Die Pegelanzeige erhält 90 Pixel Breite. Die tatsächliche Höhe des Bildrechtecks bestimmt die Position der dB-Marken. Beim Größenwechsel die Anzeige zusammen mit der Vorschau prüfen.
- Lokale Tastaturaktionen über `Standard04Keys` haben Vorrang vor den Klassenbindungen und den Kürzeln des Hauptfensters. Eine behandelte Eingabe endet am zuständigen Steuerelement. Der Dialog hat sein eigenes Fenster. Die Eingabetaste bestätigt eine Aktion genau einmal.
- Nur das fokussierte Zahlenfeld verarbeitet das Mausrad als Erhöhen oder Verringern. Sonst scrollt der Formularbereich. `tests/project_controls.py` prüft die vier Spuren an beiden Listenenden, die Grenzwerte und den Titeleditor.

## Zuständigkeiten bei der Bedienung

Die primäre Taste `export_button` ruft `export` auf. Während eines Auftrags erhält `cancel_button` mit `cancel_task` die Abbruchrolle. `ui.action` steuert die Darstellung. Die fachliche Sperre und die Rückkehr nach Erfolg, Abbruch oder Fehler liegen in `diadoris/app.py`. Die Hilfe bleibt erreichbar. Abbrechen in einem Einstellungsdialog beendet nur den Dialog.

Für beide Aktionen Leertaste, Eingabe und Eingabe am Nummernblock prüfen. Die lokale Behandlung muss beim Halten einer Taste genau einmal auslösen. Die eigenen Zeichenflächen für Spuren und Pegelanzeige verwenden die oben aufgeführten Maße.

## Prüfung der Dialoge und Pakete

Beim Wechsel 100 → 125 → 150 → 100 % auf demselben Monitor die normale Fensterposition und Außenmaße vor und nach dem Wechsel vergleichen. Die Prüfung umfasst beide Sprachen. Eine manuelle Größen- oder Positionsänderung hat Vorrang. Beim Wechsel auf einen anderen Monitor darf das Fenster nicht auf den vorherigen zurückspringen. Ein Wechsel der Skalierung auf einem Bildschirm deckt diesen zweiten Fall nicht ab.

Für den Vergleich derselben regulären ZIP auf Windows 2022 und 2025 die Layoutprüfung mit derselben Archivprüfsumme, Artefaktkennung und Messreferenz ausführen. Der Zusatz `[layout-2025]` wählt den Desktop der Messreferenz. Nur bei gleicher Größe der nutzbaren Fensterfläche die Klickpositionen übernehmen. Als Nachweis für eine Menüöffnung zählen ein sichtbares Menüfenster innerhalb der Arbeitsfläche und die Rückkehr zum Editor nach Escape.

Im Bestätigungsdialog liefert der gemeinsame Standard die Kontur vor dem ersten Einblenden. Nur eigenständig gestartete Dialoge ohne diese Steuerung benötigen die lokalen Eingabetasten.

Für den Vergleich der Reaktionszeiten und des Speicherbedarfs unter Windows gilt `[response-test] LAUFNUMMER SHA256`. Die Prüfsumme gehört zur ZIP-Datei der regulären Fassung. Die Prüfung vergleicht die beiden Programme auf demselben Desktop.

Mit `[inventory-test] LAUFNUMMER SHA256` lässt sich der Datei- und Lizenzvergleich für genau dieses Archiv separat wiederholen.

Beim erneuten Öffnen eines Dialogs darf eine weitere Taste den bereits eingerichteten Stil im selben Tk-Thema nicht neu konfigurieren. Die Maße, die Schriften und die sichtbaren Zustände müssen sich mit denen der ersten Taste decken.

## Wartung

Die lokalen Module [ui_standard.py](src/diadoris/ui_standard.py) ermöglichen den Offline-Betrieb. [Die gemeinsamen Tests](tests/test_ui_standard.py) prüfen den festgelegten Quellstand und die Interaktion mit Tk. Für die grafischen Tests wird eine aktive Anzeige benötigt.

Änderungen an den gemeinsamen Regeln zuerst in der zentralen Referenz dokumentieren. Bei einer Übernahme die Module mit dem gemeinsamen Stand vergleichen, Prüfsummen abgleichen und die Bedienung am jeweiligen Programm prüfen.

## Abnahme vor einer Veröffentlichung

Abschnitt 9 der Referenz gilt auch für diese Fassung. Am fertigen Paket den ersten sichtbaren Fensteraufbau und wiederholt geöffnete Dialoge prüfen. Auf Deutsch und Englisch die längste mitgelieferte Auswahl geöffnet und geschlossen messen. Mit Full HD bei 100 %, 125 % und 150 % beginnen. Maus, Tab in beiden Richtungen, Eingabetasten, laufende Aufträge und Abbruch prüfen. Die automatisierten Quelltests decken nur einen Teil dieser Abnahme ab.
