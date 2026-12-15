# Changelog 19.11.2026 — Bilder-Übersicht der Anlassgruppe (S2)

**Aus Sebastians Zielbild:** „neue Ebene Übersichtsansicht (Urlaub z. B.): alle
Bilder aller Unteranlässe sichtbar, Zoom in Kategorie möglich …"

## Was gebaut ist

In der aufgeklappten Anlassgruppe gibt es jetzt **„📷 Bilder aller Unteranlässe
zeigen"**:

- **Alle Bilder aller Unteranlässe** erscheinen in einem Raster — geladen
  chronologisch je Unteranlass (dieselbe Reihenfolge wie die Karte), lazy über
  die vorhandene Kachel-Warteschlange (kein Überlasten).
- **Zoom in die Kategorie:** Ein Tipp auf ein Bild öffnet **den Unteranlass
  dieses Bildes** (seine Bilder, Notizen und Geschichten — wie vorher einzeln
  ansehbar).
- **Ehrlicher Deckel:** höchstens 200 Bilder auf einmal; steht „Erste N Bilder
  — weitere siehe in den Unteranlässen", ist genau das gemeint.
- Knopf schaltet um („Bilder ausblenden"), das Raster bleibt in der Karte.

## Tests (belegt)

`frontend/tests/test_anlassgruppen.js` +6 Prüfungen (Knopf, Laden je
Unteranlass, Kategorie-Zoom, Deckel mit Hinweis, Lazy-Kacheln, Raster-CSS);
`pytest tests/test_frontend_node.py -q` → **88 passed**.
Cache-Bumps `erzaehlen.js?v=20261119B`, `style.css?v=20261119C`.

## Offen (Plan)

- **S3:** Anlassgeschichte der Gruppe (nur auf ausdrücklichen Tipp).
- **S4:** Handy-Abnahme durch Sebastian (Zeile, Übersicht, Zoom, Notizen).
