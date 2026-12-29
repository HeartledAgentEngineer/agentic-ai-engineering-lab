"""#792: Der Vorleseknopf sitzt immer rechts unten, Karten lassen sich vorlesen, die Stimme steht in den Einstellungen."""
from __future__ import annotations

import json
import subprocess

from orbitdesk import leitwarte_ui


def _text(daten):
    js = leitwarte_ui.render_js()
    teil = js[js.index("  function kartenText(daten)"):js.index("  function kurzZeigen(")]
    return json.loads(subprocess.run(["node", "-"], input=teil + f"console.log(JSON.stringify(kartenText({json.dumps(daten)})));",
                                     capture_output=True, text=True, encoding="utf-8", check=True, timeout=30).stdout)


def test_issue_liest_titel_kurzfassung_und_plan():
    text = _text({"titel": "Issue #12 · Suche", "jetzt": "Frage aus dem Chat", "zeilen": ["Frage: Soll ich löschen?"], "issue": {"kurz": {
        "worum": "Die Suche fehlt.", "davon": "Du findest alles", "plan": [{"text": "Feld bauen", "fertig": True}, {"text": "Testen", "fertig": False}]}}})
    assert text.split("\n") == ["Issue #12 · Suche.", "Die Suche fehlt.", "Du findest alles.", "Plan: 1 von 2 erledigt.", "Erledigt: Feld bauen.", "Offen: Testen."]


def test_karte_ohne_issue_liest_die_lage_aber_nie_eine_frage_aus_dem_chat():
    text = _text({"titel": "Pull Request 7", "zeilen": ["GitHub prüft die Arbeit gerade.", "Branch: feat/x-7", "Arbeitsordner: wt-x",
                                                        "Der Chat wartet. Frage: Wie heißt sie? Antworte bitte im Chat."]})
    assert text == "Pull Request 7.\nGitHub prüft die Arbeit gerade."


def test_ein_knopf_fuer_antworten_einer_fuer_neues():
    js, html = leitwarte_ui.render_js(), leitwarte_ui.render_html()
    assert "🔈 Antworten vorlesen" in html and "🔔 Neues ansagen" in html and 'id="stimme"' not in html
    assert "if (hinweiseBekannt && ansagenAn)" in js, "Meldungen spricht nur „Neues ansagen“"
    assert "position:sticky" not in html[html.index("    .laut {"):html.index("    .laut.an")]
    assert ".blase { flex:none; }" in html, "Zeilen mit Mindesthöhe dürfen nicht gestaucht werden"
