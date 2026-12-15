# Alltagsprotokoll: Startzeiten automatisch und rückwirkend auf Vorgänger-Ende bzw. Aufwachzeit setzen

**Datum:** 2026-11-07  
**Plan:** `.hermes/plans/2026-11-07_alltag-startzeiten-rueckwirkend.md` (Fassung 3)  
**Komponenten:** `backend/app/services/alltag_speicher.py`, `backend/app/services/alltag_rechnen.py`, `backend/app/services/alltag_struktur.py`, `backend/app/router/alltag.py`

---

## 1. Übersicht & Motivation

Bisher setzte das Alltagsprotokoll bei neuen Stunden-Einträgen ohne ausdrückliche Zeitangabe pauschal das Zeitfenster auf eine Stunde vor Erfassungszeit (`jetzt - 1h`). Dadurch entstanden bei zeitlich versetzten Einträgen unschöne Lücken.

Gemäß Nutzer-Soll schließen Alltagseinträge nun lückenlos an:
1. **Erster Eintrag am Kalendertag:** Die Startzeit (`von`) wird automatisch rückwirkend auf die Aufwachzeit dieses Tages gesetzt (Schlafende aus `schlafnacht` bzw. `schlaf`-Ereignis `aufwachen`; Nickerchen tagsüber werden ignoriert).
2. **Folgeeinträge am selben Kalendertag:** Die Startzeit (`von`) wird automatisch auf die Endzeit (`bis`) des letzten vorigen gültigen `stunde`-Eintrags desselben Kalendertags gesetzt.
3. **Vorrang expliziter Zeiten:** Nennt der Satz eine ausdrückliche Uhrzeit (z. B. „von 12 bis 14 Uhr“) oder eine relative Dauer (z. B. „letzte Stunde“, „vor 2 Stunden“, „für 6 Stunden nachtragen“), bleibt dieser explizite Zeitraum erhalten und wird mit `"explizite_zeit": True` gekennzeichnet.
4. **Automatisch und rückwirkend für Bestandsdaten:** Sämtliche bestehenden `stunde`-Einträge im Speicher werden chronologisch geordnet und rückwirkend lückenlos angeschlossen (append-only via `ersetzt`).

---

## 2. Technische Details & Architektur

### Deadlock-freie Synchronisation & zentrale Nickerchen-Schwelle
- **`alltag_speicher._SPERRE`**: Umgestellt auf `threading.RLock()` (wiedereintrittsfähig).
- **Entkopplung**: `eintrag_anhaengen` und `schlafnaechte_uebernehmen` rufen `startzeiten_rueckwirkend_anschliessen()` erst nach dem Verlassen ihres eigenen Sperrblocks auf. Bei `eintrag_anhaengen` wird die Ersetzungskette geprüft und die aktualisierte Fassung des Eintrags zurückgegeben.
- **Einzige Quelle für Nickerchen**:
  - `NICKERCHEN_MAX_MIN = 180` und `NICKERCHEN_STUNDEN = range(9, 20)` sowie die Hilfsfunktion `ist_nickerchen(beginn, ende) -> bool` sind zentral in `alltag_speicher.py` definiert.
  - `alltag_rechnen.py` importiert diese Schwellen und Hilfsfunktionen sauber ohne Duplikat und ohne Kreisimport.

### Revisionssicherheit & Rückholbarkeit bei Bestandsdaten
- **Altdaten-Behandlung:** Frühere Einträge ohne das neue Feld `explizite_zeit` gelten absprachegemäß als automatisch anzuschließende Einträge.
- **Append-only & Reversibilität:** Es werden keine Zeilen gelöscht oder überschrieben; Anpassungen erfolgen stets über eine neue Zeile mit `ersetzt=<alt_id>`.
- **Backup & Manifest:** Vor der ersten rückwirkenden Schreiboperation wird automatisch eine Kopie `eintraege.vor_startzeiten_anschluss.jsonl` angelegt sowie jeder Lauf in `manifest_startzeiten.json` (mit Zeitstempel, Pfad und Liste geänderter IDs und Zeiträume) protokolliert.
- **Idempotenz:** Mehrfache Aufrufe von `startzeiten_rueckwirkend_anschliessen()` erkennen bereits korrekte Startzeiten und führen keine weiteren Schreiboperationen durch (`angepasst: 0`).

### Router & Endpunkte
- `POST /api/alltag/eintrag`: Bestimmt zu `jetzt` die passende Anschluss-Startzeit via `alltag_speicher.startzeit_anschluss_fuer_zeitpunkt(jetzt)` und übergibt diese an `strukturieren` bzw. den Rückfallweg `nur_originalworte`.
- `POST /api/alltag/startzeiten-anschliessen`: Neuer Endpunkt zum expliziten Auslösen der rückwirkenden Anpassung.

---

## 3. Verifikation & Tests

- `backend/tests/test_alltag_struktur.py`:
  - `test_relativ_stunden_erkennung`: Erkennt Ziffern und Zahlwörter (1..24) in relativen Mustern („letzte Stunde“, „vor 2 Stunden“, „für 6 Stunden nachtragen“).
  - `test_explizite_uhrzeit_und_relative_stunden_haben_vorrang`: Explizite Zeiten setzen `explizite_zeit=True` und übersteuern den Anschluss.
  - `test_anschluss_von_wird_fuer_struktur_und_originalworte_genutzt`: Parität zwischen Modellweg und `nur_originalworte`.
- `backend/tests/test_alltag_speicher.py`:
  - `test_aufwachzeit_fuer_tag`: Identifiziert Schlafnacht-Ende und `aufwachen`-Ereignis, ignoriert Nickerchen tagsüber.
  - `test_startzeit_anschluss_fuer_zeitpunkt`: Erster Eintrag -> Aufwachzeit, Folgeeintrag -> Vorgänger-Ende.
  - `test_startzeiten_rueckwirkend_anschliessen_und_backup`: Prüft rückwirkenden Anschluss, Backup- und Manifest-Erstellung sowie Idempotenz.
  - `test_nachtraegliche_schlafnacht_passt_ersten_eintrag_an`: Nachträgliches Eintreffen von Schlafnächten der Uhr aktualisiert den ersten Eintrag automatisch und deadlock-frei.
- `backend/tests/test_alltag_router_eintrag.py`:
  - `test_router_eintrag_schliesst_an_aufwachzeit_und_vorgaenger_an`: Integrationstest über FastAPI TestClient.
  - `test_router_rueckfall_schliesst_auch_an_vorgaenger_an`: Lückenloser Anschluss auch im Modell-Rückfallweg ohne Schlüssel.
  - `test_router_startzeiten_anschliessen_endpunkt`: Endpunkttest.
