# Changelog: Nickerchen verschieben die Startzeit nicht mehr (12.11.2026)

**Sebastian (am echten Tag):** „der letzte Eintrag soll ab 11:01, nicht ab
15:36" — sein Musik-Eintrag endete 11:01, das Nickerchen lag 14:33–15:36, und
der nächste Eintrag (Portfolio) hatte durch die bisherige Regel seinen Start
erst am Nickerchen-Ende bekommen. Sein Bild: Der Eintrag läuft **ab 11:01**
über den Tag, das Nickerchen liegt sichtbar **darin** (als eigene Sitzung).

## Regelwechsel (`alltag_rechnen.anschluss_vor`)

- **Nur die Nacht** (`schlafnacht`, die nicht `ist_nickerchen` ist) grenzt den
  Tagesbeginn ab — ein **Nickerchen verschiebt den Start des nächsten Eintrags
  nicht mehr**.
- Test umgestellt (`test_anschluss_nach_nickerchen`: ohne Eintrag davor gibt es
  keinen Anschluss) + sein Fall als neuer Test
  (`test_anschluss_hinter_dem_nickerchen_bleibt_am_eintrag`: von = 11:01).
- **79 passed** (Anschluss, Rechnen, Speicher, Export).

## Wirkung

Der bestehende Eintrag wird durch `POST /api/alltag/startzeiten-anschliessen`
rückwirkend auf 11:01 gezogen (append-only, Backup + Manifest wie gehabt).
