# Folgeaufträge in OrbitDesk

Eine Projektkopie bleibt reserviert, solange ihr Arbeitsbranch ausgecheckt ist.
Die Karte ordnet das Issue über das Label `projekt:<name>` und die Nummer am
Branchende zu, beispielsweise `fix/probe-ansicht-42`. Ein vorhandener Branch
allein belegt keine Chataktivität. Codex-Unteragenten mit einer eindeutigen
`parent_thread_id` werden als Helfer angezeigt. Für separat gestartete Prozesse
ohne diese Verbindung rät OrbitDesk keine Elternrolle.

## Freigabe durch den zuständigen Agenten

Der Webprozess prüft alle 30 Sekunden, ob lokal ein Folgeauftrag vorgemerkt ist.
Die Vormerkung ist ein technischer Eintrag des Masters nach der unabhängigen Prüfung.
Der Master gleicht zuerst die tatsächlichen Modelle, das Urteil und den geprüften
Commit mit dem Prüfprotokoll ab. OrbitDesk prüft die angegebenen Modellfamilien und
den Commit. Es authentifiziert das Urteil des Prüfers nicht selbst.

Im OrbitDesk-Paket mit dessen Python-Umgebung ausführen. Das Beispiel enthält
Platzhalter. Jede Vormerkung gilt für genau einen PR. Die Nummern nach
`--erlaubt` grenzen die auswählbaren Folge-Issues ein.

```text
python -m orbitdesk.folge_dienst vormerken probe 80 42 --stand <40-stellige-Commit-ID> --autoren gpt-6-sol gpt-6-luna --pruefer deepseek-v4.1-flash --urteil FREI --erlaubt 43 44
```

