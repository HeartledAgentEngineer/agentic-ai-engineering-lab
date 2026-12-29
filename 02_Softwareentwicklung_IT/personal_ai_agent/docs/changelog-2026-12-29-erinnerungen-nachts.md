# 29.12.2026: Erinnerungen räumen sich nachts selbst auf (#814, Teil 1)

Bisher ging Aufräumen nur auf Zuruf und mit Bestätigung (#652, #753). Jetzt macht es der Agent von selbst.

**Ablauf** (`backend/app/services/erinnerungen_nacht.py`)
- Einmal am Tag ab drei Uhr. War der Server nachts aus, holt er es nach dem nächsten Start nach.
- Doppeltes, lange vergangene Termine und Belangloses kommen in den Papierkorb, höchstens 60 Einträge am Tag.
  Endgültig gelöscht wird nichts.
- Das Urteil über Belangloses fällt das Sprachmodell des Agenten mit Speicherausschluss, wie beim Knopf.

**Schutz**
- Einträge ab Wichtigkeit 4 („Merk dir …“) bleiben immer.
- Zurückgeholtes trägt ab jetzt das Merkmal `behalten` und bleibt. Auch was schon im Papierkorb lag, verschiebt er
  nicht noch einmal.
- Was das Modell behalten wollte, wird ihm nicht jede Nacht neu vorgelegt. Sonst ginge guter Bestand nach und nach verloren.
- Antwortet das Modell nicht, bleiben die Einträge liegen, höchstens drei Versuche am Tag. Ist der gemerkte Stand
  unlesbar, passiert nichts.

**Sichtbar:** Im Blatt „Erinnerungen“ steht, wann zuletzt wie viele verschoben wurden. „Räum meine Erinnerungen auf“ nennt
es auch im Gespräch. „Hol sie zurück“ und der Knopf Papierkorb machen es rückgängig.

**Ausschalten:** `ERINNERUNGEN_NACHTS=false` in der `.env`.

**Nicht enthalten:** Nachdenken über neue Gespräche und Beziehungen als Graph (#814, Teile 2 und 3).

**Bibliotheks-Check:** Eigene Fachlogik auf dem vorhandenen Speicher, ein Hintergrundfaden genügt.

**Nachweis:** `backend/tests/test_erinnerungen_nacht.py`, `frontend/tests/test_erinnerungen_aufraeumen.js`, alles erfunden.
