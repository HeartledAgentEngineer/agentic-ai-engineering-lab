# Frühere Agentengespräche nicht mit dem OrbitDesk-Stand verwechseln (28.12.2026, Issue #760)

**Befund am Gerät:** Auf Fragen nach früheren Gesprächen mit den Programmieragenten meldete Orbi, was gerade am PC läuft.
Dazu nannte er einen alten Eintrag aus dem eigenen Auftragsbuch als offenen PC-Auftrag.

**Geändert**

- `archiv_suchen` nennt jetzt die Arbeit mit Claude Code, Codex, Antigravity und Hermes ausdrücklich. Die Werkzeuge für
  den OrbitDesk-Stand sagen, dass sie nur den jetzigen Moment kennen.
- Die Anweisung fürs Sprachgespräch nannte nur laufende PC-Jobs, das Archiv fehlte. Es steht jetzt dabei.
- Fehlt die Verbindung zum PC, sagt Orbi das zuerst, statt „es läuft nichts“ zu melden.
- Unerledigte Einträge im eigenen Auftragsbuch gelten nach zwei Tagen als liegengeblieben. Sie werden nur gezählt,
  nichts wird gelöscht oder geändert.

**Messung mit dem Chatmodell** (nur erfundene Fragen, Chat und Sprache zusammen)

| Frage nach | vorher | nachher, zwei Läufe |
|---|---|---|
| Früherem: nur das Archiv gewählt | 16 von 24 | 43 von 48 |
| Jetzigem: nur den Stand gewählt | 16 von 16 | 32 von 32 |

In den fünf übrigen Fällen fragte das Modell beides ab, das Archiv war immer dabei.

**Noch offen:** Die Verbindung vom Handy zu OrbitDesk selbst fehlt weiter, das löst Issue #765.
