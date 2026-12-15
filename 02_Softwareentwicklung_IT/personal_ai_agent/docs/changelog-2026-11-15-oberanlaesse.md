# Changelog 15.11.2026 — Oberanlässe: Anlässe zusammenlegen (B3)

**Auslöser (Sebastian, 15.11. abends):** „Ich hatte versucht, dass die Anlässe
zusammengelegt werden können und quasi in einem Anlass verschiedene
Unteranlässe gemacht werden können und ich einen Anlass in einen anderen
Anlass hinzufügen kann. Zum Beispiel Mallorca Urlaub 2003."

## Was gebaut ist

In der Anlass-Liste (Ebene „liste", Erzählen-Modul) steht jetzt ganz oben
**„🧩 Anlässe zu einem Oberanlass zusammenlegen"**:

1. **Zusammenlegen:** Antippen startet den Auswahl-Modus — Anlässe antippen
   (sie werden markiert), unten einen Namen eingeben („Mallorca Urlaub 2003")
   und ✓ Zusammenlegen. Die Anlässe erscheinen danach als **Unteranlässe**
   dieses Oberanlasses.
2. **Aufklappbar:** Jeder Oberanlass ist eine Karte mit Titel und Anzahl
   („N Unteranlässe"); ▸ klappt die Unteranlässe auf. Jeder Unteranlass lässt
   sich öffnen (↗) oder aus dem Oberanlass nehmen (✕ — bleibt als eigener
   Anlass erhalten; der letzte bleibt bewusst drin).
3. **Ein Anlass in einen anderen:** In der aufgeklappten Karte **„＋ Anlässe
   hinzufügen"** — auswählen, „↳ Hinzufügen" hängt sie an den bestehenden
   Oberanlass an (ohne Doppelte). Auch von der Kopfzeile aus: die Auswahl
   umleiten (im Auswahl-Modus öffnet ein Tipp nicht den Anlass, sondern wählt).

**Technik:** Backend unverändert (Schritt 1 war fertig: `anlassgruppen.py`,
GET/POST `/api/erzaehlen/anlassgruppen`, append-only). Neu ist die Oberfläche
in `erzaehlen.js` (alles createElement, kein innerHTML) + Bausteine in
`index.html` + CSS. Ehrliche Meldungen über den Listen-Hinweis; Fehler beim
Speichern werden angezeigt, nichts wird still verworfen.
Cache-Bumps: `erzaehlen.js?v=20261116D`, `style.css?v=20261116C`.

## Tests (belegt)

- `frontend/tests/test_anlassgruppen.js` neu (13 Prüfungen: Sektion vor der
  Liste, Routen GET/POST, Klick-Umleitung, Zusammenlegen, Hinzufügen ohne
  Doppelte, letzter Unteranlass bleibt, Aufklappen, kein innerHTML im Block).
- `pytest tests/test_frontend_node.py tests/test_anlassgruppen.py -q` →
  **97 passed**.

## Offen aus dem Plan (B4/B5, ehrlich)

- **B4:** Tages-Ansicht mit Bildern + Erinnerungsfeld je Ebene.
- **B5:** Rückweg (eigene Gruppen zum PC) + Handy-Abnahme durch Sebastian.
- Oberanlässe auflösen/zusammenlegen (zwei Gruppen vereinigen) — heute bewusst
  nicht dabei; sag Bescheid, ob du das brauchst.
