# ShotReader (vormals Screenshot-Vorleser)

Windows-Desktop-Werkzeug für schnelles OCR von Screenshots und sofortiges Vorlesen. Standardstimme ist Klaus (`microsoft/mai-voice-2-flash`, Stimme `de-DE-Klaus:MAI-Voice-2` über OpenRouter); im Stimmen-Dropdown lassen sich wie in readFREE auch die Google-Stimmen **Sadaltager** und **Erinome** wählen.

Entwickelt für Prüfungsvorbereitungen (MeasureUp, Zertifizierungen), um lange Fragen und Erklärungstexte aus Screenshots ohne Lesemüdigkeit anzuhören.

---

## Funktionen

- **Lokales OCR**: Erkennt Text aus Screenshots direkt über die native Windows-10/11-OCR-Engine (`Windows.Media.Ocr.OcrEngine`) in Deutsch (`de-DE`) oder Englisch (`en-US`).
- **Streaming-Vorlesen mit Klaus (< 1,5s Latenz)**:
  - Text wird an natürlichen Satzgrenzen in handliche Stücke zerlegt (`stueckeln_fein`).
  - Der erste Abschnitt ist extra kurz (~120–150 Zeichen), sodass Klaus bereits nach **unter 1,5 Sekunden** mit dem Sprechen beginnt.
  - Folgende Abschnitte werden im Hintergrund weiter generiert und nahtlos an die Wiedergabeliste des Media Players angehängt — ganz ohne Sprechpausen.
