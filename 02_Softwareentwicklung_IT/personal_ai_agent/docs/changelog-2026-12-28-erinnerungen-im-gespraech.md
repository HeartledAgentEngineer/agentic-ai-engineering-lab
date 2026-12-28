# Erinnerungen im Gespräch aufräumen (28.12.2026, Issue #753)

„Räum meine Erinnerungen auf“ geht jetzt im Chat und im Sprachgespräch. Bisher gab es das nur als Knopf im Blatt.

**Ablauf**

1. Das Werkzeug `erinnerungen_aufraeumen` erstellt denselben Vorschlag wie der Knopf (#652) und ändert nichts.
2. Der Agent nennt Anzahl, Gründe und eine nummerierte Liste, höchstens 40 Einträge auf einmal. Im Sprachgespräch nennt
   er nur wenige Beispiele.
3. Erst nach einem Ja in der **nächsten** Nachricht wandern sie in den Papierkorb. Das Modell kann sich das Ja nicht
   selbst geben. „Nummer 3 und 7 bleiben“ geht auch.
4. „Hol sie zurück“ stellt alles zuletzt Verschobene wieder her, mit einem Stichwort nur passende Einträge.

**Schutz**

- Unklare Nummern verschieben nichts. Einträge, die sich seit dem Vorschlag geändert haben, bleiben.
- Antwortet das Modell nicht, nennt der Agent die Zahl der unbeurteilten Einträge.
- Nach einem Neustart des Servers braucht es einen neuen Vorschlag.

**Einzelne Einträge:** `erinnerungen_suchen` liefert jetzt die Kennung mit, die `erinnerung_loeschen` braucht. Vorher
konnte das Modell keinen Eintrag gezielt löschen. Gelöscht wird im Gespräch nur noch in den Papierkorb. „Entfernen“ im
Blatt löscht weiter endgültig.

**Messung für die Frage „Erinnerungen neben dem Archiv?“**

    python -B tools/handy/erinnerungen_messen.py --fragen 100

Das Werkzeug liest nur und gibt nur Zahlen aus: Bestand, Überschneidung mit dem Archiv und wie oft Einträge zu den
letzten Chatfragen passen. Mit `--fragen` geht jede Frage noch einmal an das Einbettungsmodell mit Speicherausschluss,
wie im Chat. Im Code gibt es keinen Import der eigenen Gespräche mit dem Agenten ins Archiv; auch das zeigt die
Messung. Ergebnis und Entscheidung stehen im Issue.

**Bibliotheks-Check:** Eigene Fachlogik auf dem vorhandenen Speicher, keine neue Abhängigkeit.
