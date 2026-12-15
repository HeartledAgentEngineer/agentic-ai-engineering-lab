"""Regression tests for the Git synchronization block in start-termux.sh."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
SCRIPT = PROJECT / "start-termux.sh"
if os.name == "nt":
    git_exec_path = subprocess.check_output(["git", "--exec-path"], text=True).strip()
    BASH = Path(git_exec_path).parents[2] / "bin" / "bash.exe"
else:
    BASH = "bash"

class TermuxGitSync336Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="termux-git-336-")
        self.root = Path(self.temp.name)
        self.trace = self.root / "git-trace.jsonl"
        self.remote = self.root / "remote.git"
        self.local = self.root / "local"
        self.git("init", "--bare", str(self.remote))
        self.git("clone", str(self.remote), str(self.local))
        self.git("config", "user.name", "Synthetic Test", cwd=self.local)
        self.git("config", "user.email", "synthetic@example.invalid", cwd=self.local)
        self.commit("base\n", "base")
        self.git("branch", "-M", "main", cwd=self.local)
        self.git("push", "-u", "origin", "main", cwd=self.local)
        self.git("symbolic-ref", "HEAD", "refs/heads/main", cwd=self.remote)

    def tearDown(self):
        self.temp.cleanup()

    def git(self, *args, cwd=None, check=True):
        return subprocess.run(["git", *args], cwd=cwd or self.root, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=check)

    def commit(self, contents, message, cwd=None):
        cwd = cwd or self.local
        (cwd / "state.txt").write_text(contents, encoding="utf-8")
        self.git("add", "state.txt", cwd=cwd)
        self.git("commit", "-m", message, cwd=cwd)
        return self.git("rev-parse", "HEAD", cwd=cwd).stdout.strip()

    def day(self):
        return subprocess.run([str(BASH), "-c", "date +%Y-%m-%d"], text=True, capture_output=True, encoding="utf-8", check=True).stdout.strip()

    def run_sync_block(self):
        source = SCRIPT.read_text(encoding="utf-8")
        start = source.index("if git fetch origin --quiet")
        end = source.index('echo "Stand jetzt:', start)
        runner = self.root / "run-sync.sh"
        runner.write_text(source[start:end] + "\necho SERVER_STARTED\n", encoding="utf-8")
        return subprocess.run([str(BASH), str(runner)], cwd=self.local, text=True, encoding="utf-8",
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              env={**os.environ, "GIT_TERMINAL_PROMPT": "0",
                                   "GIT_TRACE2_EVENT": self.trace.as_posix()}, check=False)

    def traced_commands(self):
        events = map(json.loads, self.trace.read_text(encoding="utf-8").splitlines())
        return [event["name"] for event in events if event.get("event") == "cmd_name"]

    def remote_ref(self, ref):
        result = self.git("--git-dir", str(self.remote), "rev-parse", "--verify", ref, check=False)
        return result.stdout.strip() if result.returncode == 0 else None

    def make_pc_commit(self):
        writer = self.root / "writer"
        self.git("clone", str(self.remote), str(writer))
        self.git("config", "user.name", "Synthetic Test", cwd=writer)
        self.git("config", "user.email", "synthetic@example.invalid", cwd=writer)
        self.git("checkout", "main", cwd=writer)
        expected = self.commit("pc\n", "pc change", cwd=writer)
        self.git("push", "origin", "main", cwd=writer)
        return expected

    def test_ahead_handset_commit_goes_to_date_branch_without_touching_main(self):
        handset = self.commit("handset\n", "handset change")
        main_before = self.remote_ref("refs/heads/main")
        result = self.run_sync_block()
        self.assertEqual(self.remote_ref(f"refs/heads/handy/{self.day()}"), handset)
        self.assertEqual(self.remote_ref("refs/heads/main"), main_before)
        self.assertIn("push", self.traced_commands())
        self.assertIn("PR", result.stdout.upper())
        self.assertIn("SERVER_STARTED", result.stdout)

    def test_equal_heads_do_not_push(self):
        result = self.run_sync_block()
        commands = self.traced_commands()
        self.assertIn("fetch", commands)
        self.assertNotIn("push", commands)
        self.assertIsNone(self.remote_ref(f"refs/heads/handy/{self.day()}"))
        self.assertIn("SERVER_STARTED", result.stdout)

    def test_behind_handset_fast_forwards_from_main(self):
        expected = self.make_pc_commit()
        result = self.run_sync_block()
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=self.local).stdout.strip(), expected)
        self.assertIn("SERVER_STARTED", result.stdout)

    def test_diverged_heads_are_left_untouched(self):
        self.commit("handset\n", "handset change")
        main_before = self.remote_ref("refs/heads/main")
        self.make_pc_commit()
        local_before = self.git("rev-parse", "HEAD", cwd=self.local).stdout.strip()
        main_before = self.remote_ref("refs/heads/main")
        result = self.run_sync_block()
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=self.local).stdout.strip(), local_before)
        self.assertEqual(self.remote_ref("refs/heads/main"), main_before)
        self.assertIn("Divergenz", result.stdout)
        self.assertIn("SERVER_STARTED", result.stdout)

    def test_offline_does_not_push_or_change_local_head(self):
        local_before = self.commit("handset\n", "handset change")
        main_before = self.remote_ref("refs/heads/main")
        self.git("remote", "set-url", "origin", str(self.root / "missing.git"), cwd=self.local)
        result = self.run_sync_block()
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=self.local).stdout.strip(), local_before)
        self.assertEqual(self.remote_ref("refs/heads/main"), main_before)
        self.assertNotIn("push", self.traced_commands())
        self.assertIn("git fetch fehlgeschlagen", result.stdout.lower())
        self.assertIn("SERVER_STARTED", result.stdout)

    def test_rejected_handset_push_does_not_stop_server_start(self):
        self.commit("handset\n", "handset change")
        hook = self.remote / "hooks" / "pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        hook.chmod(0o755)
        result = self.run_sync_block()
        self.assertIn("SERVER_STARTED", result.stdout)
        self.assertIn("rejected", result.stderr.lower() + result.stdout.lower())

if __name__ == "__main__":
    unittest.main()
