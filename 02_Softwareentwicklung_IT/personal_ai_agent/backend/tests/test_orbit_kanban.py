import unittest

from app.services.orbit_kanban import karten_lesen, limits_lesen, projekte_lesen, verlauf_lesen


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


class TestProjekte(unittest.TestCase):
    def lesen(self, **teile):
        board = dict(issues=[ticket(labels=["projekt:alpha_app"]), dict(ticket("a", ["projekt:beta"]), nummer=8,
                     url="https://github.com/test/a/issues/8")], **teile)
        return projekte_lesen(board, karten_lesen(board))

    def platz(self, **felder):
        return dict(dict(branch="feat/alpha-app-test-7", issue=7, status="aktiv", harness="codex", art="werkzeug",
                         text="Werkzeug Bash", zeit="2026-01-01T10:00:00Z", wartet_seit=""), **felder)

    def test_aufgabe_agent_schritt_und_pruefstand(self):
        pr = dict(branch="feat/alpha-app-test-7", merge="blockiert", landung={"stand": ["Prüfung läuft"]})
        alpha, beta = self.lesen(belegungen={"alpha-app": self.platz()}, prs=[pr])
        self.assertEqual(alpha, dict(
            projekt="alpha_app", nummer=7, titel="Test", url="https://github.com/test/a/issues/7", lage="arbeitet",
            agent="Codex", schritt="Werkzeug Bash", zeit="2026-01-01T10:00:00Z", pruefung="Prüfung läuft", offen=1))
        self.assertEqual((beta["projekt"], beta["lage"], beta["agent"], beta["offen"]), ("beta", "frei", "", 1))

    def test_arbeitsordner_nur_kurz_und_aktiv(self):
        def lesen(**werte):
            return self.lesen(belegungen={"alpha-app": self.platz(**werte)})[0]
        self.assertEqual(lesen(worktree="wt-alpha")["worktree"], "wt-alpha")
        for wert in ("C:/Test/wt-alpha", "wt-a/privat", "wt-..", 42, None):
            self.assertNotIn("worktree", lesen(worktree=wert))
        self.assertNotIn("worktree", lesen(worktree="wt-alpha", status="unklar"))
        self.assertNotIn("worktree", lesen(worktree="wt-alpha", issue=99))
        board = dict(issues=[ticket(labels=["projekt:alpha_app"]), ticket("b")],
                     belegungen={"alpha-app": self.platz(worktree="wt-alpha")})
        self.assertNotIn("worktree", projekte_lesen(board, karten_lesen(board))[0])
        technik = {"belegungen": {"alpha-app": self.platz(worktree="wt-alpha")}}
        self.assertNotIn("worktree", self.lesen(technik=technik)[0])

    def test_wartende_zuerst_mit_wartezeit(self):
        erstes = self.lesen(belegungen={"alpha-app": self.platz(), "beta": self.platz(
            branch="fix/beta-x-8", issue=8, art="wartet", wartet_seit="2026-01-01T09:00:00Z")})[0]
        self.assertEqual((erstes["projekt"], erstes["lage"], erstes["zeit"]), ("beta", "wartet", "2026-01-01T09:00:00Z"))

    def test_alter_stand_nennt_keinen_agenten(self):
        for status in ("veraltet", "mehrdeutig", "unbekannt"):
            alpha = self.lesen(belegungen={"alpha-app": self.platz(status=status)})[0]
            self.assertEqual((alpha["lage"], alpha["agent"], alpha["schritt"]), ("unklar", "", ""))

    def test_technischer_auszug_und_unbrauchbare_werte(self):
        alpha = self.lesen(technik={"belegungen": {"alpha_app": self.platz()}, "prs": None}, belegungen=None)[0]
        self.assertEqual(alpha["agent"], "Codex")
        self.assertEqual(len(self.lesen(belegungen=[1], technik=[], prs=None)), 2)

    def test_limits_fehlen_oder_sind_da(self):
        self.assertIsNone(limits_lesen({}))
        self.assertIsNone(limits_lesen({"kontingente": []}))      # sonst fehlte der Hinweis „ist im Limit“
        self.assertEqual(limits_lesen({"kontingente": [dict(harness="claude", zustand="LIMIT", prozent=100.0, reset="", grund="x")]}),
                         [dict(programm="Claude Code", zustand="limit", prozent=100.0, reset="")])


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
        self.assertEqual(self.abruf.call_args_list[0].args[2]["params"]["name"], "orbitdesk_board")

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

    def antworten(self, hinweise):
        import json

        def abruf(methode, url, anfrage):
            name = anfrage["params"]["name"]
            daten = dict(issues=[ticket()]) if name == "orbitdesk_board" else hinweise
            return dict(id=anfrage["id"], result={"content": [{"text": json.dumps(daten)}]})
        self.abruf.side_effect = abruf
        return self.lesen()["hinweise"]

    def test_hinweise_nur_offene_fragen_und_limits(self):
        liste = [dict(art="chat", stufe=1, text="Alpha wartet auf dich"), dict(art="chat", stufe=0, text="Beta ist fertig"),
                 dict(art="pr", stufe=2, text="PR #9"), dict(art="chat", stufe=1, text="Tagebuch wartet auf dich")]
        self.assertEqual(self.antworten(dict(hinweise=liste, fehler={})), [dict(art="chat", text="Alpha wartet auf dich")])
        self.assertEqual(self.antworten(dict(hinweise=[], fehler={})), [])
        self.assertIsNone(self.antworten(dict(hinweise=[], fehler={"chats": "OSError"})))

    def test_abgewiesen_nennt_den_grund(self):
        import httpx
        for code, status in ((403, "kein_zugang"), (401, "schluessel"), (500, "fehler")):
            anfrage = httpx.Request("POST", "http://127.0.0.1")
            self.abruf.side_effect = httpx.HTTPStatusError("x", request=anfrage, response=httpx.Response(code, request=anfrage))
            self.assertEqual(self.lesen(), {"status": status})

    def test_fehler_ohne_rohdaten(self):
        self.abruf.return_value = {"id": "kanban", "error": {"message": "Testdetail"}}
        self.assertEqual(self.lesen(), {"status": "fehler"})
