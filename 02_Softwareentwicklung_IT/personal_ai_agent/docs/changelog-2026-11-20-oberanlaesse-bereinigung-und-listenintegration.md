# Changelog 2026-11-20 — Oberanlässe Deduplizierung & Listenintegration

## Problem (Auftrag Sebastian)

Sebastian meldete:
> *„Es gibt auch immer noch ein Problem: Da sind ja zweimal Mallorca-Urlaub 2003 als Oberanlässe irgendwie zu sehen, obwohl es eigentlich nur einer ist, und ich kann halt irgendwie sehe ja die anderen Anlässe, also diese Oberanlässe sollen auch erstmal auf der gleichen Ebene zu sehen sein wie alle anderen Anlässe, die noch keinen Oberanlass oder Unteranlass haben.“*

Konkret:
1. **Oberanlass-Duplikate:** „Mallorca-Urlaub 2003“ tauchte mehrfach auf, da `gruppe_speichern()` bei Aufrufen ohne `gruppe_id` blind neue IDs erzeugte und `gruppen_laden()` nur nach ID statt nach normalisiertem Gruppentitel deduplizierte.
2. **Zwei-Klassen-Darstellung:** Oberanlässe wurden in einer abgetrennten Sektion (`#erzaehl-gruppen`) über der Liste angezeigt, während ihre Unteranlässe weiterhin ungebündelt in `#erzaehl-liste` gerendert wurden.

## Ursache

- In `backend/app/services/anlassgruppen.py` fehlte eine Namens-Deduplizierung sowie eine Vorab-Suche nach aktiven Gruppen mit gleichem normalisierten Titel.
- In `frontend/erzaehlen.js` und `frontend/index.html` war das Rendern der Oberanlässe an `#erzaehl-gruppen` gekoppelt und Unteranlässe wurden in der Hauptschleife nicht ausgefiltert.

## Fix

1. **Backend (`anlassgruppen.py`):**
   - Titel-Normalisierung via `_titel_normalisieren(titel)` (`re.sub(r"[^a-z0-9]", "", titel.lower())`).
   - `_aktive_gruppe_fuer_titel(titel)` sucht gezielt in aktiven Gruppen nach passenden Titeln.
   - `_alias_karte()` und `_kanonische_id(gruppe_id)` leiten sekundäre aktive IDs namensgleicher Gruppen auf die kanonische ID der zeitlich neuesten Fassung weiter (aufgelöste Gruppen werden nicht aliasiert).
   - In `gruppen_laden()` werden aktive namensgleiche Gruppen zu einer kanonischen Gruppe vereinigt (Kennungen ohne Duplikate, Tage chronologisch sortiert und dedupliziert).
   - `gruppe_speichern()` erkennt namensgleiche bestehende Gruppen, führt Kennungen/Tage/Notizen zusammen und neutralisiert sekundäre Alt-IDs via `aufgeloest: True` (append-only).
   - `gruppe_aufloesen()` neutralisiert die kanonische ID sowie alle sekundären Zeilen.

2. **Frontend (`erzaehlen.js` & `index.html`):**
   - Neue Helfer `anlassJahrFuer(k)`, `gruppenDatumFuer(g)` (Kaskade Tage → Ereignisse → Titel → Zeit) und `gruppenJahrFuer(g)`.
   - Modulweiter Akkordeon-Zustand `offeneGruppen = new Set()`.
   - Herausfaktorisierung von `ereignislisteZeichnen()` aus `ereignislisteLaden()`:
     - Unteranlässe werden auf oberster Ebene von `#erzaehl-liste` ausgefiltert.
     - 3-Wege-Jahresfilter für Oberanlässe (Hauptjahr, Tag-Datum, Server-Ereignisse).
     - Beidseitig normalisierter Suchfilter (`sucheNorm = _erzaehlNormalisieren(...)`).
     - Oberanlässe werden direkt in `#erzaehl-liste` chronologisch zwischen die Einzelanlässe eingereiht.
     - Blätter-Knopf (`#erzaehl-mehr-knopf`) und Hinweistext (`#erzaehl-liste-hinweis`) werden deterministisch über den Modul-Zustand aktualisiert.
     - Asynchrones Nachladen in `gruppenLaden()` aktualisiert die Liste sofort bei Eintreffen der Gruppen.
   - Cache-Busting-Parameter in `index.html` auf `v=20261120A` angehoben (`style.css` und `erzaehlen.js`).

## Verifikation

- Backend-Tests in `backend/tests/test_anlassgruppen.py` um 4 neue Testfälle erweitert (16 passed via `tor.py`).
- Frontend-Tests in `frontend/tests/test_anlassgruppen.js` um Abschnitt 13 mit 8 Prüfungen erweitert (alle 13 Abschnitte passed via `node`).
