"""#330: echte Git-Arbeitsbäume und ein ausschließlich lokales Test-Remote."""
import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("auftrag", Path(__file__).parents[1] / "auftrag.py")
auftrag = importlib.util.module_from_spec(spec)
spec.loader.exec_module(auftrag)


class AuftragTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repo = self.root / "projekt mit leerzeichen"
        self.tisch = self.root / "wt-agentic-engineering"
        self.repo.mkdir()
        git = auftrag.git
        git(self.repo, "init", "-b", "main")
        git(self.repo, "config", "user.name", "Test")
        git(self.repo, "config", "user.email", "test@example.invalid")
        git(self.repo, "config", "commit.gpgsign", "false")
        git(self.repo, "config", "core.hooksPath", "leere-hooks")
        git(self.repo, "commit", "--allow-empty", "-m", "basis")
        git(self.root, "init", "--bare", "fern.git")
        git(self.repo, "remote", "add", "origin", str(self.root / "fern.git"))
        git(self.repo, "push", "origin", "main")
        git(self.repo, "worktree", "add", "--detach", str(self.tisch), "origin/main")
        repo = patch.object(auftrag, "REPO", self.repo)
        repo.start()
        self.addCleanup(repo.stop)
        gh = patch.object(auftrag, "github")
        self.gh = gh.start()
        self.addCleanup(gh.stop)
        self.gh.return_value = dict(number=330, state="OPEN", labels=[dict(name="projekt:workspace")])

    def start(self):
        return auftrag.start("workspace", 330, "auftrag", "chore")

    def test_start_stand_fertig(self):
        git = auftrag.git
        self.assertEqual(auftrag.stand()[0]["status"], "frei")
        with patch.object(auftrag, "programm", lambda: "codex"):
            branch = self.start()
        self.assertEqual(branch, "chore/workspace-auftrag-330")
        self.assertRegex(git(self.repo, "config", f"branch.{branch}.gestartet"), r"^codex 20\d\d-.*\+00:00$")
        self.assertEqual([auftrag.programm(u) for u in ({}, {"CODEX_THREAD_ID": "x"}, {"CLAUDE_CODE_SESSION_ID": "x"},
                          {"CODEX_THREAD_ID": "x", "CLAUDE_CODE_SESSION_ID": "x"})], ["", "codex", "claude", ""])
        with self.assertRaises(ValueError):
            self.start()
        git(self.tisch, "commit", "--allow-empty", "-m", "neu")
        z = auftrag.stand("workspace")[0]
        self.assertEqual((z["issue"], z["ungepusht"], z["ungesichert"]), (330, 1, 0))
        git(self.tisch, "push", "-u", "origin", branch)
        self.assertEqual(auftrag.stand()[0]["ungepusht"], 0)
        self.gh.return_value = []
        with self.assertRaises(ValueError):
            auftrag.fertig("workspace", 330)
        self.gh.return_value = [dict(headRefOid=git(self.tisch, "rev-parse", "HEAD"), isCrossRepository=False)]
        with self.assertRaises(subprocess.CalledProcessError):
            auftrag.fertig("workspace", 330)
        git(self.repo, "merge", "--ff-only", branch)
        git(self.repo, "push", "origin", "main")
        git(self.repo, "commit", "--allow-empty", "-m", "fremd")
        git(self.repo, "push", "origin", "HEAD:" + branch)
        with self.assertRaises(ValueError):
            auftrag.fertig("workspace", 330)
        self.assertEqual(git(self.tisch, "branch", "--show-current"), branch)
        git(self.repo, "push", "origin", "--delete", branch)
        self.assertEqual(auftrag.fertig("workspace", 330), branch)
        self.assertTrue(self.tisch.exists())
        self.assertEqual(auftrag.stand()[0]["status"], "frei")
        self.assertFalse(git(self.repo, "branch", "--list", branch))

    def test_aufraeumen_nach_merge_mit_remote(self):
        git = auftrag.git
        branch = self.start()
        git(self.tisch, "commit", "--allow-empty", "-m", "fertig")
        git(self.tisch, "push", "-u", "origin", branch)
        git(self.repo, "merge", "--no-ff", "-m", "merge", branch)
        git(self.repo, "push", "origin", "main")
        self.gh.return_value = [dict(headRefOid=git(self.tisch, "rev-parse", "HEAD"), isCrossRepository=False)]
        auftrag.fertig("workspace", 330)
        self.assertFalse(git(self.repo, "ls-remote", "--heads", "origin", "refs/heads/" + branch))
        self.assertEqual(auftrag.stand()[0]["status"], "frei")

    def test_lokale_dateien_bleiben(self):
        for aktion in (self.start, lambda: auftrag.fertig("workspace", 330)):
            datei = self.tisch / "lokaler entwurf"
            datei.write_text("test")
            with self.assertRaises(ValueError):
                aktion()
            self.assertEqual(datei.read_text(), "test")
            z = auftrag.stand()[0]
            self.assertEqual(z["ungesichert"], 1)
            self.assertNotIn(datei.name, str(z))
            if not z["branch"]:
                auftrag.git(self.tisch, "switch", "-c", "chore/workspace-auftrag-330")
                auftrag.git(self.tisch, "add", datei.name)
        self.gh.assert_not_called()

    def test_kein_start_bei_falschem_issue(self):
        for state, labels in [("OPEN", []), ("CLOSED", ["workspace"]), ("OPEN", ["anderes"]),
                              ("OPEN", ["workspace", "anderes"])]:
            self.gh.return_value = dict(number=330, state=state, labels=[dict(name="projekt:" + p) for p in labels])
            with self.assertRaises(ValueError):
                self.start()
        self.assertEqual(auftrag.stand()[0]["status"], "frei")

    def test_schnellspur_mehrere_issues(self):
        issues = {n: dict(number=n, state="OPEN", labels=[dict(name="projekt:workspace")]) for n in (330, 331, 332, 333)}
        issues[333]["labels"] = [dict(name="projekt:anderes")]
        issues[334] = dict(issues[331], number=334, state="CLOSED")
        self.gh.side_effect = lambda *a: issues[int(a[2])]
        for auch in ([333], [334], [330], [331, 331], [331, 332, 335], [0]):
            with self.assertRaises(ValueError):
                auftrag.start("workspace", 330, "auftrag", "chore", auch)
            self.assertEqual(auftrag.stand()[0]["status"], "frei")
        self.assertEqual(auftrag.start("workspace", 330, "auftrag", "chore", [331, 332]), "chore/workspace-auftrag-330")
        self.assertEqual(auftrag.closes(330, [331, 332]), "Closes #330, closes #331, closes #332")

    def test_detached_commit_bleibt(self):
        auftrag.git(self.tisch, "commit", "--allow-empty", "-m", "ungesichert")
        vorher = auftrag.git(self.tisch, "rev-parse", "HEAD")
        with self.assertRaises(subprocess.CalledProcessError):
            self.start()
        self.assertEqual(auftrag.git(self.tisch, "rev-parse", "HEAD"), vorher)
        self.assertEqual(auftrag.stand()[0]["ungepusht"], 1)

    def test_zwei_tische_sperren_start(self):
        auftrag.git(self.repo, "worktree", "add", "--detach", str(self.root / "wt-workspace"), "origin/main")
        with self.assertRaises(ValueError):
            self.start()
        self.gh.assert_not_called()


if __name__ == "__main__":
    unittest.main()
