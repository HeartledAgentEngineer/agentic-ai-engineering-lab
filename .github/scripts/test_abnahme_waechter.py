"""Tests fuer abnahme_waechter.py (Aufruf: python -m pytest -q .github/scripts)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parent
SCRIPT_PATH = SCRIPTS_DIR / "abnahme_waechter.py"
sys.path.insert(0, str(SCRIPTS_DIR))

import abnahme_waechter  # noqa: E402


def _write_nul(tmp_path: Path, paths: list[str], name: str = "files.nul") -> Path:
    target = tmp_path / name
    payload = b"".join(p.encode("utf-8") + b"\x00" for p in paths)
    target.write_bytes(payload)
    return target


def _write_body(tmp_path: Path, text: str, name: str = "pr_body.md") -> Path:
    target = tmp_path / name
    target.write_text(text, encoding="utf-8")
    return target


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return proc.stdout.strip()


def _init_git_repo(tmp_path: Path) -> tuple[Path, str]:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "user.email", "test@example.invalid")
    abnahme_file = repo / "tests" / "abnahme" / "fall.py"
    abnahme_file.parent.mkdir(parents=True)
    abnahme_file.write_text("def test_alpha():\n    assert True\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "basis")
    base_sha = _git(repo, "rev-parse", "HEAD")
    return repo, base_sha


def test_keine_ueberwachten_dateien_erlaubt_exit_0(tmp_path, capsys):
    files_nul = _write_nul(
        tmp_path,
        ["README.md", "tests/abnahme_alt/x.py", "tests/unit/abnahme.py"],
    )
    summary = tmp_path / "summary.md"

    rc = abnahme_waechter.main(
        ["--files-nul", str(files_nul), "--summary-file", str(summary)]
    )
    out = capsys.readouterr().out

    assert rc == 0
    assert "::warning" not in out
    assert "::error" not in out
    assert "keine Dateien unter tests/abnahme/ oder am Waechter geaendert" in summary.read_text(
        encoding="utf-8"
    )


@pytest.mark.parametrize(
    "pfad",
    [
        "tests/abnahme/README.md",
        "02_Softwareentwicklung_IT/master-schalter/tests/abnahme/test_orbi.py",
        "Tests/Abnahme/case.py",
        "proj/tests/abnahme/\u00e4 \u00f6.py",
        r"proj\tests\abnahme\win.py",
        ".github/scripts/abnahme_waechter.py",
        ".github/scripts/test_abnahme_waechter.py",
        ".github/workflows/abnahme-waechter.yml",
        ".GitHub/Scripts/Abnahme_Waechter.py",
        ".GITHUB/WORKFLOWS/ABNAHME-WAECHTER.YML",
    ],
)
def test_geschuetzte_pfade_ohne_begruendung_blockiert(tmp_path, capsys, pfad):
    files_nul = _write_nul(tmp_path, ["src/app.py", pfad])
    summary = tmp_path / "summary.md"

    rc = abnahme_waechter.main(
        ["--files-nul", str(files_nul), "--summary-file", str(summary)]
    )
    out = capsys.readouterr().out

    assert rc == 1
    assert "::warning file=" in out
    assert "::error::" in out


@pytest.mark.parametrize(
    "body_text",
    [
        "",
        "Normale PR-Beschreibung ohne Schluesselwort.",
        "Abnahmetest-Aenderung: ok",
        "Abnahmetest-Aenderung: 12345 6789",
    ],
)
def test_fehlende_oder_zu_kurze_begruendung_blockiert(tmp_path, capsys, body_text):
    files_nul = _write_nul(tmp_path, ["tests/abnahme/test_eval.py"])
    body = _write_body(tmp_path, body_text)
    summary = tmp_path / "summary.md"

    rc = abnahme_waechter.main(
        [
            "--files-nul",
            str(files_nul),
            "--pr-body-file",
            str(body),
            "--summary-file",
            str(summary),
        ]
    )
    out = capsys.readouterr().out

    assert rc == 1
    assert "::warning file=tests/abnahme/test_eval.py::" in out
    assert "::error::" in out


@pytest.mark.parametrize(
    "reason_line, expected_snippet",
    [
        (
            "Abnahmetest-Aenderung: Neuen Eval-Fall ergaenzt (#101)",
            "Neuen Eval-Fall ergaenzt",
        ),
        (
            "Abnahmetest-\u00c4nderung: Strengere Pruefung fuer Barge-In",
            "Strengere Pruefung fuer Barge-In",
        ),
        (
            "- Abnahmetest-Aenderung: Aufzaehlungszeile im PR-Template",
            "Aufzaehlungszeile im PR-Template",
        ),
    ],
)
def test_gueltige_begruendung_erlaubt_mit_warning_und_summary(
    tmp_path, monkeypatch, capsys, reason_line, expected_snippet
):
    files_nul = _write_nul(tmp_path, ["tests/abnahme/test_eval.py"])
    body = _write_body(tmp_path, f"Kontext\n\n{reason_line}\n")
    summary = tmp_path / "env_summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))

    rc = abnahme_waechter.main(
        ["--files-nul", str(files_nul), "--pr-body-file", str(body)]
    )
    out = capsys.readouterr().out

    assert rc == 0
    assert "::warning file=tests/abnahme/test_eval.py::" in out
    assert "::error::" not in out
    summary_text = summary.read_text(encoding="utf-8")
    assert "tests/abnahme/test_eval.py" in summary_text
    assert expected_snippet in summary_text


def test_escaping_in_summary_und_workflow_commands(tmp_path, capsys):
    weird_path = "tests/abnahme/<script>a|b`c:d,e%f.py"
    weird_reason = "Abnahmetest-Aenderung: <script>alert(1)</script> | `code` 100% geprueft"
    files_nul = _write_nul(tmp_path, [weird_path])
    body = _write_body(tmp_path, weird_reason)
    summary = tmp_path / "summary.md"

    rc = abnahme_waechter.main(
        [
            "--files-nul",
            str(files_nul),
            "--pr-body-file",
            str(body),
            "--summary-file",
            str(summary),
        ]
    )
    out = capsys.readouterr().out

    assert rc == 0
    warning_lines = [line for line in out.splitlines() if line.startswith("::warning")]
    assert len(warning_lines) == 1
    assert "%25" in warning_lines[0]
    assert "%3A" in warning_lines[0]
    assert "%2C" in warning_lines[0]

    summary_text = summary.read_text(encoding="utf-8")
    assert "<script>" not in summary_text
    assert "&lt;script&gt;" in summary_text
    assert "&#124;" in summary_text
    assert "&#96;" in summary_text or "\\`" in summary_text


def test_git_mv_aus_tests_abnahme_mit_python_isolated_cli(tmp_path):
    repo, base_sha = _init_git_repo(tmp_path)
    (repo / "woanders").mkdir()
    _git(repo, "mv", "tests/abnahme/fall.py", "woanders/fall.py")
    _git(repo, "commit", "-m", "verschiebung")
    head_sha = _git(repo, "rev-parse", "HEAD")

    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    blocked = subprocess.run(
        [sys.executable, "-I", str(SCRIPT_PATH), "--base", base_sha, "--head", head_sha],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert blocked.returncode == 1
    assert "::warning file=tests/abnahme/fall.py::" in blocked.stdout
    assert "::error::" in blocked.stdout

    body = _write_body(
        tmp_path,
        "Abnahmetest-Aenderung: Abnahmetest bewusst in neues Paket ueberfuehrt",
    )
    summary = tmp_path / "git_summary.md"
    allowed = subprocess.run(
        [
            sys.executable,
            "-I",
            str(SCRIPT_PATH),
            "--base",
            base_sha,
            "--head",
            head_sha,
            "--pr-body-file",
            str(body),
            "--summary-file",
            str(summary),
        ],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert allowed.returncode == 0
    assert "::warning file=tests/abnahme/fall.py::" in allowed.stdout
    assert "::error::" not in allowed.stdout


@pytest.mark.parametrize(
    "bad_base, bad_head",
    [
        ("0000000", "HEAD"),
        ("-bad", "HEAD"),
        ("HEAD", "--output=evil"),
    ],
)
def test_ungueltige_git_ref_bricht_fail_closed_ab(tmp_path, bad_base, bad_head):
    repo, _ = _init_git_repo(tmp_path)
    summary = tmp_path / "fail_summary.md"
    proc = subprocess.run(
        [
            sys.executable,
            "-I",
            str(SCRIPT_PATH),
            "--base",
            bad_base,
            "--head",
            bad_head,
            "--summary-file",
            str(summary),
        ],
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )

    assert proc.returncode == 1
    assert "::error::" in proc.stdout
