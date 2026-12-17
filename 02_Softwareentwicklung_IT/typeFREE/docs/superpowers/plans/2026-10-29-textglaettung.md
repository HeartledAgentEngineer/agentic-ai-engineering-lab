# Textglaettung: Fassung 2

## Aktuelle Fortsetzung am 29.10.2026

Der Nutzer hat Codex erneut ausdruecklich als Master eingesetzt und beauftragt,
die besprochene Glattung weiterzufuehren. Profil und Besitz wurden frisch auf
codex bestaetigt. Keine automatische Zustellung oder Quittung wird behauptet.
Die Master-Schalter-Automatik selbst gehoert NICHT zu diesem Auftrag.

Die folgende Freigabefolge ersetzt den bisherigen pauschalen Integrationsblocker
in den historischen Journalzeilen unten. Produktcode und Modellwahl bleiben
unveraendert gegenueber dem bereits durch Hermes freigegebenen Luna-Diff.
Keine Umsetzung der separaten, fremden Absatzfunktion.

### Begrenzte Fertigstellung

1. Hermes prueft diesen Integrationsplan vor dem Erzeugen der Baukopie.
2. Eine neue lokale temporaere Baukopie aus `git archive HEAD` ausschliesslich
   fuer dieses Projekt erstellen. Nur unsere drei geaenderten versionierten
   Dateien (typefree.py, test_text_polishing.py, README.md) und diesen Plan
   uebernehmen. Keine .env, Logs, Originaldiktate oder unversionierte Dateien
   aus dem Arbeitsbaum kopieren. Die fremden Dateien bleiben am Originalort.
3. Den UNVERAENDERTEN vollstaendigen Projektpruefbefehl in der Baukopie starten:
   installierter Python 3.12 -m pytest windows/tests -q. Kein --ignore, kein
   Ausschluss von Tests in dieser Kopie, keine Aenderung am Test-Sammeln.
   Export und uebernommene Dateien mit Hashes dem Originaldiff zuordnen.
4. Erst nach Exit 0 diese exakt gepruefte Quellversion fuer Build/Commit
   verwenden. Ein gruenes Ergebnis bezieht sich ausschliesslich auf diese
   abgegrenzte Version, NICHT auf den weiterhin roten fremden Arbeitsstand.
   Hermes prueft Quellzuordnung, Testergebnis und begrenzten Umfang erneut.
5. Bei Freigabe gezielter Code+Tests+Doku-Commit, keine fremden Index-Eintraege
   uebernehmen, danach erlaubter Push und Abgleich zum Remote. Bei Konflikt
   oder rotem Prueflauf stoppen, nichts erzwingen.
6. PyInstaller aus der geprueften Kopie mit der bestehenden typeFREE.spec
   ausfuehren. Keine Installation von Abhaengigkeiten, keine .env im Paket.
   Die Build-Version ist dev, Commit ist der gepruefte eigene Commit.
7. Neue EXE und SHA256 lokal bereitstellen. Vor einem Austausch nur exakten
   vorhandenen Installationspfad und Prozesskennungen feststellen. Alte EXE
   eindeutig sichern; nur EXE austauschen und Hash vergleichen. Niemals das
   vorhandene update_exe.cmd ausfuehren, da es auch .env verarbeitet.
   Keine Registry-, Aufgabenplaner-, Hotkey-, Live- oder Schluesselaenderung.
8. Neustart nur mit vorheriger Nutzerinformation, ohne aktive Aufnahme zu
   verwerfen. Ist der Aufnahmestatus nicht sicher feststellbar, muss der Nutzer
   vor dem Beenden bestaetigen. Erforderliche Windows-Adminfreigabe nicht umgehen.
   Prozessstart/Dateihash belegen nur neuen Prozess, keine Audio-Ende-zu-Ende-
   Qualitaet behaupten. Bei fehlender Freigabe EXE bereitstellen und klar melden.

### Weiterhin geltende Grenzen

Die komplette Sammlung im urspruenglichen Arbeitsordner war wegen fremder
unvollstaendiger Absatzarbeit rot. Dieser Befund bleibt dokumentiert; es werden
keine Dateien geloescht, verschoben, pauschal ignoriert oder als behoben gemeldet.
Die saubere Baukopie ist ein explizit abgegrenzter Release-Kandidat, nicht eine
Ausblendung von Fehlern derselben Quellversion. Keine sensiblen Inhalte oder
echten Sprachaufnahmen fuer Tests verwenden. Die Modellqualitaet ist ohne echte
Modellpruefung nicht empirisch belegt. Die Schutzgrenze 60 % ab 80 Zeichen bleibt.

## Bisheriger Plan und historische Belege (Fassung 1)

## Ziel und Umfang

