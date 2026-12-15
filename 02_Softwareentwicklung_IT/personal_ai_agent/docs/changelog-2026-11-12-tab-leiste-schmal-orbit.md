# Changelog: Tab-Leiste aufgeräumt + schmale Ansicht (12.11.2026)

**Sebastians Bitten (Screenshot der Leiste):** „das ist so ein doppelter Reiter
… in der Mobilvariante, wenn der Platz nicht ausreicht, nur die Symbole zeigen
… das Programmier-Dings rausnehmen, weil Programmieren können wir in Orbit
reinschieben. Dann ganz oben noch Einstellungen und neu laden."

## Was sich ändert

- **Doppelter Sonos-Reiter weg:** `#tab-btn-sonos` stand zweimal identisch in
  der Leiste — jetzt genau einmal.
- **Schmale Schirme (≤ 640 px): nur Symbole.** Jeder Tab-Button trägt jetzt
  Icon und Text in eigenen Spans (`.tab-icon` / `.tab-text`); die Media-Query
  in `style.css` blendet die Beschriftung aus. Kein horizontales Scrollen mehr
  nötig. Cache-Bump `style.css?v=20261109F`.
- **Programmier-Chat nach Orbit:** Der `</>`-Umschalter (`#codechat-btn`)
  ist aus der Kopfzeile entfernt und liegt jetzt in der Orbit-Leitwarte („🪐
  Orbit") als „Programmier-Chat öffnen". Die Logik (`chatWechseln`, Zustands-
  Optik) blieb unverändert — nur der Platz ist neu. In der Kopfzeile bleiben
  die Einstellungen (⚙) und „Stand holen / neu laden" (🔄).

## Belege

- `test_tab_leiste.js`: Sonos genau einmal, `codechat-btn` hinter
  `orbit-sheet` im DOM, Media-Query-Regel vorhanden — alle Prüfungen
  bestanden; `test_frontend_node.py` 82 passed; `test_datenstand`,
  `test_vollbild_schalter`, `test_alltag`, `test_alltag_mahlzeiten` grün.
