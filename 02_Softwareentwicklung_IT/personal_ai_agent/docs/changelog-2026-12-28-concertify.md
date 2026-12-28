# Concertify im Personal AI Agent, Schritt 1: Konzerte ansehen (28.12.2026, Issue #774)

Erster Teil der Zusammenführung aus Issue #68. Im Seitenmenü gibt es den Bereich **Concertify**.

**Was er zeigt**

- Kommende Termine mit Ort und Vorprogramm, darunter eingeklappt die vergangenen. Festivaltage stehen als ein Eintrag.
- Je Band die Setlist: Zugaben, bei wie vielen der ausgewerteten Konzerte ein Lied lief und welche Titel nur beliebt
  sind, also nicht aus einer Setlist stammen.
- Eine Suche nach Band, Ort oder Festival. Per Sprache öffnet „Zeig mir meine Konzerte“ den Bereich.

**Woher die Daten kommen**

Concertify am PC bleibt die Quelle und unverändert. `tools/handy/concertify_aufs_handy.py --senden` liest dessen Datei,
lässt Spotify-Kennungen, Kontoname und Playlists weg und legt den Rest in den Download-Ordner am Handy. Beim nächsten
Start übernimmt die App ihn nach `~/foto_sortierung/concertify.json`. Die Datei kommt nie ins Repo. Das Datum des
Stands steht oben im Bereich, neue Konzerte erscheinen erst nach erneutem Senden.

**Schnittstelle:** `GET /api/concertify/konzerte`, nur lesend.

**Rückweg:** Die Übernahme legt vor dem Ersetzen eine Sicherung der alten Datei an.

**Noch nicht dabei:** Fragen an Orbi zu den Konzerten, Playlists ändern, automatischer Abgleich (Issue #68).
