# Changelog 15.11.2026 — Unteranlass verschieben (B5, Gruppen-Ebene)

Aus dem Plan vom 12.11. („Verschieben-Button") — hier für die Oberanlass-Ebene,
verlustfrei und sofort nutzbar:

- Jeder Unteranlass in einer aufgeklappten Karte hat jetzt **↪** — wählen, in
  welchen **anderen Oberanlass** er verschoben wird, dann „↪ Verschieben".
- Gespeichert werden **zwei neue Fassungen** über dieselbe append-only Route:
  erst der Ziel-Oberanlass (mit dem Anlass), dann der Quell-Oberanlass (ohne
  ihn). Die bisherigen Fassungen bleiben in der Datei.
- Der **letzte Unteranlass bleibt drin** (sonst wäre der Oberanlass leer);
  scheitert der zweite Schritt, sagt die App es ehrlich („im Ziel ergänzt, aus
  … aber noch nicht entfernt — bitte noch einmal verschieben").

**Tests:** `frontend/tests/test_anlassgruppen.js` +5 Prüfungen (Knopf,
Ziel-Auswahl, Ziel-vor-Quelle-Reihenfolge, letzter bleibt, ehrlicher Hinweis);
`pytest tests/test_frontend_node.py tests/test_anlassgruppen.py -q` →
**99 passed**. Cache-Bumps `erzaehlen.js?v=20261116F`, `style.css?v=20261116E`.

**Nicht dabei (bewusste Grenze, echte Daten):** das Verschieben einzelner
**Fotos** aus einem Unteranlass in einen anderen Anlass. Das ändert die echten
Bild-Zuordnungen und braucht einen eigenen, abgesicherten Weg mit Sebastians
Feldtest — Vorschlag liegt bereit, sobald er es braucht.