Der Nutzer hat die Umsetzung beauftragt: Beim vollstaendigen Einfuegen sollen
Fuellaute, abgebrochene Woerter, versehentliche Wort- und Satzteilwiederholungen
entfallen. Absichtliche Betonung, zitierte Laute, Bedeutung, Negationen und
Umgangssprache bleiben erhalten. Kein pauschales Ersetzen per Wortliste.

Kleine Aenderung an der bestehenden POLISH_ANWEISUNG in windows/typefree.py,
begleitet von Tests in windows/tests/test_text_polishing.py und README.md.
Kein zusaetzlicher Modellaufruf, keine neuen Abhaengigkeiten, keine Aenderung
an Anbieterketten, Plausibilitaetsgrenzen, Aufnahme, Ausgabe oder Konfiguration.
Live bleibt deaktiviert; der gemeinsam verwendete Prompt wirkt technisch
auch dort, ohne eigene Live-Aenderungen.

## Rollen und Datenschutz

Master: Codex (Profil und Besitz am 29.10.2026 bestaetigt).
Worker: GPT-6 Luna ueber ChatGPT. Gegenpruefer: Hermes / DeepSeek V4.1 Flash.
Nur Code und synthetische Beispiele; keine .env, Logs, Aufnahmen oder privaten
Transkripte lesen oder weitergeben. Keine automatische neue Kostenroute.

## Schritte

- [x] Hermes prueft diese Fassung vor Produktcode-Aenderungen.
- [x] Worker ergaenzt zuerst fehlschlagende Prompt-Vertragstests: Fuellaute nur
  ohne Bedeutung; zitierte und besprochene Laute erhalten; abgebrochene Woerter
  und Satzneustarts entfernen; versehentliche Wort-/Satzteilwiederholung
  entfernen; Betonung und Negation erhalten; im Zweifel Original belassen.
- [x] Worker ergaenzt explizite Regeln und synthetische Vorher-/Nachher-Beispiele
  im vorhandenen Prompt. Bisherige Anforderungen bleiben erhalten. Insbesondere
  das bisherige Kuerzungsverbot gegenueber erlaubten Bereinigungen klarstellen.
- [x] README beschreibt den tatsaechlichen Umfang und die Grenzen. Keine
  Behauptung, Mock-Tests belegten die Qualitaet realer Modellantworten.
- [x] Fokustests: py -3.12 -m pytest windows/tests/test_text_polishing.py -q.
- [ ] Gesamtpruefung: py -3.12 -m pytest windows/tests -q.
- [x] Hermes prueft Diff und eigene Belege, Protokoll dem Nutzer zeigen.
- [ ] Nach Freigabe gezielter gemeinsamer Commit von Code, Tests und Doku;
  Push erst nach erfolgreicher Gesamtpruefung. Kein Build/Installieren oder
  kostenpflichtiger Sprachmodell-Qualitaetstest ohne gesonderten Auftrag.

## Testfaelle (synthetisch)

- 'Ich, aehm, starte den Test.' -> 'Ich starte den Test.'
- 'Wir wir pruefen das, wir pruefen das morgen.' -> 'Wir pruefen das morgen.'
- 'Bitte die Kon-, die Konfiguration laden.' -> 'Bitte die Konfiguration laden.'
- 'Das ist sehr, sehr wichtig.' bleibt als Betonung erhalten.
- 'Das ist nicht unmoeglich.' behaelt seine Negation.
- 'Das Wort aehm ist ein Fuelllaut.' behaelt das besprochene Wort auch ohne
  Anfuehrungszeichen. In echten Prompt-Beispielen deutsche Umlaute verwenden.
- 'Oh, das tut weh!' und 'Ist das genau der Wert?' bleiben bedeutungstreu.

## Grenzen und Review-Fokus

Prompt-Vertragstests beweisen nur die uebergebenen Regeln, nicht die Befolgung
durch ein externes Modell. Ohne Audio sind Betonung und absichtliche Wiederholung
nicht immer eindeutig: im Zweifel erhalten. Starke legitime Kuerzung kann die
bestehende 60-Prozent-Sicherung zurueckweisen; deren Umbau ist nicht Teil dieses
ersten Schritts. Kein pauschales Loeschen von 'ne', 'also', 'quasi' oder 'genau'.

## Journal

- Git-Abgleich erfolgreich (Already up to date). Lesen der offenen GitHub-Issues
  scheiterte an Zugriff auf das gemeinsame Repo; Wiederholung mit Freigabe folgt.
- Planpruefung Runde 1: Timeout 240 s, keine Freigabe. Ein eigener Folgelauf
  mit ebenfalls falschem relativen Vorlagepfad wurde gezielt beendet.
