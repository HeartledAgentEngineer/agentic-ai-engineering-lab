# Changelog: Nickerchen-Zerlegung aus der Nachricht (12.11.2026)

**Sebastians Idee (am echten Tag):** „aus der Nachricht automatisch erkennen,
dass [das] Nickerchen drin war und zwei draus machen — vor und nach dem
Nickerchen. Ich versuche immer chronologisch zu erzählen."

## Was neu ist

- **Modell-Anweisung** (`alltag_struktur.baue_nachricht`): Erwähnt der Satz ein
  Nickerchen/Mittagsschlaf und erzählt davor/danach etwas, liefert das Modell
  `teile` mit **genau zwei** Einträgen (im selben Schema, ohne Zeitfelder).
- **Prüfung** (`pruefen`): beide Teile laufen durch dieselbe strenge Prüfung
  (Masken-Rückweg, Grenzen); nur wenn **beide** brauchbar sind, entsteht ein
  Zwei-Einträge-Ergebnis.
- **Route** (`POST /api/alltag/eintrag`): Die Zeiten kommen von der **echten
  Nickerchen-Sitzung** (Uhr, `letzte_nickerchen_sitzung`): Teil A endet am
  Nickerchen-Beginn, Teil B beginnt am Nickerchen-Ende (bis jetzt). Beide
  Zeiten werden als `explizite_zeit` festgeschrieben, damit der Anschluss-Lauf
  sie nicht wieder verschiebt. **Ohne Sitzung** (kein Sync) bleibt es ehrlich
  bei einem Eintrag (erster Teil, voller Originaltext).
- **App** (`alltag.js`): meldet „Zwei Einträge eingetragen — vor und nach dem
  Nickerchen."; die Rückfragen laufen wie gewohnt weiter.

## Belege

- Tests: `test_teile_im_prompt`, `test_teile_werden_zu_zwei_eintraegen`,
  `test_teile_nur_ein_gueltiger_teil_faellt_zurueck`,
  `test_router_zerlegt_am_nickerchen` (Route-Test mit echter Sitzung:
  A endet 14:33, B beginnt 15:36) — **46 passed** in den zwei Dateien;
  Node `test_alltag.js` bestanden. Cache-Bump alltag.js.