- **Tempo-Schieberegler**: 1× bis 3× in 25-%-Schritten, Tonhöhe bleibt gleich. Bis 2× regelt der Windows-Player live. Er gibt über 2× keinen Ton mehr aus (gemessen 09.11.2026). Steht der Regler beim Start von `Klaus vorlesen` über 2×, werden die Audiostücke deshalb zusätzlich mit ffmpeg um 1,5× beschleunigt, und der ganze Bereich bleibt während des Vorlesens regelbar. Wurde bei bis zu 2× gestartet, wirkt ein Wert über 2× erst beim nächsten Start.
- **Bedienelemente**:
  - **Screenshot im Fenster**: Beim Einfügen füllt der Screenshot das Fenster; beim Vorlesen wird darin das gerade gesprochene Wort markiert (Abschnitt [Screenshot im Fenster mit Wortmarkierung](#screenshot-im-fenster-mit-wortmarkierung)).
  - `Einfügen (Strg+V)`: Nimmt das Bild (oder Text) aus der Zwischenablage, führt OCR aus und zeigt den erkannten Text zur Prüfung an.
  - `Vorlesen` (bei Klaus: `Klaus vorlesen`): Startet die Sprachsynthese mit der im Dropdown **Stimme** gewählten Stimme — Abschnitte werden sofort gestreamt.
  - `Text`: Blendet den erkannten, bearbeitbaren Text rechts neben dem Bild ein oder aus (auch per Doppelklick ins Bild). Gesprochen wird, was dort steht.
  - `Pause / Weiter`: Hält die Wiedergabe an oder setzt sie fort.
  - `Stopp`: Bricht Vorlesen und Hintergrundprozess sofort ab.
  - `Automatisch vorlesen`: Überwacht die Zwischenablage über `GetClipboardSequenceNumber` und liest **nur echte Screenshots** (`Win + Shift + S`, Druck-Taste, Snipping Tool): Liegen neben dem Bild auch Text, HTML, Dateien oder ein Programmformat in der Zwischenablage — so kopieren Excel, Word, OneNote, Teams und Browser —, bleibt ShotReader still (`Test-NurBild`). Ebenso bei allem, was typeFREE gerade einfügt (Marke `typeFREE.*`). **Vorgelesen wird nur ein wirklich neuer Bildinhalt:** ShotReader merkt sich die Kennungen der letzten 30 Bilder (vorgelesen oder beim Einschalten schon vorhanden). Kommt eines davon zurück — etwa weil typeFREE nach dem Einfügen den Vorinhalt zurückstellt oder über den Zwischenablage-Verlauf (`Win + V`) —, bleibt er still und unterbricht kein laufendes Vorlesen. Die Kennung zählt nur die Farbwerte, nicht den Alphakanal: dasselbe Bild in einem anderen Zwischenablage-Format gilt als dasselbe. Jede Entscheidung steht ohne Inhalte in `%LOCALAPPDATA%\hermes\werkzeuge\shotreader.log` (Zeit, Entscheidung, Formatnamen, Kennungsanfang; die letzten 1000 Zeilen). Was beim Einschalten der Automatik bereits in der Zwischenablage liegt, gilt als alt.

---

## Stimmen (wie readFREE)

Im Dropdown **Stimme** (oben in der Bedienleiste) stehen drei Stimmen; **Klaus** bleibt Standard.

| Stimme | Modell und Stimme | Weg | Audio |
|---|---|---|---|
| **Klaus** | `microsoft/mai-voice-2-flash`, `de-DE-Klaus:MAI-Voice-2` | OpenRouter → Azure, ZDR ohne Aufbewahrung | MP3 |
| **Sadaltager** | `google/gemini-3.8-flash-lite-tts`, Stimme `Sadaltager` | OpenRouter → Google Vertex | rohes PCM (16 Bit, mono, 24 kHz), als WAV verpackt |
| **Erinome** | wie Sadaltager, Stimme `Erinome` | wie Sadaltager | wie Sadaltager |

- Die Google-Einträge tragen den Zusatz „(Google)“. Sie sind für Kursstoff und Öffentliches gedacht, **nicht für persönliche Texte**: Die Anfrage verlangt `provider: {"zdr": true}`; laut der ZDR-Liste von OpenRouter erfüllt das für dieses Modell nur Google Vertex, dort mit **Safety Retention** — Google darf markierte Anfragen bis zu 90 Tage aufbewahren, ohne damit zu trainieren (Stand 24.11.2026, wie readFREE).
- Alle drei Stimmen nutzen denselben `OPENROUTER_TTS_KEY`. Die Auswahl gilt ab dem nächsten Start von `Vorlesen`; ein laufendes Vorlesen wird nicht umgeschaltet.
- **Kein stiller Rückfall:** Scheitert eine Google-Stimme (HTTP-Fehler, keine Verbindung, leere Antwort), nennt die Statuszeile den Fehler — es wird nicht heimlich mit Klaus weitergesprochen. Wiederholt wird nur bei HTTP 429, 500, 502, 503, 504 und Netzfehlern (nach 2 s und 4 s).
- Der Kommandozeilen-Helfer kennt die Wahl als `--stimme klaus|sadaltager|erinome`; eine unbekannte Stimme bricht mit Meldung ab.

---

## Screenshot im Fenster mit Wortmarkierung

- Beim Einfügen füllt der **Screenshot selbst** das Fenster (eingepasst, seitenverhältnistreu). Der erkannte, editierbare Text ist zuerst ausgeblendet; `Text` zeigt ihn rechts daneben.
- Das Fenster öffnet maximiert auf dem Bildschirm, auf dem die Maus steht, und zieht bei einem neuen Screenshot dorthin um.
- Beim Vorlesen markiert ein gelber Balken **Wort für Wort** die Stelle im Bild, die gerade gesprochen wird. Der Balken wächst im Wort mit.
- So funktioniert es: Windows-OCR liefert zu jedem Wort seinen Rahmen im Bild; der Helfer teilt den Text in Abschnitte und meldet je Abschnitt Anfang und Länge im gesprochenen Text; das Fenster ordnet die Abschnitte den OCR-Wörtern zu und schaltet die Markierung erst um, wenn der Player die zugehörige Audiodatei wirklich spielt. Innerhalb eines Abschnitts wird die Stelle aus dem Wiedergabefortschritt geschätzt (Wortlänge plus Pause nach Satz-/Komma-Zeichen) — Sprechzeiten je Wort liefert die Synthese nicht. Dasselbe Schätzverfahren nutzt readFREE.
- Grenzen der Markierung: Sie ist eine **Schätzung** und kann bei schnellem Tempo ein Wort vor- oder nachlaufen; bei stark umbrechenden oder mehrspaltigen Screenshots kann die Zuordnung einzelne Wörter auslassen, ohne dass das Vorlesen davon betroffen ist. Der Text selbst wird immer vollständig gesprochen.

---

## Starten

### Vom Desktop
Auf dem Desktop liegen die Start-Dateien bereit:
- `ShotReader.lnk` (Desktop-Icon)
- `ShotReader.vbs` (startet lautlos ohne störendes Konsolenfenster)
- `ShotReader.bat`

Sie starten die installierte Kopie `%LOCALAPPDATA%\hermes\werkzeuge\ShotReader.ps1` (mit `shotreader_tts.py` daneben). Dazu gehört das Symbol `shotreader.ico` (neu bauen: `werkzeuge\icon-bauen.ps1`). Nach einer Änderung im Repo alle drei Dateien dorthin kopieren und ShotReader neu starten.

Frühere Fassungen und Starter liegen gesichert in `%LOCALAPPDATA%\hermes\werkzeuge\alt-starter\`.

### Aus der Konsole / PowerShell
```powershell
powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -File .\ShotReader.ps1
```

### Selbsttest ausführen
```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\ShotReader.ps1 -Test
```
Prüft die Tempo-Regeln, die Automatik-Regeln (nur reine Bild-Inhalte, nur neue Bildinhalte, Gedächtnis der letzten 30 Bilder, Kennung ohne Alphakanal), die lokale OCR-Engine und die Sprachsynthese — Exit-Code 0 bei Erfolg.

### Mit sofort aktiver Automatik starten
```powershell
powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -File .\ShotReader.ps1 -AutoStart
```
`-AutoStart` setzt den Haken „Automatisch vorlesen" direkt beim Start (für Prüfläufe).

### Autostart (seit 17.11.2026)

ShotReader startet mit Windows über den Eintrag `shotReader` unter `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` — die installierte Kopie, ohne Konsolenfenster; „Automatisch vorlesen" bleibt aus, bis der Haken gesetzt wird. Aus dem Autostart nehmen: Task-Manager → „Autostart von Apps" → `shotReader` deaktivieren.

## Prüfen

Prüfbefehl (aus diesem Ordner, ohne Netz; nutzt eine Attrappe des Klaus-Clients und prüft auch Syntax und Parameter von `ShotReader.ps1`):

```powershell
py -3.12 -m pytest tests -q
```

In der CI ([`.github/workflows/shotreader.yml`](../../.github/workflows/shotreader.yml), Sammel-Check `ShotReader ok`) läuft die Suite bei jedem relevanten PR und Push auf `main` unter Windows (Python 3.12). Der Selbsttest oben (`-Test`) bleibt der Live-Test für Tempo-Regeln, OCR und Sprache am Arbeitsplatz.

Der Sammelcheck akzeptiert nur eine ausdrückliche Entscheidung für oder gegen den Testlauf. Eine fehlende oder ungültige Entscheidung lässt ihn fehlschlagen. `ShotReader ok` ist noch kein Pflichtcheck für `main`.

## Grenzen (ehrlich)

- Vorlesen braucht den OpenRouter-Zugang der Installation (`tts\openrouter_mai.py`) und den Vorlese-Schlüssel `OPENROUTER_TTS_KEY`.
- Die Google-Stimmen sind erst mit einem unkritischen Satz live zu hören; die PCM-Rate (24 kHz) ist aus readFREE übernommen und dort noch nicht endgültig bestätigt. Klingt eine Google-Stimme zu hoch oder zu tief, ist die Rate die erste Stelle zum Prüfen.
- OCR hängt von den installierten Windows-Sprachpaketen ab (Deutsch/English).
- Geschützte Fenster liefern keinen Screenshot — dann erkennt die Automatik kein Bild.
