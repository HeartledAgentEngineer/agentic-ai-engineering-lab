# Im Chatverlauf ab einer Fundstelle weiterlesen (#628)

**Vorher:** Die Archivsuche lieferte nur einzelne Ausschnitte. „Wie ging das weiter?“ konnte Orbi nicht beantworten.

**Jetzt**
- Neues Werkzeug `archiv_weiterlesen` (`backend/app/services/werkzeuge.py`, Kern `ArchivSuche.weiterlesen`): liest im selben Chat ab einer Fundstelle weiter oder zurück, zeitlich geordnet.
- Je Schritt höchstens 40 Nachrichten und rund 4.500 Zeichen, eine einzelne Nachricht höchstens 1.500 Zeichen. Orbi erfährt, ob noch mehr folgt.
- `archiv_suchen` nennt zu Treffern aus dem vollen Index eine Stelle (Nummer und Prüfwert). Passt der Prüfwert nicht mehr, etwa nach einem neu gebauten Index, sucht Orbi neu, statt in einem anderen Chat weiterzulesen.

**Datenschutz:** Nur lesend, keine Inhalte in Protokollen. Die gelesenen Nachrichten gehen wie die Fundstellen der Suche an das Sprachmodell, je Schritt aber mehr Text als bei einem einzelnen Treffer.

Geprüft mit `backend/tests/test_archiv_weiterlesen.py` und erfundenen Daten.