- Korrektur: pruefkreis startet im gemeinsamen Repository, deshalb muss die
  Vorlage mit 02_Softwareentwicklung_IT/typeFREE/ beginnen. Keine Aenderung am
  Pruefwerkzeug selbst. Das war vermeidbarer Orchestrierungsaufwand; kuenftig
  vor dem Start den Bezugspunkt relativer Pfade pruefen.
- Planpruefung Runde 2: Hermes / deepseek/deepseek-v4.1-flash, FREI,
  173,9 s, gemeldete Kosten 0,0073 USD. Bestehende woertlich geschuetzte
  Prompt-Saetze durch Ergaenzung klarstellen, nicht ersetzen.
- Ausgangspruefung: 12 passed in 9.89s, Exit 0. In dieser Umgebung braucht der
  installierte Python-Interpreter erweiterte Zugriffsrechte; kein Installieren.
- Ausfuehrer GPT-6 Luna gestartet, frischer Kontext, nur die drei technischen
  Zieldateien. Fremde unversionierte Projektdateien bleiben unangetastet.
- TDD RED durch Master: installierter Python -m pytest
  windows/tests/test_text_polishing.py -q, Exit 1, 2 failed / 12 passed in
  8.58s. Neue Vertragstests scheitern an fehlenden Regeln/Beispielen im
  uebergebenen System-Prompt. Worker setzt jetzt Prompt und README um.
- Zwei Worker-Korrekturrunden waren noetig, weil der zusammengesetzte Prompt
  noch nicht alle eigenen Vertragstests erfuellte. Das zeigt den Nutzen des
  frischen Master-Testlaufs und war keine Freigabe allein nach Worker-Meldung.
- TDD GREEN durch Master: installierter Python -m pytest
  windows/tests/test_text_polishing.py -q, 14 passed in 7.20s, Exit 0.
- Vollstaendige Projektpruefung: installierter Python -m pytest windows/tests
  -q, 58 failed / 588 passed / 8 errors in 49.84s, Exit 1. Alle gemeldeten
  Fehler liegen in windows/tests/test_absaetze.py. Diese Datei und
  windows/absaetze.py waren bereits vor unserer Aenderung untracked; ihnen
  fehlen Implementierung und Anbindung (z.B. absaetze_an). Sie bleiben fremde
  Arbeit und werden nicht veraendert, geloescht oder ausgeblendet.
- Eine gesonderte Diagnose fuehrt die per git ls-files ermittelten versionierten
  Tests aus; sie ersetzt NICHT den roten Gesamtpruefbefehl und ist keine
  Freigabe fuer Commit/Push/Build/Installation.
- Ergebnis dieser Diagnose: 571 passed in 40.96s, Exit 0. Aufruf: git ls-files
  -- windows/tests/test_*.py als Dateiliste an installierten Python -m pytest
  uebergeben; keine Dateien geloescht, verschoben oder ignoriert.
- Ergebnispruefung Runde 3: Hermes / deepseek/deepseek-v4.1-flash, FREI,
  97,3 s, gemeldete Kosten 0,0092 USD. Keine neuen konkreten Fehler.
  Pruefer hat ohne Terminal statisch am Code geprueft; frische Testlaeufe
  stammen vom Master, nicht vom Pruefer. Fremde fehlende Absatz-Anbindung
  unabhaengig am Code bestaetigt. Beide Freigabeprotokolle im Chat verlinkt.
- Integration bleibt bis zu gruener Gesamtpruefung blockiert; kein Commit,
  Push, Build oder Installieren bei rotem Gate. Der Nutzer muss die separate
  Absatzarbeit klaeren, bevor die neue EXE veroeffentlicht werden kann.
- Ergebnis dieses Schritts: lokal geaenderter und begrenzt freigegebener
  Quellcode, keine Behauptung einer geaenderten laufenden App oder gemessener
  Modellqualitaet. Live-Einstellung, Anbieter und Schutzgrenzen unveraendert.

## Auftrag zur Ergebnispruefung

Pruefe nur den Glattungs-Diff in windows/typefree.py (POLISH_ANWEISUNG), die
beiden neuen Vertragstests in windows/tests/test_text_polishing.py und den
README-Abschnitt Prompt-Design. Vergleiche den vorliegenden Code mit Ziel und
Umfang dieses Plans. Keine .env, Logs, Audio, config oder Originaldiktate lesen.
Pruefe insbesondere Schutz vor Bedeutungsverlust, Konsistenz der Beispiele,
unveraenderte Anbieter/Schutzgrenzen und ehrliche Dokumentation der Testgrenzen.
Kein kostenpflichtiger Modelltest. Die Glattungs-Tests sind gruen, das gesamte
Projekt wegen fremder unvollstaendiger Absatzarbeit rot: deshalb keine
Veroeffentlichungsfreigabe behaupten. Eine technische Freigabe des begrenzten
Diffs waere getrennt vom weiterhin blockierten Projektabschluss zu bewerten.
