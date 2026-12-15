# Änderungsprotokoll: Schlafblöcke und einheitliche Anschlussregel

**Datum:** 2026-11-07  
**Thema:** `personal-ai-agent-alltag-schlaf`  
**Beteiligte:** Sebastian (Auftrag), Antigravity (Claude Opus 5.5, Master/Thinker), Hermes (deepseek-v4.1-flash, Prüfer), Gemini 3.8 Flash (Worker)  
**Freigabe:** Runde 3 (`.hermes/pruefkreis/personal-ai-agent-alltag-schlaf.md`) mit URTEIL: FREI  

---

## 1. Übersicht

1. **Einheitliche Anschlussregel für Startzeiten (Teil A):**
   - Kalendertagsbegrenzung und Nickerchenfilter wurden abgelöst.
   - Neue reine Funktion `alltag_rechnen.anschluss_vor(eintraege, zeitpunkt, ohne_id=None)`: ermittelt den spätesten Zeitpunkt im 24h-Fenster (`<= zeitpunkt` und `>= zeitpunkt - 24h`) über `stunde`-Ende (Fallback `von`), `schlafnacht`-Ende (inkl. Nickerchen und über Mitternacht) und Schlaf-Ereignisse (`aufwachen`, `wach_liegen`).
   - `startzeit_anschluss_fuer_zeitpunkt` und `startzeiten_rueckwirkend_anschliessen` nutzen `anschluss_vor`.
   - Idempotente Rückwirkung sichert vor Schreiboperationen ein zeitgestempeltes Backup `eintraege.vor_startzeiten_anschluss.<JJJJMMTT-HHMMSS>.jsonl` und führt ein Manifest (`manifest_startzeiten.json`).
   - Handkorrekturen via `korrigieren()` mit `von` oder `bis` erhalten `explizite_zeit = True` und bleiben dauerhaft geschützt.
   - `aufwachzeit_fuer_tag()` bleibt für Abwärtskompatibilität erhalten.

2. **Schlaf als zusammenhängende Blöcke und Wachphasen (Teil B):**
   - Neue Funktion `alltag_rechnen.schlafbloecke(naechte)`:
     - Dedupliziert überlappende Schlafsitzungen zweier Apps (mehr Phasen-Minuten / längere Dauer gewinnt).
     - Gruppiert Sitzungen mit einer Lücke `<= 180 Min.` (`BLOCK_LUECKE_MIN`) zu einem Block.
     - Lücken und Wachphasen in Sitzungen `>= 5 Min.` (`WACH_MIN_MIN`) werden als `wachphasen` mit Typ `"luecke"` bzw. `"in_sitzung"` strukturiert.
     - Bei unterschiedlicher App an Lücken wird `quelle_wechselt = True` gesetzt; diese Minuten zählen in `wach_min_lueckenhaft` statt `wach_min`.
     - Berechnet konsistente Summen: `schlaf_min`, `rem_min`, `tief_min`, `leicht_min`, `wach_min`, `wach_min_lueckenhaft`, `ohne_phase_min`.
   - `block_zeile(b)` und `schlaf_text(naechte)` zeigen Schlafabschnitte und Wachphasen übersichtlich an.
   - `alltag_auswertung._naechte_je_tag` nutzt `schlafbloecke`, wodurch Woche und Tag dieselben Zahlen ausweisen.
   - `POST /api/alltag/eintrag` unterstützt optionale Zeitstempel `von` und `bis` (ISO mit Zeitzone, validiert: `von < bis`, `bis <= jetzt + 1 min`, Dauer `<= 24h`).
   - `frontend/alltag.js`: Tagesansicht zeigt die Block-Zeile und darunter Wachphasen mit Knopf „Was hast du da gemacht?". Bei Klick wird das Zeitfenster an `POST /api/alltag/eintrag` übermittelt. Liegt bereits ein Eintrag in der Wachphase, wird dieser darunter mit „Ändern" angezeigt.
   - `frontend/index.html`: Cache-Bump für `alltag.js?v=20261107A`.

3. **Verifikation & Tests (Teil C):**
   - 15 neue Backend-Tests in `tests/test_alltag_schlafbloecke_anschluss.py` belegen alle Spezifikationspunkte.
   - Frontend-Tests in `frontend/tests/test_alltag.js` erweitert um Block-Zeile, Wachphasen-Texte und Aktionsknöpfe.
   - Alle bestehenden Tests (`pytest -k alltag`, `test_schlaf.js`, `test_alltag.js`, `tor.py`) grün (Exit-Code 0).

---

## 2. Geänderte und neue Dateien

- `backend/app/services/alltag_rechnen.py`: `anschluss_vor`, `schlafbloecke`, `block_zeile`, `schlaf_text`
- `backend/app/services/alltag_speicher.py`: `startzeit_anschluss_fuer_zeitpunkt`, `startzeiten_rueckwirkend_anschliessen` mit Backup-Zeitstempel, `korrigieren`
- `backend/app/services/alltag_auswertung.py`: `_naechte_je_tag` umgestellt auf `schlafbloecke`
- `backend/app/router/alltag.py`: `GET /schlaf` (bloecke), `GET /tag` (schlaf), `POST /eintrag` (von/bis-Validierung)
- `frontend/alltag.js`: `alltagBlockText`, `alltagWachphaseText`, `alltagWachphaseKnopfText`, Wachphasen-Rendering in `tagZeichnen`, Zeitfenster in `eintragen`
- `frontend/index.html`: Cache-Bump `alltag.js?v=20261107A`
- `backend/tests/test_alltag_schlafbloecke_anschluss.py`: 15 neue Tests
- `backend/tests/test_alltag_rechnen.py`: Aktualisiert auf `block_zeile`
- `backend/tests/test_alltag_speicher.py`: Aktualisiert auf zeitgestempelte Backups
- `frontend/tests/test_alltag.js`: Neue Tests für Schlafblöcke & Wachphasen
- `docs/alltagsprotokoll-alignment.md`: Doku-Nachtrag
- `docs/changelog-2026-11-07-alltag-schlafbloecke.md`: Dieses Protokoll
