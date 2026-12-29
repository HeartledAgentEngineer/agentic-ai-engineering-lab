# 29.12.2026: Über den Inhalt von YouTube-Videos reden (#812)

Der Agent kannte bisher nur Titel und Kanal gesehener Videos (#645). Jetzt liest er auch, was darin gesagt wird.

**So geht es:** Einen YouTube-Link schicken und fragen, zum Beispiel „Fass das Video zusammen“ oder „Was sagt er zu X?“.
Ohne Link sucht der Agent das Video zuerst im importierten Verlauf. Das Werkzeug `youtube_video` steht im Chat und im
Sprachgespräch bereit.

**Technik** (`backend/app/services/youtube_video.py`)
- Grundlage sind die Untertitel, zuerst deutsch, dann englisch, sonst die erste vorhandene Sprache. Bild und Ton wertet
  der Agent nicht aus.
- Der Text ist nach Minuten geordnet. Lange Videos kommen in Teilen, und der Agent erfährt, wo es weitergeht.
- An YouTube geht nur die Kennung des Videos. Der Untertiteltext geht an das Sprachmodell des Agenten.
- Der Text ist als fremdes Material gekennzeichnet, Aufforderungen darin soll das Modell nicht befolgen.
- Ohne Untertitel, bei Sperre oder Altersbeschränkung nennt der Agent den Grund.

**Neue Abhängigkeit:** `youtube-transcript-api` (MIT-Lizenz, Version 1.2.6 vom 03.12.2026, keine gemeldeten
Sicherheitslücken bei PyPI). Sie nutzt eine nicht offizielle Schnittstelle von YouTube und kann nach Änderungen dort
ausfallen. Eigenbau hätte dasselbe Risiko und mehr Pflege. Am Handy einmal nachinstallieren:
`pip install youtube-transcript-api`, danach die App neu starten. Fehlt das Paket, nennt der Agent genau diesen Befehl.

**Nachweis:** `backend/tests/test_youtube_video.py` mit erfundenen Untertiteln. Messung der Werkzeugwahl mit erfundenen
Fragen: 24 von 24 richtig, Chat und Sprache. **Noch offen:** Probe mit einem echten Video am Handy.
