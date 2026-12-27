"""Prueft den GitHub-Actions-Workflow fuer Android-Tests ohne Nutzerdaten (Issue #560)."""
from __future__ import annotations

from pathlib import Path


REPO_WURZEL = Path(__file__).resolve().parents[4]
WORKFLOW_PFAD = REPO_WURZEL / ".github" / "workflows" / "personal-ai-agent.yml"


def _ok_gate_auswerten(changes: str, relevant: str, test: str, android_relevant: str, android_test: str) -> bool:
    """Spiegelt exakt die Gate-Logik aus dem `ok`-Job von personal-ai-agent.yml."""
    if changes != "success":
        return False
    if relevant not in ("true", "false") or android_relevant not in ("true", "false"):
        return False
    if relevant == "true" and test != "success":
        return False
    if android_relevant == "true" and android_test != "success":
        return False
    if test not in ("success", "skipped") or android_test not in ("success", "skipped"):
        return False
    return True


def test_workflow_enthaelt_android_job_und_gate():
    text = WORKFLOW_PFAD.read_text(encoding="utf-8")
    assert "android_relevant:" in text
    assert "android_test:" in text
    assert "bash ./gradlew testDebugUnitTest assembleDebug --no-daemon --stacktrace" in text
    assert "needs: [changes, test, android_test]" in text
    assert "personal-ai-agent-android-testberichte" in text
    # Keine selbstgehosteten Privatgeraete-Runner, keine APK-Installation
    assert "self-hosted" not in text
    assert "adb install" not in text
    assert "local.properties" in text  # Schutzpruefung gegen private Konfiguration


def test_ok_gate_laesst_fehler_nicht_durch_und_trennt_unbetroffene_prs():
    # Gruener Lauf mit Android-Aenderung
    assert _ok_gate_auswerten("success", "true", "success", "true", "success") is True
    # Fehlerpfad: Android-Job rot -> Sammel-Check MUSS fehlschlagen (nie verdeckt)
    assert _ok_gate_auswerten("success", "true", "success", "true", "failure") is False
    assert _ok_gate_auswerten("success", "true", "success", "true", "skipped") is False
    # Backend-only PR: Android ausgelassen (skipped) -> gruen
    assert _ok_gate_auswerten("success", "true", "success", "false", "skipped") is True
    # Unbetroffener PR (anderes Projekt): beide ausgelassen -> gruen
    assert _ok_gate_auswerten("success", "false", "skipped", "false", "skipped") is True
    # Fehlerpfad: Android lief unerwartet rot obwohl Flag false -> rot
    assert _ok_gate_auswerten("success", "false", "skipped", "false", "failure") is False
