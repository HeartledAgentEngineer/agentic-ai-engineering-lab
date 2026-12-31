# readFREE im Personal AI Agent (#726)

Im Seitenmenü readFREE wählen. Lokale PDFs über die Dateiauswahl öffnen oder nach einem Dateinamen im pCloud-Hauptordner suchen. „Paul, suche PDF Probe“ funktioniert als Text oder über den Sprachbefehl im Chat. Ein Treffer öffnet direkt, mehrere ergeben eine Auswahl. Die Suche ist auf 30 PDF-Treffer begrenzt und durchsucht keine Unterordner.

Der Lesemodus zeigt die Textschicht mit stabilen Absatzkennungen. Den gewünschten Absatz antippen und Vorlesen wählen. Stopp unterbricht, ein erneuter Start beginnt am aktuellen Absatz. Android benötigt eine installierte deutsche Offline-Stimme. Browser benötigen eine lokale deutsche Web-Speech-Stimme. Kein externes Sprachmodell. Beim Tabwechsel endet die Wiedergabe.

Eigene Meldungen gibt es für Passwortschutz, beschädigte Dateien, Scans ohne Text und zu große Dateien, auch aus der Cloud. Das Vorlesen am Handy braucht die App-Version 0.15; Lesen und Suchen gehen schon mit der alten App.

Grenzen sind 8 MiB, 100 Seiten und 500.000 Zeichen. Keine OCR oder originalgetreue Seitenansicht. Die geschützten POST-Routen verarbeiten die PDF im Speicher und liefern Ergebnisse mit no-store. Der Lesetext bleibt bis zum nächsten Import oder Neuladen im Tab.

Nachweis am PC mit künstlicher PDF im 360 Pixel breiten Chrome-Fenster, echtem Parser und simulierter Sprachausgabe. Die Cloud wurde durch einen Testdienst ersetzt. Echte Android-Tonwiedergabe und private Cloud-Dateien wurden nicht geprüft.

Seit #849 sucht der Bereich in der ganzen Cloud: `docs/changelog-2026-12-29-pdf-cloudsuche.md`.

## Große PDFs vorlesen (#939)

Lokale Dateien und Cloud-PDFs mit Textschicht können bis 64 MiB eingelesen werden. Die Grenzen von 100 Seiten und 500.000 Zeichen bleiben bestehen. Die Bearbeitung bleibt auf 8 MiB beschränkt. Der lokale Upload verwendet einen einzigen Dateipuffer. Bildscans ohne Textschicht erfordern weiterhin Texterkennung.

## Lokale Browserstimme (#942)

Beim Vorlesen wartet der Browser bis zu drei Sekunden auf die lokale deutsche Stimme. Stopp oder ein Dokumentwechsel beendet das Warten. Eine reine Online-Stimme bleibt ausgeschlossen. Die native Android-Sprachausgabe ist unverändert.

## OpenRouter optional (#970)

„OpenRouter vorlesen“ fragt vor dem Start nach Zustimmung und nennt die ungefähre Textmenge. Pro Anfrage geht nur ein Textblock einer Seite an den konfigurierten Vorlesedienst. Das Backend verlangt den separaten Vorleseschlüssel und fordert Zero Data Retention sowie ausgeschlossene Datensammlung an. Keine automatische Nutzung des Hauptschlüssels. Stopp verhindert Folgeanfragen, bereits begonnene Anfragen können Kosten verursachen. Die lokale Taste bleibt separat. Keine echte Anbieterprobe.
