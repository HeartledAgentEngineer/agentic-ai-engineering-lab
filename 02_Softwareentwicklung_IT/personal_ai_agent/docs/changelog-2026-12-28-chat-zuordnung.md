# WhatsApp-Chats behalten beim Umbenennen ihre feste Zuordnung (#623)

**Vorher:** Die Kennung eines Gesprächs entstand bei jedem Import aus dem Anzeigenamen. Nach einer Umbenennung konnte derselbe Chat als zweites Gespräch im Archiv landen. In Gruppen fehlte der Absender.

**Jetzt** (`backend/scripts/whatsapp_db_import.py`, neu `backend/scripts/whatsapp_kennungen.py`)
- `whatsapp_kennungen.json` neben dem Archiv merkt sich je WhatsApp-Chat das Archivgespräch. Sie enthält keine Telefonnummern, sondern Prüfwerte (HMAC-SHA256 mit lokalem Zufallsschlüssel) sowie Kennung und Titel des Gesprächs. Nummer und LID derselben Person führen zum selben Gespräch.
- Bestehende Gespräche werden über den Inhalt verknüpft, jetzt auch über Anrufe und Anhänge. Reicht der Beleg nicht, bleibt der Chat offen: Er wird gezählt, aber nicht importiert.
- Zwei Kontakte mit gleichem Namen bleiben zwei Gespräche.
- Gruppennachrichten beginnen mit `[Name]`, wenn der Absender bekannt ist (Einzelchat im Telefonbuch oder WhatsApp-Anzeigename). Beim Abgleich zählt der Name nicht mit, alte Zeilen werden nicht verdoppelt.
- Ist die Datei beschädigt, bricht der Lauf mit Exit 2 ab.

**Grenzen:** Ein umbenannter Chat behält im Archiv seinen ersten Titel, die Suche findet ihn noch nicht unter dem neuen Namen. Der Altbestand wird nicht umgeschrieben.

Geprüft mit `backend/tests/test_whatsapp_kennungen.py` und erfundenen Daten, noch kein Lauf mit echten Daten.
