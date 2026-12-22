"""#426: eigenständige Chat-Brücke und Claude-Hook (synthetische Daten in Temp-Ordnern)."""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SERVER = Path(__file__).resolve().parents[2] / "src" / "server"
sys.path.insert(0, str(SERVER))

import an_chat_bridge  # noqa: E402
import chat_bruecke as cb  # noqa: E402
import claude_hook  # noqa: E402

SID = "d0000000-0000-4000-8000-000000000001"
CODEX_THREAD = "01a0cefb-7c50-77e3-8af9-000000000002"


class Umgebung(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.orbit = base / "orbit"
        self.chat = base / "chat"
        self.orbit.mkdir()
        (self.orbit / "zuordnung.json").write_text(json.dumps({f"claude:{SID}": "weiterbildung"}), encoding="utf-8")
        (self.orbit / "paare.json").write_text(
            json.dumps([{"thema": "weiterbildung", "codex_thread": CODEX_THREAD, "laufend": "x", "aktiv": True}]),
            encoding="utf-8",
        )
        self.env = mock.patch.dict(os.environ, {"MASTER_SCHALTER_DATEN": str(self.orbit), "EXAMTRAINER_CHAT_DATEN": str(self.chat)})
        self.env.start()

    def tearDown(self) -> None:
        self.env.stop()
        self.tmp.cleanup()

    def hook(self, ereignis: dict) -> tuple[str, str, int]:
        roh = json.dumps(ereignis).encode("utf-8")
        stdout, stderr, code = claude_hook.verarbeiten(roh)
        if stdout:  # wie main(): erst nach der Ausgabe abhaken
            offen = cb.offene_nachrichten(SID)
            cb.abhaken(SID, [e for e in offen if str(e.get("id")) in stdout])
        return stdout, stderr, code


class ZuordnungTest(Umgebung):
    def test_bindung_aus_zuordnung_und_paaren(self) -> None:
        self.assertEqual(cb.gebundene_sitzung("Weiterbildung", "claude"), ("claude", SID))
        self.assertEqual(cb.gebundene_sitzung("weiterbildung", "codex"), ("codex", CODEX_THREAD))
        self.assertIsNone(cb.gebundene_sitzung("weiterbildung", "hermes"))

    def test_kein_orbitdesk_import(self) -> None:
        quelle = (SERVER / "chat_bruecke.py").read_text(encoding="utf-8") + (SERVER / "claude_hook.py").read_text(encoding="utf-8")
        self.assertNotIn("master_schalter", quelle)


class StatusTest(Umgebung):
    def test_autonom(self):
        self.chat.mkdir()
        datei = self.chat / "bindungen.json"
        datei.write_text(json.dumps({"sensibel": False, "agy": SID, "claude": SID}))
        with mock.patch.object(cb, "orbitdesk_daten", side_effect=AssertionError):
            self.assertEqual(cb.claude_thema(SID), "weiterbildung")
            self.assertIsNone(cb.gebundene_sitzung("weiterbildung", "codex"))
            with mock.patch.object(cb, "senden_agy", return_value={"ok":True, "status":"eingereiht"}) as send:
                self.assertTrue(an_chat_bridge.zustellen("agy", "Test")["ok"])
                send.assert_called_once_with(SID, "Test")
            datei.write_text("{}")
            self.assertIsNone(cb.gebundene_sitzung("weiterbildung", "claude"))

    def test_abholung(self):
        cb.senden_claude(SID, "weiterbildung", "Test\nExamTrainer-Status: Melde den Beginn sofort mit curl -s -X POST http://127.0.0.1:4173/api/fortschritt/lw-123456789012/arbeitet\nNur Status.")
        with mock.patch("http.client.HTTPConnection") as conn:
            claude_hook.melde_abholung(cb.offene_nachrichten(SID)[0])
            conn.return_value.request.assert_called_once_with("POST", "/api/fortschritt/lw-123456789012/abgeholt")


class ClaudeZustellungTest(Umgebung):
    def test_wecken_hakt_nicht_ab_ausgabe_hakt_ab(self) -> None:
        erg = cb.senden_claude(SID, "weiterbildung", "Frage 28: Power Fx")
        self.assertEqual(erg["status"], "eingereiht")
        # FileChanged weckt (Exit 2), die Nachricht bleibt offen
        _, stderr, code = self.hook({"hook_event_name": "FileChanged", "session_id": SID, "file_path": str(cb.weckpfad(SID))})
        self.assertEqual(code, 2)
        self.assertIn("ExamTrainer", stderr)
        self.assertEqual(len(cb.offene_nachrichten(SID)), 1)
        # Stop gibt die Nachricht als reason aus und hakt sie danach ab
        stdout, _, _ = self.hook({"hook_event_name": "Stop", "session_id": SID, "stop_hook_active": False})
        daten = json.loads(stdout)
        self.assertEqual(daten["decision"], "block")
        self.assertIn("Frage 28: Power Fx", daten["reason"])
        self.assertEqual(cb.offene_nachrichten(SID), [])
        self.assertEqual(len(list((cb.claude_ordner(SID) / "erledigt").glob("msg-*.json"))), 1)

    def test_post_tool_use_liefert_additional_context(self) -> None:
        cb.senden_claude(SID, "weiterbildung", "Frage 25")
        stdout, _, code = self.hook({"hook_event_name": "PostToolUse", "session_id": SID})
        self.assertEqual(code, 0)
        self.assertIn("Frage 25", json.loads(stdout)["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(cb.offene_nachrichten(SID), [])

    def test_session_start_registriert_weckpfad_und_liefert_offenes(self) -> None:
        cb.senden_claude(SID, "weiterbildung", "Frage 22")
        stdout, _, _ = self.hook({"hook_event_name": "SessionStart", "session_id": SID})
        aus = json.loads(stdout)["hookSpecificOutput"]
        self.assertTrue(aus["watchPaths"][0].endswith("wake.json"))
        self.assertIn("Frage 22", aus["additionalContext"])
        self.assertEqual(cb.offene_nachrichten(SID), [])

    def test_ordnerwechsel_meldet_weckpfad_neu_an(self) -> None:
        # Claude Code verwirft die watchPaths bei jedem Ordnerwechsel; ohne Neuanmeldung bleibt der Chat stumm.
        cb.senden_claude(SID, "weiterbildung", "Frage 23")
        stdout, stderr, code = self.hook({"hook_event_name": "CwdChanged", "session_id": SID})
        self.assertEqual((stderr, code), ("", 0))
        aus = json.loads(stdout)["hookSpecificOutput"]
        self.assertEqual(aus, {"hookEventName": "CwdChanged", "watchPaths": [str(cb.weckpfad(SID).resolve(strict=False))]})
        self.assertEqual(len(cb.offene_nachrichten(SID)), 1)  # nur anmelden, nicht abhaken
        fremd, _, _ = self.hook({"hook_event_name": "CwdChanged", "session_id": "fremd-123"})
        self.assertEqual(fremd, "")

    def test_ohne_offene_nachricht_keine_ausgabe(self) -> None:
        self.assertEqual(self.hook({"hook_event_name": "Stop", "session_id": SID}), ("", "", 0))
        self.assertEqual(
            self.hook({"hook_event_name": "FileChanged", "session_id": SID, "file_path": str(cb.weckpfad(SID))}),
            ("", "", 0),
        )

    def test_ungebundene_sitzung_bekommt_keine_watch(self) -> None:
        stdout, _, _ = self.hook({"hook_event_name": "SessionStart", "session_id": "fremd-123"})
        self.assertEqual(stdout, "")


class BrueckeTest(Umgebung):
    def test_bruecke_claude_ohne_orbitdesk(self) -> None:
        aus = io.StringIO()
        an_chat_bridge.main(["claude"], stdin=io.StringIO(json.dumps({"nachricht": "Hallo"})), stdout=aus)
        erg = json.loads(aus.getvalue())
        self.assertTrue(erg["ok"])
        self.assertEqual(erg["status"], "eingereiht")
        self.assertNotIn(SID, erg["meldung"])
        self.assertEqual(len(cb.offene_nachrichten(SID)), 1)

    def test_bruecke_codex_mit_attrappe(self) -> None:
        aufrufe = []
        with mock.patch.dict(os.environ, {"EXAMTRAINER_CODEX": "codex.exe"}), \
             mock.patch.object(cb, "_standard_transport", lambda liste, t: aufrufe.append(liste) or 0):
            erg = an_chat_bridge.zustellen("codex", "Hallo")
        self.assertEqual(erg["status"], "eingereiht")
        self.assertEqual(aufrufe[-1][:4], ["codex.exe", "queue", "--thread", CODEX_THREAD])

    def test_bruecke_hermes_ohne_bindung(self) -> None:
        erg = an_chat_bridge.zustellen("hermes", "Hallo")
        self.assertFalse(erg["ok"])
        self.assertIn("keine eindeutige Sitzung", erg["meldung"])


if __name__ == "__main__":
    unittest.main()
