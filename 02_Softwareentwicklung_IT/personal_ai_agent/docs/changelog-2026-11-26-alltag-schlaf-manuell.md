# Changelog 2026-11-26: Manueller Schlaf (nachtragen, bearbeiten, löschen) — Issue #184

## Hintergrund
Wenn die Uhr nachts nicht getragen wurde oder eine Schlafzeit unvollständig erfasst war, fehlte eine Möglichkeit, Schlaf manuell ohne Schlafphasen einzutragen, zu korrigieren oder zu löschen.

## Änderungen
- **Backend (`backend/app/services/alltag_speicher.py`, `alltag_rechnen.py`, `router/alltag.py`):**
  - `schlafnacht_manuell_speichern()` und `schlafnacht_korrigieren()` ergänzen den Append-Only-Speicher um manuelle Schlafnächte (`quelle="manuell"`, `phasen=[]`, Maximaldauer 24 h) und rufen `startzeiten_rueckwirkend_anschliessen()` auf.
  - `schlafbloecke()` und `nacht_auswerten()` liefern `id`, `ids`, `quelle`, `beginn_iso` und `ende_iso` mit.
  - Neue API-Endpunkte hinter `require_api_key`: `POST /api/alltag/schlaf/manuell`, `PATCH /api/alltag/schlaf/{kennung}`, `DELETE /api/alltag/schlaf/{kennung}`.
- **Frontend (`frontend/index.html`, `frontend/alltag.js`, `frontend/style.css`, Cache-Bump `v=20261126A`):**
  - Formular `#alltag-schlaf-manuell` in `😴 Schlaf` zum Nachtragen von Einschlaf- und Aufwachzeit (ohne Phasen).
  - Herkunfts-Abzeichen (z. B. `Manuell (ohne Phasen)` / `Uhr`) sowie `✏️ Bearbeiten` und `🗑 Löschen` je Schlafkarte (ohne `innerHTML`).

## Tests
- Neu: `backend/tests/test_alltag_schlaf_manuell.py`
- Erweitert: `frontend/tests/test_alltag_unterreiter.js`
