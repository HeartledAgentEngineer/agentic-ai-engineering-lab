# Glattung: begrenzte Integration, Fassung 1

## Auftrag

Codex ist auf ausdruecklichen Nutzerauftrag wieder Master. Die durch Luna
erstellte Prompt-Aenderung wurde durch Hermes in Runde 3 technisch freigegeben.
Keine weitere Produktcode-Aenderung. Ziel ist eine getestete neue EXE.
Der Nutzer fuehrt den Austausch selbst als Administrator durch.
Codex beendet die laufende App NICHT und installiert NICHT selbst.

## Plan zur Freigabe vor Ausfuehrung

1. Eigenen temporaeren Bauordner anlegen. Mit git archive HEAD nur versionierte
   Projektdateien exportieren. Dateiliste vor dem Export filtern: keine .env*,
   keine *.log*, keine windows/referenzaudio/ und keine Audio-Dateien.
   Keine unversionierten Dateien aus dem bestehenden Arbeitsbaum exportieren.
2. Exakt die bereits geprueften Aenderungen uebernehmen: windows/typefree.py,
   windows/tests/test_text_polishing.py, README.md; dazu eigene Plan-Dokumente.
   SHA256 der uebernommenen Dateien und Basis-Commit als Manifest festhalten.
   Fremde absaetze.py, test_absaetze.py und pytest.ini bleiben unangetastet.
3. In dieser Baukopie VOLLSTAENDIG testen: Python 3.12 -m pytest windows/tests -q.
   Keine --ignore-Option und keine Auswahl einzelner Tests. Bei Exit ungleich 0
   kein Build, Commit oder Push. Bei Erfolg ist NUR diese Bauversion gruen,
   nicht der urspruengliche Arbeitsordner mit fremden unvollstaendigen Dateien.
4. Hermes prueft Zuordnung zum begrenzten Diff und neue Testbelege. Erst danach
   gezielter Code+Tests+Doku-Commit, keine fremden Indexeintraege; erlaubter Push.
   Keine Konflikte oder fremden Aenderungen ueberschreiben.
5. Bestehende typeFREE.spec in der geprueften Kopie mit vorhandenem PyInstaller
   bauen (Version dev, eigener Commit als TYPEFREE_COMMIT). Nichts installieren.
6. EXE und SHA256 als lokalen Artefakt bereitstellen. Eingebetteten Prompt
   gegen den geprueften Quelltext pruefen; keine Sprachmodell-/Audioanfrage.
7. Nutzer bekommt Anleitung fuer EXE-Sicherung, Beenden der alten App, Austausch
   nur der EXE und Neustart mit Windows-Adminbestaetigung. Keine .env-, Live-,
   Hotkey-, Registry- oder Autostart-Aenderungen. Nicht das existierende
   update_exe.cmd verwenden, weil dieses auch Schluesseldateien verarbeitet.

## Transparenz und Grenzen

Der urspruengliche Arbeitsbaum hatte 58 fehlschlagende Tests und 8 Setupfehler,
alle in fremder, unfertiger Absatzarbeit. Nicht loeschen/verschieben/ignorieren
und nicht als behoben melden. Die Baukopie enthaelt ALLE versionierten Tests.
Der Fokus bleibt ausschliesslich Textglattung. Reale Modellqualitaet ist durch
Prompt-Vertragstests nicht empirisch bewiesen. Plausibilitaetsgrenzen und
Modellketten bleiben unveraendert. Keine privaten Logs oder Diktate lesen.

## Journal

- Groessere Integrationsvorlage: Runde 4, Timeout 300 s, KEINE Freigabe.
- Diese kurze Vorlage ist fuer den Integrationsweg massgeblich. Vorherige
  Plan-/Journaltexte sind historische Belege, keine weitergeltende Anweisung
  zum autonomen App-Neustart.
- Nutzer hat anschliessend klargestellt, dass er das Update selbst mit
  Administratorrechten ausfuehrt. Keine weitere Freigabe fuer die fremde
  Absatzfunktion erforderlich; diese bleibt ausserhalb des Auftrags.
- Frischer Fokustest im Original: 14 passed in 67.50s, Exit 0.
- Frischer Gesamtlauf im Original: 59 failed / 587 passed / 8 errors in
  160.42s, Exit 1. Gegenueber dem vorherigen Lauf scheiterte zusaetzlich der
  Windows-Verknuepfungstest. Unveraenderter gezielter Wiederholungslauf:
  1 passed in 29.02s, Exit 0. Keine Installer-Aenderung vorgenommen; daraus
  keine Gruen-Aussage fuer die komplette Sammlung ableiten.
- Integrationspruefung Runde 5: FEHLER, Timeout 900 s (Dauer 901,4 s),
  keine Ausgabe und KEINE Freigabe. Protokoll im Chat verlinkt. Kein weiterer
  kostenpflichtiger Versuch. Die bestehende Codefreigabe aus Runde 3 wird
  nicht als Freigabe dieses neuen Integrationsplans umgedeutet.
- Aktueller Blocker ist der nicht antwortende Integrationspruefer. Baukopie
  nicht erzeugt, kein Build/Commit/Push, keine laufende App veraendert.
  Vor Fortsetzung ist eine ausdrueckliche, auf diesen unveraenderten und
  bereits codegeprueften Diff begrenzte Entscheidung zum Pruefablauf noetig.
