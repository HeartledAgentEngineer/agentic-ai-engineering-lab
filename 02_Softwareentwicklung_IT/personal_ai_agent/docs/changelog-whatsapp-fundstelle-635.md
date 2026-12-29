# WhatsApp-Bilder an Archivstellen (#635, Schritt 2a)

Beim schreibenden Handy-Import verbindet der Agent die Zuordnungsdatei aus Schritt 1 mit dem lokalen Suchindex. Der Probelauf schreibt keine Verweise. Ein erneuter Import kann auch vorhandene Nachrichten ergänzen. Das Original und die Ausgabe zum Weiterlesen erhalten bei eindeutiger Zuordnung das optionale Feld bild_fileid.

Eine reine Pfadübereinstimmung reicht nicht. Die geprüfte Zuordnung muss zur Chat- und Nachrichtenkennung, Zeit in Millisekunden und Richtung passen. Die Archivseite benötigt genau einen passenden Datensatz im aufgelösten Gespräch zur selben Zeit und mit derselben Rolle. Bei Mehrdeutigkeit bleibt das Feld aus. Der Abgleich überschreibt keine Nachrichtentexte.

Geprüft mit künstlichen Sicherungs- und Archivdaten. Die Anzeige mit Vorschau, Beschreibung und Personen sowie die Anlassvorschläge bleiben eigene Schritte. Kein Test mit persönlichen Daten.


## Schritt 2b: Bildbeschreibung, Personen und lokale Vorschau (#635)

- **`backend/app/services/whatsapp_bildindex.py` & `models.py`:** `bild_meta_aus_archiv()` liest vorhandene Bildbeschreibungen (`photos`) und bestätigte Personennamen (`photo_faces` + `persons`) rein lesend aus `life_archive.db` (`LIFE_ARCHIVE_DB_PFAD` in Tests). `bild_anreichern()` ergänzt Nachrichten mit gültiger `bild_fileid` um die lokale Vorschau-URL `/api/cloud/thumb?fileid=<id>&groesse=480x480`, `bild_beschreibung` und `bild_personen`; `bild_hinweis_text()` formatiert `Bild vom <Tag> — <Beschreibung> (Personen: …)`; `bild_quelle_objekt()` liefert ein `models.Source`-kompatibles Quellen-Objekt.
- **`backend/app/services/archiv_suche.py` & `werkzeuge.py`:** `original()` und `weiterlesen()` liefern die angereicherten Bildfelder; `_archiv_weiterlesen()` hängt den Bildhinweis im Chat-Kontext an und gibt die Bild-Quellen über `Ergebnis.quellen` bis in die Chat-Antwort (`werkzeug_schleife.py` → `chat.py` → SSE `sources`) weiter.
- **`frontend/app.js` (`app.js?v=20261229M`):** `mergeQuellen()` behält und dedupliziert Bild-Quellen über ihre lokale `/api/cloud/thumb`-URL; `addSources()` rendert sie über `archivBildKarteBauen()` rein per DOM (`textContent`, kein `innerHTML`, strikt nur `/api/cloud/thumb?fileid=…`).
- **Tests (ausschließlich synthetisch):** `backend/tests/test_whatsapp_bildindex.py`, `frontend/tests/test_whatsapp_bildvorschau.js`.


## Schritt 3: Anlass-Vorschläge aus Bild- und Chat-Bündeln (#635)

- **`backend/app/services/whatsapp_anlass_vorschlaege.py`:** `anlass_vorschlaege_aus_chat()` öffnet den Archiv-Index und `life_archive.db` ausschließlich im Lesemodus (`mode=ro`), bündelt WhatsApp-Bilder desselben Chats innerhalb von `abstand_tage` (Standard: 1 Tag) samt Chat-Nachrichten im selben Zeitraum und liefert rein lesende Vorschläge (`nur_vorschlag=True`, `status="vorschlag"`, `bestaetigung_erforderlich=True`) mit `von`/`bis`, bestätigten `personen`, Bildbeschreibungen und lokalen Vorschau-URLs (`/api/cloud/thumb?fileid=<id>&groesse=480x480`). Bestehende Anlässe bleiben unberührt.
- **`backend/app/router/archiv_wissen.py`:** Neue Nur-Lese-Route `GET /api/archiv/wissen/anlass-vorschlaege`.
- **`backend/app/services/werkzeuge.py`:** Neues Chat-Werkzeug `whatsapp_anlass_vorschlaege`, das die Vorschläge mit ausdrücklichem „NUR VORSCHLAG“-Hinweis ausgibt und die lokalen Bild-Quellen über `vorschlaege_bild_quellen()` in die Chat-UI weiterreicht.
- **Tests (ausschließlich synthetisch):** `backend/tests/test_whatsapp_anlass_vorschlaege.py`.
