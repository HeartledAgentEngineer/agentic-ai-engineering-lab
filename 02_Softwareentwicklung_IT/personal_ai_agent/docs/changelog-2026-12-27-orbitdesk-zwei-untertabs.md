# 2026-12-27: OrbitDesk-Tab auf Orbi Chat und Kanban begrenzt (Issue #270)

## Änderung
- `frontend/index.html` (Cache `app.js?v=20261227B`):
  - Exakt zwei Untertabs in der Reihenfolge **Orbi Chat** (`#orbit-tab-chat`, beim ersten Öffnen aktiv `aria-selected="true"`) und **Kanban** (`#orbit-tab-dashboard`, initial `hidden`).
  - Kein eingebettetes Desktop-Board, keine dritte Ansicht, keine Kontingent-/Worktree-/Kosten-/Steuerungskarten.
  - Alle Touchziele (Untertabs, Eingabefeld, Senden-Knopf, Kanban-Filter & -Knopf) mindestens `44 px` hoch; `overflow-x:hidden` und `overflow-wrap:anywhere` verhindern horizontales Scrollen bei schmalen Ansichten (360 / 390 / 430 px).
- `frontend/app.js`:
  - `orbitUntertabZeigen()` sichert und restauriert die Scrollposition je Untertab (`_orbitScrollPos`) und hält Fokus, Eingabeentwurf und Projektfilter beim Wechsel erhalten.
  - `orbitChatLaden()` und `orbitChatSenden()` melden Verbindungsfehler direkt im OrbitDesk-Chat und leiten nicht in den persönlichen Hauptchat um.
- `frontend/tests/test_tab_leiste.js` & `CLAUDE.md` aktualisiert.
