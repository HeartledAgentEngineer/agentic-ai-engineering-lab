# Changelog: Sonos „Boxen suchen" + Doppel-Sheet-Fix (12.11.2026, 02:55)

## „Boxen suchen" — die Box-Adressen finden sich jetzt selbst

Bisher musste man die Sonos-Adressen von Hand eintragen (nirgends hinterlegt).
Jetzt gibt es im Sonos-Bereich den Knopf **„📡 Boxen suchen"**:

- `POST /api/sonos/suchen` → `services/sonos_drop.boxen_suchen()` — eine
  **SSDP-Suche** (M-SEARCH an 239.255.255.250:1900, ~3 s) findet die Sonos-Boxen
  im WLAN. Es wird **nichts geschaltet und nichts gespeichert** — die gefundenen
  Adressen landen als **Vorschlag** im Boxen-Feld; gespeichert wird erst über
  „Einstellungen speichern" (bewusster Schritt).
- Antworten werden gefiltert: nur echte Sonos-Geräte (`ZonePlayer`-Typ) zählen —
  Fernseher, Drucker und NAS im selben Netz fallen raus; doppelte Antworten
  derselben Box werden zu einer Adresse zusammengefasst.
- Fehler (kein Netz, kein WLAN) kommen als **deutscher Klartext**, nie als
  Absturz; „Keine Boxen gefunden — Handy und Boxen im selben WLAN?" ist ehrlich.

**Der Live-Suchlauf passiert auf deinen Tipp am Handy** (nichts läuft ungefragt);
die Funktion selbst ist synthetisch grün getestet.

## Doppel-Sheet-Fix (wichtiger Fund)

Beim Bauen des Knopfs entdeckt: Das komplette **Sonos-Blatt stand doppelt** in
`index.html` (doppelte Kennungen — beim Schema-Einfügen zweimal eingefügt, von
keinem Test bemerkt). Die zweite Fassung ist entfernt; `test_sonos.js` prüft
jetzt für jede Sonos-Kennung **genau ein Vorkommen** (Lehre aus dem Fund).

## Belege

- `backend/tests/test_sonos_suchen.py` (neu): SSDP-Nachricht, Antwort-Auswertung
  (Duplikate, Fremdgeräte, kaputte Einträge), ehrliche Fehlermeldungen,
  Route mit Attrappe — zusammen mit den bestehenden Sonos-Tests **33 passed**.
- `frontend/tests/test_sonos.js`: Such-Knopf, Modul-Aufruf, Einmaligkeit aller
  Kennungen — alles grün; `test_tab_leiste.js` grün; `node --check` sauber.
