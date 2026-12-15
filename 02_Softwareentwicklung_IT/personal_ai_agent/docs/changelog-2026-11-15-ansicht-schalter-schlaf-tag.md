# Übergeordneter Tag/Woche-Umschalter + Schlaf tagesweise mit Grafik (15.11.2026)

Sebastian: „Die Umschalttaste für Woche, Tag ist in dem Fall noch nicht sichtbar.
Und Schlaf ist immer noch verschiedene Nächte hintereinander, nicht tagweise,
aufgedröselt und ohne Grafik." (+ vorher: „einmal übergeordnet für alle Reiter
reicht")

## Was neu ist

- **EIN übergeordneter Umschalter [Tag | Woche]** oben im Alltag (unter den
  Unterreitern) — er gilt für **alle drei Reiter** auf einmal:
  - **Normal:** Tag = Tagesablauf; Woche = die Wochenliste (Schnitt,
    Erkenntnisse) — der jeweils andere Teil ist ausgeblendet.
  - **Mahlzeiten:** Tag = Mahlzeiten des Tages (◀ Heute ▶, ＋ Eintragen);
    Woche = die Auswertung (Wiederholungen, „Was ich gegessen habe", Kalorien).
  - **Schlaf:** Tag = die Nacht des Tages; Woche = die Nächte-Liste.
- **Schlaf tagesweise, aufgedröselt, mit Grafik:** ◀ **Heute** ▶ — je Tag die
  Schlafblöcke (Nächte UND Nickerchen) als Karte: Beschreibung in einem Satz,
  die **Schlaf-Grafik** (dieselbe wie im Tagesablauf) und darunter die
  **aufgedröselten Phasen** („23:37–00:12 · leicht", „00:12–01:30 · tief", …).

## Technik

- `frontend/index.html`: Umschalter `#alltag-ansicht-tag/-woche`;
  Ids ergänzt (`#alltag-tag`, `#essen-auswertung`); Schlaf-Panel in
  `#alltag-schlaf-tag` (Tagesnacht + Grafik) und `#alltag-schlaf-woche`
  (Nächte-Liste) geteilt.
- `frontend/alltag.js`: `ansichtZeigen(a)` schaltet die sechs Teile und lädt
  den sichtbaren Bereich nach; `schlafTagZeichnen()` nutzt `/api/alltag/tag`
  (dieselben Blöcke wie der Tagesablauf — eine Quelle) und baut Karte +
  `alltagSchlafGrafik(b)` + Phasenliste; `schlafTagWechseln()` blättert.
  Die Wochenzeichnung blendet sich außerhalb des Woche-Modus selbst aus.
  Cache-Bumps `alltag.js?v=20261113G`, `style.css?v=20261113D`.
- `frontend/style.css`: `.alltag-ansicht*`, `.alltag-schlaf-karte`,
  `.alltag-schlaf-phasen`.

## Tests

- `frontend/tests/test_alltag_unterreiter.js`: +11 Prüfungen (Abschnitte 4+5) —
  Umschalter in der Seite, `ansichtZeigen` schaltet alle Teile, Woche nur im
  Woche-Modus, Verdrahtung; Schlaf-Tagesleiste, Route, Grafik-Einbau,
  aufgedröselte Phasen, ehrlicher leerer Zustand, Schlaf-Woche bleibt.
- `backend/tests/test_frontend_node.py`: **85 passed** (alle Node-Tests).
