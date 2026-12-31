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

**Noch nicht dabei:** Playlists ändern, automatischer Abgleich (Issue #68).

## Schritt 2: Orbi beantwortet Fragen dazu (29.12.2026, Issue #785)

Das neue Werkzeug `meine_konzerte` gilt für Chat und Sprache und liest nur. Beispiele: „Wann ist mein nächstes
Konzert?“, „Welche Bands spielen auf meinem Festival?“, „Was wird Band X auf meinem Konzert spielen?“.

- Filter nach Band, Ort, Stadt oder Festival, kommende oder vergangene Termine, auf Wunsch mit Setlist.
- Die Antwort nennt immer den Stand der Daten. Fehlen sie am Handy, sagt Orbi, wie sie dorthin kommen.
- `setlist_kuenstler` sucht weiter im Netz bei Setlist.fm und verweist für eigene Konzerte auf das neue Werkzeug.

**Messung mit dem Chatmodell**, nur erfundene Fragen, Chat und Sprache, je zwei Läufe: 52 von 52 Fragen gingen allein an
das richtige Werkzeug. Darunter sind 16 Fragen nach früherer Agentenarbeit und 12 nach dem jetzigen Stand, die Trennung
aus Issue #760 hält also auch mit dem neuen Sprachtext aus Issue #781.

## PC-Kopie prüfen (#68)

Der PC bleibt die Quelle. Nach dem Export und der Übertragung mit dem bestehenden Werkzeug
„concertify_aufs_handy.py“ in einem beliebigen Concertify-Reiter „Neu laden“ wählen.
Das angezeigte Datum stammt aus dem PC-Bestand, nicht vom Zeitpunkt des Ladens.
Der Knopf liest die lokale Kopie erneut. Er startet keine Übertragung und schreibt nichts zurück.
Bei einem Verbindungsfehler bleibt die bisherige Ansicht mit einem Warnhinweis erhalten.