Der lokale Dienst verlangt die aktive globale Automatik, ein aktives Projektpaar,
eine eindeutige Besitzmarke und einen bereiten, fest gebundenen Zielchat. Sensible
Projekte sind ausgeschlossen. Er prüft in GitHub den Merge nach main, den
geprüften Stand, das zu schließende Issue und die Pflichtprüfungen. Vor dem
Umschalten müssen Änderungen und laufende Git-Vorgänge abgeschlossen sein.
Die stehende Kopie wird ohne Löschung auf origin/main gestellt. Das Aufräumen
der Branches bleibt Teil des normalen Merge-Ablaufs. Bleibt dabei ein fertiger
Branch liegen, löscht ihn `branch_aufraeumen.py` später selbst (#861, siehe README).

## Freigabe je Projekt mit dem Schalter

Seit 0.10.78 gibt es in den Einstellungen je Projekt „Nach einer Aufgabe die nächste
starten“. Die Vorgabe ist nein, das Einschalten fragt nach. Ist der Schalter an, liest
der Webprozess alle 30 Sekunden die gemergten Pull Requests. Der neueste Merge seit dem
Einschalten wird vorgemerkt, wenn er genau ein Issue schließt und dessen Nummer am
Branchende steht. Eine Vormerkung von Hand hat Vorrang und bleibt unverändert.

Es gelten dieselben Prüfungen wie unten: Merge nach main, grüne Pflichtprüfungen, saubere
Arbeitskopie, Besitzmarke und ein bereiter, eindeutig gebundener Chat. Dazu kommen:

- Das zuständige Programm ist frisch gemessen und nicht im Limit.
- Unter „Projekte gleichzeitig“ ist noch Platz.
- Jede offene Aufgabe des Projekts ist freigegeben. Die Reihenfolge in „Was noch kommt“ entscheidet.

Ein Prüfurteil einer zweiten Modellfamilie verlangt dieser Weg nicht. Der Schalter
„Wechselt bei Limit“ und die globale Automatik müssen dafür nicht an sein. Solange nichts
verschickt ist, bleibt der Start von Hand möglich und beendet die Vormerkung. Ausschalten
beendet sie ebenfalls, bereits Verschicktes bleibt. Ein neuerer Merge der verschickten
Aufgabe gilt als Beleg, dass sie erledigt ist, auch wenn die Quittung fehlt.

## Pull Requests zu Ende bringen

Seit 0.10.110 gibt es je Projekt den Schalter „Pull Requests zu Ende bringen“ (`landung.py`), Vorgabe nein. Er ist
unabhängig vom Schalter für die nächste Aufgabe. Im selben 30-Sekunden-Takt liest OrbitDesk die offenen Pull Requests und
schickt dem gebundenen Chat eine feste Nachricht:

| Zustand | Auftrag an den Chat |
|---|---|
| Prüfung rot | Ursache suchen, im selben Branch beheben, neu hochladen |
| main fehlt | `gh pr update-branch`, danach nicht warten |
| Prüfung grün | Gegenprüfung nach Risikostufe feststellen, dann mit `--match-head-commit` zusammenführen und aufräumen |

- Gesendet wird frühestens zwei Minuten nach dem ersten Sehen und nur, wenn der Chat nicht arbeitet, sein Programm frisch
  gemessen frei ist und GitHub denselben Commit und Zustand gerade noch einmal bestätigt.
- Der Versand ist vorher in SQLite reserviert. Derselbe Zustand desselben Commits geht nie zweimal an denselben Chat.
  Einen zweiten Versuch gibt es nur, wenn das Projekt nach einer halben Stunde ohne Regung einen anderen Chat hat.
- Für „grün“ und „main fehlt“ ist immer nur ein Pull Request zugleich dran, höchstens eine halbe Stunde lang.
- Im Limit wartet OrbitDesk. Den Wechsel des Programms macht nur „Wechselt bei Limit“.
- Hermes wird nicht geweckt, weil jede Nachricht Geld kostet. Entwurf, Konflikt, fehlende Freigabe oder Pflichtprüfung
  werden nur angezeigt. Fremde Repositories, andere Zielbranches und sensible Projekte bleiben außen vor.
- Automatische Updates (Dependabot) kommen einmal als Aufgabe in die Warteschlange ihres Projekts. Updates ohne eigenen
  Projektordner werden nur angezeigt.

OrbitDesk kann nicht sehen, ob eine Gegenprüfung vorliegt. Das stellt der Chat vor dem Zusammenführen fest.

## Reihenfolge und Quittung

Die erste wartende Aufgabe zählt. Bei einer nicht freigegebenen Aufgabe wartet
OrbitDesk. Eine Änderung der Reihenfolge greift bis zur Versandreservierung.
Die lokale SQLite-Datei speichert die Reihenfolge und den Bearbeitungsstand.
Ein bereits reservierter Auftrag wird auch nach einem Neustart nicht erneut
versandt. Der gebundene Chat bekommt den Befehl für die lokale Quittung mit
Projekt, PR und Issue. Die registrierte Chatbindung wird vor Ort verglichen.
Eine erfolgreiche Quittung allein gilt noch nicht als beobachteter Arbeitsbeginn.

Bei einer unklaren Zustellung im Zielchat prüfen, ob der Auftrag angekommen ist.
Der Dienst wiederholt den Versand nicht automatisch. Solange die Quittung oder
der belegte Arbeitsbeginn fehlt, bleibt der Status im rechten Dock sichtbar.
Eine Änderung des gebundenen Chats beendet den alten Auftrag nicht automatisch.

## Ruhende Projekte (#682)

Alle zwei Minuten sieht `folge_dienst.ruhende` nach, ob ein Projekt mit eingeschalteter Automatik offene Aufgaben hat, aber keinen
Folgeauftrag. Dann merkt es einen Startauftrag ohne Pull Request vor (`folgestart.ruhend_vormerken`, Nummern ab 1.000.000.000).
Er läuft durch dieselben Prüfungen wie ein Auftrag nach einem Merge. Zusätzlich gilt:

- Es startet nur ein ruhendes Projekt zur Zeit, in der Reihenfolge der Projekte.
- Unter 1 GB freiem Arbeitsspeicher wartet der Start.
- Ein Zweig im Arbeitsordner wird nur gelöst, wenn ein Pull Request mit genau diesem Stand gemergt ist.
- Wer die Automatik ausschaltet, bekommt keinen Start mehr. Der Schalter wird unmittelbar vor dem Versand noch einmal gelesen.
