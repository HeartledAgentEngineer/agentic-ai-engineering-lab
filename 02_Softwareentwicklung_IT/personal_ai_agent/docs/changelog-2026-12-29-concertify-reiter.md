# 29.12.2026: Concertify am Handy wie in der Browser-App (#798)

**Anlass:** Die Ansicht aus #774 ließ sich nicht scrollen, und die drei Reiter der Browser-App fehlten.

**Ursache beim Scrollen:** Der Inhalt (`.sonos-body`) steckt in einem Blatt mit fester Höhe, durfte aber weder kleiner
werden noch selbst scrollen. Alles unterhalb des Bildschirms war unerreichbar. Die Regel gilt jetzt auch für Sonos.

**Neu**
- Drei Reiter in derselben Reihenfolge und mit denselben Namen wie in der Browser-App. Ein Test vergleicht sie mit
  `concertify/templates/index.html`.
  - **Setlist-Mix:** Termine, Bands und Setlists mit Suche (bisherige Ansicht).
  - **Konzert-Playlist:** ein Konzert wählen, Lieder in der Reihenfolge des Abends (Support, dann Headliner).
  - **Meine Playlists:** mit Concertify erstellte Playlists mit Liedern und Knopf „In Spotify öffnen“
    (`spotify:`-Link direkt in die App, keine fremde Webadresse in der Oberfläche).
- Dunkle Karten und Grün wie in der Browser-App.
- `tools/handy/concertify_aufs_handy.py` nimmt die erstellten Playlists mit. Titel-Kennungen, Kontoname und Zugangsdaten
  bleiben am PC.

**Nicht enthalten:** Am Handy läuft kein Concertify-Server. Die Ansicht zeigt eine Kopie der Daten vom PC. Konzerte suchen,
Setlists neu laden, Playlists anlegen und die Anmeldung bei Spotify gehen am Handy noch nicht (#68).

**Nachweis:** Chromium mit 400 × 800 Punkten und erfundenen Konzerten: Alle drei Reiter scrollen bis zum Ende, kein
Querscrollen, die Reiter bleiben stehen. Tests: `backend/tests/test_concertify.py`, `frontend/tests/test_concertify.js`.
