# Archivsuche nach Zeitraum und Quelle (28.12.2026, Issue #661)

`archiv_suchen` nimmt zusätzlich `von`, `bis` (JJJJ-MM-TT, beide Tage zählen mit) und `quelle` an. Damit gehen Fragen wie
„Was schrieb mir X im Sommer 2024 über Y?“ oder „Was habe ich im Dezember mit Claude entschieden?“.

- **Vor der Auswahl:** Der Filter wirkt in der Wortsuche und in der Bedeutungssuche, bevor die besten Treffer bestimmt
  werden. Sonst verdrängen ähnlichere Stellen aus anderen Jahren das Gesuchte. Er gilt auch für den Chat mit einem Kontakt
  und für gemeinsame Gruppen.
- **Ortszeit:** Tagesgrenzen gelten in deutscher Zeit, auch an den Tagen der Zeitumstellung. Abschnitte ohne Zeitangabe
  fallen bei gesetztem Zeitraum heraus.
- **Quelle:** `whatsapp`, `chatgpt`, `gemini`, `claude`, `codex`, `antigravity`, `hermes`. „Claude“ umfasst Web und
  Claude Code, `agenten` alle Programmieragenten. Bei unbekannter Quelle nennt der Agent die vorhandenen.
- **Kein Rückfall:** Findet sich nichts, sagt der Agent, worin er gesucht hat. Der alte Archivdienst kennt die Grenzen
  nicht und wird dann nicht gefragt.
- **Heutiges Datum:** Der Werkzeughinweis nennt es dem Modell, damit „letzten Monat“ richtig umgerechnet wird.

Nachweis: `backend/tests/test_archiv_zeitraum_quelle.py`, nur mit erfundenen Daten. Offen: Antworten am echten Bestand und
die Messung, ob Chatname und Datum im eingebetteten Text die Treffer verbessern.
