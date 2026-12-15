# Tab "Gruppen" heißt jetzt "Bekannte" — 11.11.2026

## Was

- `frontend/index.html`: sichtbares Tab-Label "👥 Gruppen" → "👥 Bekannte"
  (ID `tab-btn-gruppen` und alle technischen Bezeichner bleiben unverändert).
- `backend/app/services/sprachbefehl_service.py`: Die Navigation versteht jetzt
  auch "Bekannte" ("öffne Bekannte", "zeige mir die Bekannten", "die Bekannten",
  "gehe in die Bekannten"); "Quiz"/"Gruppen" bleiben als Worte erhalten.
  Die Bestätigung sagt "Öffne Bekannte".
- Tests: `frontend/tests/test_tab_leiste.js` prüft das neue Label;
  `backend/tests/test_sprachbefehle.py` hat den Fall `test_bekannte_tab_oeffnen`
  (fünf Formulierungen, inkl. der alten Wörter).

## Warum

Sebastian, 11.11.2026 (Screenshot der Tab-Leiste): "bitte umbenennen zu Bekannte".
Der Tab zeigt die bekannten Personen/Gesichtsgruppen; "Bekannte" ist klarer.

## Grenzen

Nur der Tab-Name. Die Inhalte im Bereich (Gruppenübersicht, offene Gruppen,
Andocken) behalten ihre fachlichen Bezeichnungen.

## Belege 11.11.2026

`pytest tests/test_sprachbefehle.py tests/test_sprache_endpunkt.py
tests/test_frontend_node.py` → **100 passed**;
`node frontend/tests/test_tab_leiste.js` → alle Prüfungen bestanden.
