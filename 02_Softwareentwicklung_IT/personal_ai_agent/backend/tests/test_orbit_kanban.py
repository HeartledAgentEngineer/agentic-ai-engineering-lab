import unittest

from app.services.orbit_kanban import karten_lesen, verlauf_lesen


def ticket(repo="a", labels=None):
    return dict(nummer=7, titel="Test", labels=labels or [],
                url=f"https://github.com/test/{repo}/issues/7")


class TestKanban(unittest.TestCase):
    def setUp(self):
        self.baum = dict(projekt="alpha", branch="feat/alpha-test-7")
        self.pr = dict(self.baum, nummer=9, url="https://github.com/test/a/pull/9")
        self.board = dict(issues=[ticket()], issue_stand={
            "karten": {"7": {"projekt": "alpha", "startklar": True}}})

    def test_startklar_ist_offen(self):
        self.assertEqual(karten_lesen(self.board)[0]["status"], "Offen")

    def test_arbeit_und_pruefung(self):
        self.board.update(worktrees=[self.baum])
        self.assertEqual(karten_lesen(self.board)[0]["status"], "In Arbeit")
        self.board.update(prs=[self.pr])
        self.assertEqual(karten_lesen(self.board)[0]["status"], "In Prüfung")

    def test_gemergter_pr_ist_nicht_mehr_in_pruefung(self):
        self.board.update(prs=[dict(self.pr, merge="gelandet")], worktrees=[self.baum])
        self.assertEqual(karten_lesen(self.board)[0]["status"], "Offen")
        self.board.update(worktrees=[dict(self.baum, branch="fix/alpha-nachtrag-7")])
        self.assertEqual(karten_lesen(self.board)[0]["status"], "In Arbeit")

    def test_liegen_gebliebener_arbeitsbaum_ist_keine_arbeit(self):
        self.board.update(gelandet=[self.pr], worktrees=[self.baum])
        self.assertEqual(karten_lesen(self.board)[0]["status"], "Offen")
        self.board.update(gelandet=[dict(self.pr, url="https://github.com/test/b/pull/9")])
        self.assertEqual(karten_lesen(self.board)[0]["status"], "In Arbeit")

    def test_kollision(self):
        self.board.update(issues=[ticket("a", ["projekt:alpha"]), ticket("b", ["projekt:alpha"]),
                                  ticket("c")], prs=[self.pr], worktrees=[self.baum])
        a, b, c = karten_lesen(self.board)
        self.assertEqual([a["status"], b["status"], c["status"]], ["In Prüfung", "Offen", "Offen"])
        self.assertEqual(c["projekt"], "Unbekannt")

    def test_pr_nummer_allein_reicht_nicht(self):
        self.board.update(prs=[dict(self.pr, nummer=7, branch="feat/alpha-test-17",
                                    url="https://github.com/test/a/pull/7")])
        self.assertEqual(karten_lesen(self.board)[0]["status"], "Offen")

    def test_unterstrich_und_bindestrich_sind_ein_projekt(self):
        self.board.update(issues=[ticket(labels=["projekt:alpha_app"])],
                          worktrees=[dict(projekt="alpha-app", branch="feat/alpha-app-test-7")])
        self.assertEqual(karten_lesen(self.board)[0]["status"], "In Arbeit")

    def test_verlauf_nennt_issue_und_sortiert(self):
        alt = dict(nummer=9, titel="Alt", branch="feat/alpha-test-7", projekt="alpha",
                   gemergt="2026-01-01T10:00:00Z", url="https://github.com/test/a/pull/9")
        neu = dict(alt, nummer=10, titel="Neu", branch="docs/ohne-nummer-x", gemergt="2026-01-02T10:00:00Z",
                   url="https://github.com/test/a/pull/10")
        falsch = dict(alt, url="javascript:void(0)")
        verlauf = verlauf_lesen(dict(gelandet=[alt, neu, falsch]))
        self.assertEqual([(e["titel"], e["nummer"]) for e in verlauf], [("Neu", None), ("Alt", 7)])
        self.assertEqual(verlauf_lesen({}), [])

    def test_keine_rohdaten(self):
        self.board["issues"][0].update(url="javascript:void(0)", kurz="Privat")
        karte, = karten_lesen(self.board)
        self.assertEqual(karte["url"], "")
        self.assertNotIn("kurz", karte)

    def test_leer_und_fehler(self):
        self.assertEqual(karten_lesen(dict(issues=[])), [])
        for board in [{}, dict(issues=[], issue_stand={"verfuegbar": False})]:
            with self.assertRaises(ValueError):
                karten_lesen(board)


class TestAbruf(unittest.TestCase):
    def setUp(self):
        import os
        from unittest.mock import patch
        from app.services.orbit_kanban import board_lesen

        self.lesen = board_lesen
        self.enterContext(patch.dict(os.environ, ORBITDESK_PC_URL="http://127.0.0.1:8000",
                                    ORBITDESK_PC_TOKEN="synthetisch"))
        self.abruf = self.enterContext(patch("app.services.pc_bridge_service._http_aufruf"))

    def test_board_aus_mcp(self):
        import json
        board = dict(issues=[ticket()], stand_alter_s=90)
        self.abruf.return_value = dict(id="kanban", result={"content": [{"text": json.dumps(board)}]})
        daten = self.lesen()
        self.assertEqual(daten["status"], "veraltet")
        self.assertEqual(daten["karten"][0]["nummer"], 7)
        self.assertEqual(self.abruf.call_args.args[2]["params"]["name"], "orbitdesk_board")

    def test_sensible_projekte_fehlen_ueberall(self):
        import json
        pr = dict(nummer=9, titel="Geheim", branch="feat/alltag-x-7", projekt="alltag",
                  gemergt="2026-01-01T10:00:00Z", url="https://github.com/test/a/pull/9")
        board = dict(issues=[ticket(labels=["projekt:alltag"])], gelandet=[pr])
        self.abruf.return_value = dict(id="kanban", result={"content": [{"text": json.dumps(board)}]})
        daten = self.lesen()
        self.assertEqual((daten["karten"], daten["verlauf"]), ([], []))

    def test_ein_sensibles_label_genuegt_zum_ausblenden(self):
        import json
        board = dict(issues=[ticket(labels=["projekt:alpha", "projekt:alltag"]), ticket("b", ["projekt:alpha"])])
        self.abruf.return_value = dict(id="kanban", result={"content": [{"text": json.dumps(board)}]})
        self.assertEqual([k["repository"] for k in self.lesen()["karten"]], ["test/b"])

    def test_gesperrt(self):
        import os
        os.environ["ORBITDESK_PC_URL"] = "https://example.invalid"
        self.assertEqual(self.lesen()["status"], "gesperrt")
        self.abruf.assert_not_called()

    def test_fehler_ohne_rohdaten(self):
        self.abruf.return_value = {"id": "kanban", "error": {"message": "Testdetail"}}
        self.assertEqual(self.lesen(), {"status": "fehler"})
