# Orbi löscht leere Personenprofile (#609)

**Anlass:** Orbi hatte ein zweites, leeres Profil angelegt und konnte es nicht löschen.

**Neues Werkzeug `person_profil_loeschen`** (`backend/app/services/werkzeuge.py`, Kern `leeres_profil_loeschen()` in `gruppen_quiz.py`)
- Löscht nur Profile ohne Bildgruppen, zugeordnete Gesichter, Referenzeintrag und Telefonbuch-Kontakt. Sonst Ablehnung mit Zahlen. Ist eine Zuordnungsdatei unlesbar, wird nichts gelöscht.
- Fragt vorher und nennt, ob Notizen, Geburtstag oder andere Angaben drinstehen.
- Rückgängig im Personen-Quiz stellt das Profil vollständig wieder her.
- Fotos, Gesichter und Zuordnungen werden nie gelöscht.

**Keine still angelegten Profile mehr:** `person_profil_aendern` speichert bei unbekanntem Namen nichts, nennt ähnliche Namen und fragt nach.

**Rückfragen sind technisch abgesichert:** Eine Bestätigung zählt nur, wenn zu genau diesem Namen in der vorigen Nachricht gefragt wurde (`neue_nachricht()`, aufgerufen in Chat und Sprache). Das Modell kann sich nicht selbst bestätigen.

Der Vergleich ähnlicher Namen nutzt `difflib` aus der Standardbibliothek. Geprüft mit `backend/tests/test_leere_profile.py` und erfundenen Namen, am Handy noch nicht getestet.
