# readFREE

Änderungen und belegte Entwicklungsgeschichte stehen im
[Änderungsprotokoll](CHANGELOG.md).

Text in einem Windows-Programm markieren, **AltGr + Ö** drücken (auch Alt + Ö und Alt + Shift + Ö gehen), und Klaus liest ihn vor. Stimme `de-DE-Klaus:MAI-Voice-2`, Modell `microsoft/mai-voice-2-flash` über OpenRouter. Direkt im Stimmen-Dropdown der Bedienleiste sowie im Tray-Menü lassen sich bis zum Neustart auch die Google-Stimmen **Sadaltager** und **Erinome** wählen (siehe [Stimmen](#stimmen)).

## Warum es das Werkzeug gibt

Die Arbeit mit vier oder fünf KI-Chats gleichzeitig ist ein ununterbrochener Strom aus Text: Rückfragen, Pläne, Ausgaben, und alles will gelesen werden. readFREE nimmt den Augen einen Teil davon ab. Markieren, Taste drücken, zuhören: Das ist ein Wechsel auf einen anderen Sinn, damit der visuelle Kanal zwischendurch Pause hat.

Der Name ist das Gegenstück zu [typeFREE](../../02_Softwareentwicklung_IT/typeFREE/): dort sprechen statt tippen, hier hören statt lesen.

## Bedienung

| Aktion | Ergebnis |
|---|---|
| Text markieren, AltGr + Ö | Klaus liest vor, ein kleines Fenster erscheint nahe der Markierung |
| Noch einmal drücken, Markierung gleich, weg oder von readFREE gesetzt | Stopp |
| Andere Markierung, dann drücken | Die neue Markierung ersetzt die laufende Ausgabe |
| Knopf **Pause** / **Weiter** im Fenster | Hält an und setzt fort |
| Knopf **⏭** im Fenster | Springt zum nächsten Absatz (am letzten Absatz passiert nichts) |
| Knopf **⏮** im Fenster | Springt zum Anfang des laufenden Absatzes; innerhalb von 2 s nach einem Sprung oder Absatzbeginn zum vorigen Absatz |
| Fenster mit gedrückter linker Maustaste ziehen | Verschiebt das Fenster; es bleibt bis zum Neustart dort und nimmt nie den Fokus |
| Knopf **Stopp** im Fenster oder Tray-Menü | Stopp, es wird nichts mehr angefordert |
| Stimmen-Dropdown in der Leiste (z. B. **Klaus ▾**) oder Tray-Menü **Stimme** | Klaus, Sadaltager oder Erinome; greift ab dem nächsten noch nicht vorgepufferten Absatz und gilt bis zum Neustart (nimmt keinen Fokus) |

Die kleine Bedienleiste zeigt Wiedergabestatus und Absatznummer. Unterstützt das Originalprogramm eine per Windows-UI-Automation steuerbare Textauswahl, ersetzt readFREE die Vorauswahl beim ersten gesprochenen Wort durch die normale Auswahl des Programms und scrollt zum Startwort (sowie bei Wörtern außerhalb des Sichtbereichs per `ScrollIntoView` automatisch nach). Die Auswahl wandert mit, bleibt beim Pausieren stehen und wird bei Stopp oder Ende aufgehoben, sofern das ursprüngliche Textfeld noch aktiv ist und die Auswahl weiterhin von readFREE stammt. Wechselt der Fokus oder setzt der Nutzer eine andere Auswahl, gibt readFREE die Steuerung für die Sitzung ab.

Kann readFREE den Originaltext nicht markieren (Programm ohne steuerbare Textauswahl, Kopier-Rückfall, anderes Fenster im Vordergrund, neue Auswahl), erscheint der laufende Absatz in der Leiste selbst: Das gesprochene Wort ist gelb markiert und wandert mit, Gesprochenes ist gedimmt, die Stimme liest ohne Unterbrechung weiter. Das Fenster lässt sich auf einen anderen Bildschirm ziehen. Es bleibt bis zum Ende der Sitzung beim Textfeld, auch wenn man ins Quellprogramm zurückkehrt. Die Sprachsynthese liefert keine Wortzeiten. Die Wortposition ist deshalb eine Schätzung aus der Abspielposition und der Länge des aktuellen Audioblocks, gewichtet nach Wortlänge und Satzzeichen.

Ein Absatz ist eine Zeile der Markierung; ein Block reicht nie über eine Absatzgrenze (`stueckeln_absaetze` in `kern.py`). Das Audio der Sitzung bleibt bis zu Stopp oder Ende im Cache, Zurückspringen kostet deshalb nichts neu; Springen nach vorn lässt Übersprungenes ungeholt. Tastenkürzel fürs Springen gibt es bewusst noch nicht.

Der Text wird blockweise gesprochen. Vorab bereinigt `bereinige_vorlesetext` (über `normalisiere` und `stueckeln` in `kern.py`) ANSI-Escape-Sequenzen, weiche Trennstriche (`\u00ad`) sowie Unicode-Steuer- und Formatzeichen (`Cc`/`Cf`), normalisiert geschützte Leerzeichen und Absätze und verhindert so Steuerzeichen-Reste oder falsche Abkürzungserkennungen in der Sprachausgabe. Zusätzlich liefert `schaetze_vorlese_aufwand(...) -> VorleseAufwand` vorab deterministisch Rohzeichen, normalisierte Zeichen, TTS-Zeichen, Blockzahl, die Länge des ersten Blocks sowie bei übergebenem Preis (`preis_pro_1m_zeichen_usd`, ohne festverdrahteten Anbieterpreis) eine Kostenschätzung. Der erste Block hat höchstens 150 Zeichen, damit Klaus schnell anfängt. Außer dem laufenden Block liegen höchstens zwei weitere bereit, ein Stopp spart also den Rest. Eine Längengrenze gibt es nicht.

Einen Rechtsklick „Vorlesen“ für markierten Text gibt es nicht: Windows hat kein programmübergreifendes Menü für Textauswahl, das Menü gehört dem jeweiligen Programm.

## Stimmen

| Stimme | Modell und Weg | Audio |
|---|---|---|
| **Klaus** (Standard) | `microsoft/mai-voice-2-flash`, Stimme `de-DE-Klaus:MAI-Voice-2`, über den Klaus-Client | MP3 |
| **Sadaltager** | `google/gemini-3.8-flash-lite-tts`, Stimme `Sadaltager`, direkt an OpenRouter `/api/v1/audio/speech` | rohes PCM, als WAV verpackt (16 Bit, mono, 24 kHz) |
| **Erinome** | wie Sadaltager, Stimme `Erinome` | wie Sadaltager |

- Die Wahl steht direkt als fokusfreies Dropdown-Menü in der Bedienleiste (z. B. **Klaus ▾**) sowie im Tray-Menü unter **Stimme**; beide Ansichten bleiben synchron. Sie lebt nur im Speicher (`TtsWahl` in `readfree.py`): Nach jedem Start liest wieder Klaus. Wechselt man während einer laufenden Sitzung die Stimme, werden bereits gepufferte Blöcke nicht doppelt erzeugt; die neue Stimme übernimmt nahtlos ab dem nächsten noch nicht vorgepufferten Absatz (ein laufender Absatz bleibt in einer Stimme). Tooltip und Leiste zeigen die aktive Stimme.
- Die Google-Punkte tragen im Menü den Zusatz „(Google, nichts Persönliches)“. Sie sind für Kursstoff und Öffentliches gedacht, nicht für persönliche Texte.
- Alle Stimmen nutzen denselben `OPENROUTER_TTS_KEY`. Die Google-Anfrage verlangt `provider: {"zdr": true}`. Laut der öffentlichen ZDR-Liste von OpenRouter (Abruf 24.11.2026) erfüllt das nur Google Vertex, dort mit „Safety Retention“: Google darf markierte Anfragen bis zu 90 Tage aufbewahren, ohne damit zu trainieren. Google AI Studio steht nicht in der Liste.
- Scheitert die Google-Stimme (HTTP-Fehler, keine Verbindung, leere Antwort), meldet readFREE den Fehler im Fenster. Es gibt **keinen** stillen Rückfall auf Klaus, damit immer klar ist, welcher Weg lief. Bei HTTP 429, 500, 502, 503, 504 und Netzfehlern wird zweimal wiederholt (nach 2 s und 4 s). Fehlermeldungen nennen nur den HTTP-Code, nie Text oder Schlüssel.
- Kosten laut OpenRouter (24.11.2026): 0,50 $ je Million Eingabe-Token, 6 $ je Million Ausgabe-Token.

## Installieren, Autostart, Rückweg

Voraussetzungen: Python 3.12 mit den Paketen aus `requirements.txt`, der Klaus-Client `%LOCALAPPDATA%\hermes\tts\openrouter_mai.py` und `OPENROUTER_TTS_KEY` in dessen `.env`. Der allgemeine Chat-Schlüssel wird bewusst nicht genutzt.

Aus diesem Ordner, kopiert nach `%LOCALAPPDATA%\hermes\werkzeuge\readfree\`, richtet den Autostart ein und startet:

```powershell
powershell -ExecutionPolicy Bypass -File .\installieren.ps1
```

Rückweg: beendet das Programm und entfernt Autostart und Programmordner:

```powershell
powershell -ExecutionPolicy Bypass -File .\installieren.ps1 -Entfernen
```

Der Autostart ist der Eintrag `readFREE` unter `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`. Nur Autostart ausschalten: im Task-Manager unter „Autostart von Apps“. Ganz ohne Autostart installieren: Schalter `-OhneAutostart`.

Eine Installation unter dem früheren Namen „Markierung vorlesen“ (Programmordner, Autostart, Cache) löst das Skript beim Installieren selbst ab.

## Wie die Markierung geholt wird

1. **UI Automation** (Windows-Schnittstelle für Bedienhilfen) liest die Auswahl, ohne die Zwischenablage zu berühren.
2. Liefert das nichts, sendet das Werkzeug einen **Kopierbefehl**: Vorher wird die Zwischenablage in allen Formaten gesichert (Modul `zwischenablage.py` aus typeFREE), danach zurückgeschrieben. Terminals und Editoren mit Terminal (Liste `TERMINAL_KLASSEN`, `TERMINAL_PROZESSE` in `erfassen.py`) bekommen Strg+Einfg statt Strg+C, weil Strg+C dort ein laufendes Programm abbrechen kann.
3. Lässt sich die Zwischenablage nicht vollständig sichern, wird gar nicht kopiert und ein Hinweis gezeigt. Gehört die neue Ablage einem anderen Prozess als dem Vordergrundfenster oder kommt sie nicht zur Ruhe, hat ein anderes Programm kopiert: Dann bleibt dessen Inhalt liegen und wird nicht vorgelesen.

Rest-Risiko: Bei Store-Apps und klassischen Konsolen gehört das Fenster einem Hilfsprozess, und auch Programme ohne bekannten Besitzer lassen sich nicht zuordnen. Dort gilt die Kopie als eigene. Kopiert in den rund 100 Millisekunden danach ein anderes Programm, würde dessen Inhalt zurückgesetzt. Bei Programmen, deren Kopie ein Helferprozess schreibt, bleibt umgekehrt die Kopie liegen und der alte Inhalt kommt nicht zurück. In beiden Fällen versucht das Werkzeug zuerst UI Automation, die Zwischenablage bleibt dann unberührt.

## Datenschutz

- Der markierte Text geht an OpenRouter und Microsoft, und nur nach ausdrücklichem Tastendruck. Bei gewählter Google-Stimme geht er stattdessen an OpenRouter und Google Vertex (Safety Retention, siehe [Stimmen](#stimmen)).
- Passwortfelder werden über UI Automation erkannt und nicht gelesen.
- Logs (`%LOCALAPPDATA%\hermes\cache\readfree\readfree.log`) enthalten nur Längen und Fehlerarten.
- Audiostücke bleiben für sofortiges Zurückspringen bis zum Stopp oder Ende der Sitzung im Cache und werden dann gelöscht, Reste beim nächsten Start.
- Grenze: Im Kopier-Rückfall kann der Text im Win+V-Verlauf landen, weil das Quellprogramm selbst kopiert.

## Bekannte Grenzen

- Alle Kombinationen liegen auf der Taste Ö im deutschen Layout (`VK_OEM_3`, gemessen). Im US-Layout liegen sie auf der Taste links der 1.
- Alt + Shift ist unter Windows auch die Layout-Umschaltung. AltGr + Ö und Alt + Ö sind davon nicht betroffen; ob bei Alt + Shift + Ö das Layout mitspringt, ist nicht am echten Druck getestet.
- Bei Programmen mit Administratorrechten kann Windows den Kopierbefehl blockieren.
- Windows braucht zum Öffnen eines Audiostücks gemessen 0,4 bis 1,5 s. Ein Stopp in genau diesem Moment greift erst danach.
- Solange OrbitDesk das Signal unten noch nicht nutzt, können sich beide Klaus-Ausgaben überlagern.
- Google-Stimmen: Ein echter Aufruf ist noch nicht gemessen. Offen sind zwei Annahmen, nämlich dass OpenRouter `provider.zdr` am Sprach-Endpunkt annimmt und dass das PCM 24 kHz hat. Lehnt OpenRouter ab, zeigt readFREE einen Fehler, Klaus ist davon nicht betroffen. Abgespielt wird die WAV über dasselbe MCI-Gerät (`type mpegvideo`) wie MP3; das ist lokal mit einer stillen 24-kHz-WAV gemessen (Länge, Pause, Weiter, Ende).

## Signal für andere Klaus-Ausgaben

| Name | Art | Bedeutung |
|---|---|---|
| `Local\Klaus.Sprachausgabe` | Mutex | existiert, solange vorgelesen wird |
| `Local\Klaus.Sprachausgabe.Stopp` | Ereignis, automatisch zurückgesetzt | `SetEvent` beendet die Ausgabe von außen |

## Prüfen

Prüfbefehl (ohne Netz, mit Attrappen; führt auch die geschützten Abnahmetests unter `02_Softwareentwicklung_IT/readfree/tests/abnahme/` mit aus):

```powershell
python -m pytest 02_Softwareentwicklung_IT/readfree/tests -q
```

Die GitHub-Actions-CI ([`.github/workflows/readfree.yml`](../../.github/workflows/readfree.yml), Sammel-Check `readFREE ok`) führt die Suite samt Abnahmetests bei jedem relevanten PR und Push auf `main` unter Windows (`Python 3.12`) aus und erzeugt JUnit- und Abdeckungsberichte (`readfree-testberichte`) sowie einen Reste-Wächter.

Selbsttest (Module, UI Automation, Tastenkombination frei):

```powershell
python readfree.py --pruefen
```

Rauchtest mit echten Fenstern, ohne Netz und mit erfundenem Text. Er öffnet kurz ein Testfenster und holt es nach vorn. Die Zwischenablage wird dabei vorübergehend mit Testinhalt belegt und danach wieder hergestellt:

```powershell
python -X utf8 rauchtest_live.py
```

Außerhalb von Windows endet der Rauchtest mit Exit 2 und einer Meldung, statt abzustürzen (Issue #238).

**Handtest Absätze, Markierung, Ziehen:** In einem Windows-Editor mehrere erfundene Absätze markieren und AltGr + Ö drücken. Die Leiste zeigt den Absatzstatus und die vier Knöpfe. In einem unterstützten Textfeld wandert die normale Auswahl von Wort zu Wort. Pause hält die Position an, die Sprungknöpfe wechseln den Absatz, und Stopp hebt die von readFREE gesetzte Auswahl auf. Danach mit einer neuen Auswahl und mit einem Fensterwechsel prüfen, dass der Text mit wandernder Markierung in der Leiste erscheint (auch in der Pause) und sich die Leiste auf den zweiten Bildschirm ziehen lässt. Beim Ziehen der Leiste bleibt der Fokus im Quellprogramm.

**Live-Test von Hand** (echter Tastendruck und echte Stimme lassen sich nicht automatisch prüfen):

1. Im Editor und in Comet Text markieren, AltGr + Ö: Klaus liest, das Fenster steht nahe der Markierung, der Fokus bleibt im Programm.
2. Wer Alt + Shift + Ö nutzt: Anzeige des Tastaturlayouts in der Taskleiste beobachten. Springt es von DEU auf ENG?
3. Noch einmal drücken: Stopp. Andere Stelle markieren und drücken: Ersetzen.
4. Mit Strg+V prüfen, dass die Zwischenablage noch den alten Inhalt hat.
5. Im Tray-Menü **Stimme → Sadaltager** wählen, einen unpersönlichen Satz markieren, AltGr + Ö: Die Stimme klingt nicht verzerrt (24 kHz stimmt), Fenster und Tooltip nennen Sadaltager. Danach Erinome und zurück zu Klaus. Nach einem Neustart steht die Wahl wieder auf Klaus.

## readFREE Mobile (Android)

Unter [`mobile/`](mobile/README.md) liegt die eigenständige Android-App **readFREE Mobile** (`de.sebastian.readfree`, `versionName 0.1.0`) für lokalen PDF-Textimport (Storage Access Framework) und Text-Lesemodus ohne Netzwerkzugriff und ohne Android-Berechtigungen. Cloud-TTS, visuelle PDF-Seitenanzeige und Navigation folgen als eigene Issues.

Die GitHub-Actions-CI ([`.github/workflows/readfree.yml`](../../.github/workflows/readfree.yml)) baut und prüft die Android-App im Job `android_test` (`bash ./gradlew testDebugUnitTest assembleDebug --no-daemon --stacktrace` unter Ubuntu mit Temurin JDK 17) und sichert Testberichte sowie die Debug-APK als Artefakte. Der Sammel-Check `readFREE ok` verlangt beide betroffenen Jobs (`test` und `android_test`).
