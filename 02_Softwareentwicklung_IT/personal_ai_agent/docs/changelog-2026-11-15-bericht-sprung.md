# Aus dem Bericht direkt zum Datensatz (15.11.2026, S4)

Sebastian: „ist es jetzt auch schon möglich, in der Berichtsansicht Korrekturen
an den dahinterliegenden Datensätzen zu machen?"

## Was neu ist

Der Bericht hat jetzt **klickbare Stellen** — ein Tipp darauf schließt die
Vorschau und springt an genau die Stelle, an der man ändert:

| Stelle im Bericht | Sprungziel |
|---|---|
| **Zeile in „Tage im Überblick"** (z. B. „Sa, 14.11.") | Tagesablauf dieses Tages (jeder Eintrag mit „Ändern"/„Löschen") |
| **Tagesspalte in der Mahlzeiten-Tabelle** | Mahlzeiten-Reiter dieses Tages (✏️ 🎙 🗑) |
| **Überschrift „Uhr-Sitzungen der Nacht"** | Schlaf-Reiter dieses Tages (Grafik + aufgedröselte Phasen) |
| **Tages-Überschrift einer Tages-Sektion** | dasselbe wie die Auswertungs-Zeile |

Geändert wird immer über die schon vorhandenen Wege (append-only: neue Fassung,
nichts überschrieben) — die Berichte lesen dieselben Daten, die Änderung ist
sofort im nächsten Bericht.

## Der wichtige Kniff: Der Bericht bleibt ohne Skript

Die Projektregel „kein Skript im Bericht" gilt weiter (der Bericht geht als
HTML in die pCloud und als PDF in den Druck). Deshalb steht im Bericht nur
**unsichtbares Beiwerk**: `data-sprung="tag:/essen:/schlaf:<JJJJ-MM-TT>"` an den
Stellen plus zwei CSS-Zeilen (Zeiger/Unterstreichung beim Berühren).

**Die Vorschau in der App** hängt beim Laden einen Klick-Handler an das Dokument
(`bericht-vorschau-rahmen.contentDocument`, same-origin) und ruft
`sprungAusfuehren(...)`. Das Ziel wird streng geprüft
(`^(tag|essen|schlaf):\d{4}-\d{2}-\d{2}$`, keine Zukunft) — der Bericht selbst
bleibt technisch harmlos, auch in der Cloud und auf Papier.

## Technik

- `backend/app/services/alltag_export.py`: `data-sprung` an Auswertungs-Zeilen,
  Tages-`<h2>`, Nacht-`<h3>` und Mahlzeiten-`<td>`; `.sprung`-CSS. Kein
  `<script>` (der Test `test_keine_externen_assets_und_kein_script` bewacht das
  weiterhin und ist grün).
- `frontend/alltag.js`: `berichtVorschauZeigen` injiziert den Handler,
  `sprungAusfuehren` prüft und springt (Normal/Mahlzeiten/Schlaf + Tagesansicht).
  Cache-Bump `alltag.js?v=20261113I`.
- `backend/tests/test_alltag_export.py`: +2 (Sprung-Marker vorhanden;
  alle `data-sprung`-Werte im Whitelist-Format) — 14 passed.
- `frontend/tests/test_alltag_unterreiter.js`: Abschnitt 7 neu (8 Prüfungen).
- **Volle Läufe: 99 passed** (Export + alle Node-Tests).

## Offen (ehrlich)

- **„Quelle anpassbar"** aus Sebastians Wunsch ist damit noch nicht abgedeckt —
  im Bericht ist derzeit keine Quellen-Angabe je Zeile sichtbar; dafür braucht es
  eine klare Ansage, welche Quelle gemeint ist (z. B. Uhr vs. selbst eingetragen).
- Die Bearbeitung geschieht bewusst **an der Stelle im Alltag** (nicht als
  Freitext im PDF) — so bleiben die Daten in ihrer einen Quelle.
