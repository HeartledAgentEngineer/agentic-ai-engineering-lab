# YouTube-Verlauf im Agenten (29.12.2026, Issue #645)

Der Agent kann sagen, welche YouTube-Videos gesehen wurden, und dies als Grundlage für Empfehlungen nehmen.

## So kommt der Verlauf ans Handy

1. Am Handy `takeout.google.com` öffnen, nur „YouTube und YouTube Music“ wählen, darin nur den Verlauf, Format **JSON**.
2. Die ZIP-Datei in den Download-Ordner laden. Entpacken ist nicht nötig.
3. In Termux im Ordner `personal_ai_agent`:
   `python -B tools/handy/youtube_verlauf_importieren.py` (Probelauf), danach mit `--schreiben`.

Ein späterer Export hängt nur Neues an. Google kann den Export ein Jahr lang alle zwei Monate selbst erstellen. Zwischen
zwei Exporten fehlen die neuesten Videos; der Agent nennt deshalb immer den Zeitraum der Daten.

## Was gebaut wurde

- `backend/app/services/youtube_verlauf.py`: liest den Export, ohne Werbung und ohne Einträge, denen ein Titel fehlt.
- Eigene Datenbank `~/foto_sortierung/youtube_verlauf.db` statt Suchindex. Tausende kurze Videotitel würden sonst
  Gespräche aus den Treffern der Archivsuche verdrängen. Es werden keine Vektoren gerechnet.
- Werkzeug `youtube_verlauf` für Chat und Sprache: Stichwort, Zeitraum oder die häufigsten Kanäle. Nur lesend.
- Der Import gibt nur Zahlen aus und verändert den Export nicht. Der Agent legt nichts als Erinnerung ab.
- „Gesehen“ heißt nicht „gemocht“: Dieser Hinweis steht in jeder Antwort des Werkzeugs.

**Bibliotheks-Check:** Die Data Portability API von Google verlangt für den Verlauf eine Freigabe durch Google, deshalb der
Export. Zum Lesen genügen `zipfile`, `json` und `sqlite3` aus Python.

**Nachweis:** Tests mit erfundenen Daten. Das Chatmodell wählte bei 28 von 28 erfundenen Fragen das richtige Werkzeug. Mit einem echten Export und am Gerät ist es noch nicht erprobt.
