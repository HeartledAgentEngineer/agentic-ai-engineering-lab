# Changelog: Vorschau-Fix + Mahlzeiten-Matrix + Korrigieren-Weg (12.11.2026, Abend)

**Sebastians Rückmeldungen direkt nach dem ersten Deploy:** „wo ist die normale
Alltagsansicht?", „schließen und × funktionieren dort nicht", „Mahlzeiten bitte
tageweise nebeneinander im Bericht … direkte Aufnahmen raus", „von der
Berichtsansicht Korrekturen nachträgen wäre super".

## 1. Bericht-Vorschau zeigte ein leeres Blatt — gefixt

Dem iframe fehlte die Höhe (dieselbe Flex-Falle wie beim Alltag-Blatt):
`flex: 1 1 0` + `min-height: 0`. Zusätzlich liegen Kopf- und Fußzeile der
Vorschau jetzt per `z-index` über dem iframe — dadurch sind **„✕", „Schließen"
und „🖨 Als PDF speichern" zuverlässig erreichbar** (vorher deckte das
höhenlose iframe sie ab).

## 2. „✏️ Im Alltag korrigieren" in der Vorschau (neu)

Neuer Knopf in der Vorschau-Fußzeile: schließt den Bericht und erinnert daran,
dass jeder Eintrag im Alltag über „Ändern" direkt korrigierbar ist.

## 3. Mahlzeiten im Bericht: Tage NEBENEINANDER

Die Mahlzeiten-Tabelle ist jetzt eine Wochen-Matrix: **je Tag eine Spalte**
(mit Wochentag + Datum) und darunter die Mahlzeiten des Tages (Zeit · Was).
Leere Tage stehen als „–" — so sieht man Lücken sofort.

## 4. „Direkte Aufnahmen" raus

Der Anhang mit den Originalworten wird **nicht mehr erzeugt** (Aufruf und
Funktion entfernt) — der Bericht zeigt nur die aufbereiteten Tabellen.

## 5. Test an Sebastians Nickerchen-Regel angepasst

`test_offen_nennt_den_beginn_nach_einer_uhr_sitzung` baut die Sitzung jetzt als
echte Nacht (kein Nickerchen); **neu:** `test_offen_ignoriert_ein_nickerchen_als_beginn`
— der Eintrag-Beginn bleibt das Ende des letzten Eintrags, wenn dazwischen nur
ein Nickerchen lag (Sebastians Regel vom 12.11.).

## Belege

- Backend: 152 passed (`test_alltag_router_s5`, `test_alltag_export`,
  `test_alltag_schlafbloecke_anschluss`, `test_alltag_struktur`,
  `test_frontend_node`) — frisch ausgeführt.
- Node direkt: `test_alltag_bericht_druck.js`, `test_alltag_mahlzeiten.js`,
  `test_datenstand.js`, `test_alltag_body_scroll.js`,
  `test_tastatur_und_textauswahl.js` (36 Prüfungen) — alle grün.
- Cache-Bump `style.css?v=20261109E`.
