# Änderungsprotokoll — readFREE

Dieses Protokoll dokumentiert die belegte Entwicklung des Windows-Vorlesewerkzeugs
readFREE, damit Nutzer und Entwickler den Stand nachvollziehen können.
Versionsnummern werden erst mit einem künftigen Release vergeben —
vorher trägt dieser Stand die Überschrift „Unveröffentlicht“.

Aufbau nach „Keep a Changelog“. Jeder Punkt endet in Klammern mit seinem Beleg:
der Pull-Request-Nummer oder, wenn keine genannt ist, dem Kurz-SHA; immer mit Datum.

## [Unveröffentlicht]

- Die Originalmarkierung bleibt bei zusätzlichen Browser-Umbrüchen am Absatzrand aktiv (#318).

### Hinzugefügt

- Die schwebende Bedienleiste enthält jetzt ein fokusfreies Stimmen-Dropdown
  (`Klaus ▾`, `Sadaltager`, `Erinome`) anstelle des statischen „… liest“-Textes.
  Ein Stimmenwechsel während einer laufenden Sitzung greift ab dem nächsten noch
  nicht vorgepufferten Absatz, ohne bereits gepufferte Blöcke doppelt zu erzeugen
  (feat/readfree-leiste-stimmenwahl, 2026-12-16).

- Das Vorlesefenster hat Knöpfe ⏮ und ⏭ zum Springen zwischen Absätzen, zeigt
  den laufenden Absatz mit mitwandernder Wortmarkierung (geschätzt aus der
  Abspielposition) und lässt sich mit der Maus verschieben; das Audio der
  Sitzung bleibt bis zum Ende im Cache (#289, #288, #328, 2026-12-09).

- Das Tray-Menü lässt bis zum Neustart zwischen drei Vorlesestimmen wählen;
  Tooltip und Fenster nennen die aktive Stimme (#162, 2026-11-29).

- readFREE bereinigt Vorlesetext von ANSI-Sequenzen sowie Unicode-Steuer- und
  Formatzeichen und normalisiert Leerzeichen und Absätze. Die
  Vorlese-Aufwandsschätzung liefert Zeichen- und Blockzahlen sowie optional
  eine Kostenschätzung; Abnahmetests sichern das Verhalten, und ein CI-Gate
  führt die Tests aus (#134, 2026-11-22).

- Markierter Text lässt sich mit AltGr + Ö sowie zusätzlich mit Alt + Ö und
  Alt + Umschalt + Ö vorlesen (9e4bcf9f, 2026-11-09; 0573915e, 2026-11-09).

### Geändert

- Die Markierung in Chrome bricht nicht mehr nach dem ersten Wort ab, wenn Chrome dort
  keine Auswahl meldet (#439, 2026-12-14).

- Die Markierung im Originalprogramm übersteht jetzt Aufzählungszeichen, Sonderzeichen,
  Links und unsichtbare Trennstriche, die vor dem Vorlesen entfernt werden; das Protokoll
  nennt den Grund eines Rückfalls ins Fenster (#413, 2026-12-14).

- Kann readFREE im Originalprogramm nicht (mehr) markieren, etwa nach einem
  Fensterwechsel, zeigt die Leiste den laufenden Absatz mit mitwandernder
  Wortmarkierung und liest weiter (#389, 2026-12-14).

- readFREE markiert das laufende Wort mit der normalen Textauswahl im unterstützten
  Originalprogramm und zeigt währenddessen eine kompakte Leiste mit Absatzstatus und
  Wiedergabeknöpfen. Die Wortposition verwendet die Dauer der jeweils geladenen
  Audiodatei (#378, 2026-12-14).

- readFREE und seine Tests liegen nun im Projektordner
  `02_Softwareentwicklung_IT/readfree/`; zuvor lagen sie unter `werkzeuge/`
  (8df83c01, 2026-11-17).

- Das frühere Werkzeug „Markierung vorlesen“ heißt nun readFREE
  (640f817d, 2026-11-09).

### Behoben

- `MciSpieler.schliessen()` setzt die gespeicherte Blocklänge zurück, damit nach
  dem Schließen keine veraltete Audiodauer weiterverwendet wird (#74, 2026-12-28).
  Die übrigen Gegenprüfungs-Befunde aus `15baad39` (Pause beim Absatzsprung,
  Fensterziehen-Ende, `oeffnen()`-Reset, Cache-Doku) waren bereits im Lab
  enthalten (`fb766243`, #1).

- Die Wortmarkierung im Originalprogramm (Chrome/Chromium/Electron) bricht nach dem ersten Wort
  der zweiten Zeile nicht mehr ab: `Originalauswahl` prüft die exakte Textspanne auch bei
  normalisierten Zeilenumbruch-Endpunkten (`Compare() == False`) und fehlendem Block-Umbruch
  im Präfix, toleriert kurzzeitig die direkt vorige eigene Auswahl bei asynchronem `Select()`,
  sucht `TextPattern` bis 20 Ebenen tief (überspringt leere Kind-Patterns), akzeptiert
  Elementfokus-Wechsel innerhalb desselben Dokumentcontainers, scrollt beim Start und bei
  Wörtern außerhalb des Sichtbereichs automatisch per `ScrollIntoView` zum markierten Wort
  und protokolliert bei Rückfall den konkreten technischen Grund ohne Textinhalt (2026-12-16).

- Der Rauchtest meldet außerhalb von Windows die fremde Plattform und endet
  sauber; außerdem setzt er die Windows-Funktionstypen vor dem Aufruf
  (#240, 2026-12-05).

- Der Kommentar im Rauchtest kennzeichnet `erfunden` als künstlichen,
  nicht geheimen UI-Testwert (#173, 2026-11-25).
