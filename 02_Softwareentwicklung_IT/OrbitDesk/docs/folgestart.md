# Folgeaufträge in OrbitDesk 0.10.40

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
python -m master_schalter.folge_dienst vormerken probe 80 42 --stand <40-stellige-Commit-ID> --autoren gpt-6-sol gpt-6-luna --pruefer deepseek-v4.1-flash --urteil FREI --erlaubt 43 44
```

Der lokale Dienst verlangt die aktive globale Automatik, ein aktives Projektpaar,
eine eindeutige Besitzmarke und einen bereiten, fest gebundenen Zielchat. Sensible
Projekte sind ausgeschlossen. Er prüft in GitHub den Merge nach main, den
geprüften Stand, das zu schließende Issue und die Pflichtprüfungen. Vor dem
Umschalten müssen Änderungen und laufende Git-Vorgänge abgeschlossen sein.
Die stehende Kopie wird ohne Löschung auf origin/main gestellt. Das Aufräumen
der Branches bleibt Teil des normalen Merge-Ablaufs.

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
