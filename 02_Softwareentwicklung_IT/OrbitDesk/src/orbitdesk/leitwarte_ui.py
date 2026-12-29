"""OrbitDesk Web: Glaspult im Vordergrund vor Hangar & Orbit (#109, Plan vom 16.12.2026).

`/leitwarte` liefert das HTML-Gerüst, `/leitwarte.js` das Skript (CSP `script-src 'self'`, keine
Inline-Skripte, kein CDN). Daten kommen aus `/api/board` (Bearer-Token aus `sessionStorage`).
Alle Texte werden per `textContent` gesetzt, Links nur mit `https://github.com/`-Adressen.

Umsetzung nach `.hermes/plans/2026-12-16_orbitdesk-zielbild-fotorealistisch.md`:
* **Leitregel (Abschnitt 2):** Reine Software-Engineering-/GitHub-Sprache in allen Beschriftungen:
  `Kontingente (5h / Woche / API-Kosten)`, `Offene Issues`, `Harness`, `Orbi (Superagent)`,
  `In Arbeit · Worktrees`, `Pull Requests · CI-Pipeline`, `Gemergt · Worktree aufräumen`.
* **Kontingente 1:1 aus der alten App (Abschnitt 7):** Alle Fenster je Abo-Harness (`5h` + `Woche`
  bei Claude Code und Codex; `Gemini 5h`, `Gemini Woche`, `GPT/Claude 5h` usw. bei Antigravity)
  sowie `Hermes · API-Kosten` (USD, Budget, Tokens, Warnung/Stopp je Projekt & Modell aus `kosten_budget`).
* **Pult-Aufteilung frontal mittig unten (Abschnitt 5, 5a, 6):**
  Links `Projekte & Offene Issues`, Mitte `Orbi (Superagent)` mit Sprach-Wellenform, Live-Anruf und
  Logs, rechts `In Arbeit · Worktrees`, `Pull Requests · CI-Pipeline` und `Gemergt · Worktree aufräumen`,
  dazu Hover-Kurzinfo, Kondensstreifen und schließbare Detailkarte (`✕` / `Esc`) sowie feste Legende.
"""
from __future__ import annotations

from pathlib import Path

from . import leitwarte_fenster


ANMELDETEXT = "Bearer-Token (aus <code>masterwechsel web --token-anzeigen</code>):"


def render_html() -> str:
    """Seite mit Namen „OrbitDesk <Version>“ (die Weboberfläche heißt wie das Programm)."""
    from . import __version__
    from .hermes_kosten import ZEITRAUM_NAMEN
    knoepfe = "".join(f'<button type="button" data-zeitraum="{z}" aria-pressed="{"true" if z == "woche" else "false"}">{name}</button>'
                      for z, name in ZEITRAUM_NAMEN.items())
    return _SEITE.replace("__VERSION__", __version__).replace("__ANMELDETEXT__", ANMELDETEXT).replace("__ZEITRAEUME__", knoepfe).replace(
        "/*__FENSTER__*/", leitwarte_fenster.CSS).replace("<!--__FENSTER__-->\n", leitwarte_fenster.HTML)


def _teil(name: str) -> str:
    return (_ORDNER / name).read_text(encoding="utf-8")


_ORDNER = Path(__file__).parent / "oberflaeche"
_SEITE = _teil("seite.html").replace("/*__STIL__*/\n", _teil("stil.css"))
# Die Teile bilden zusammen eine Funktion und teilen sich ihre Variablen. Die Nummer im Dateinamen ist die Reihenfolge (#860).
SKRIPT_TEILE = tuple(sorted(p.name for p in _ORDNER.glob("*.js")))
_SKRIPT = '(function () {\n  "use strict";\n' + "".join(map(_teil, SKRIPT_TEILE)) + "})();\n"


def render_js() -> str:
    return _SKRIPT.replace("  /*__FENSTER_JS__*/\n", leitwarte_fenster.JS)
