"""Nur Fake-Pi: keine Modellkosten, kein Zugriff auf persönliche Dateien."""
import os
from pathlib import Path
import shutil
import subprocess

import pytest

SKRIPT = Path(__file__).resolve().parents[2] / "termux" / "pi-fix.sh"
BASH = shutil.which("bash")
pytestmark = pytest.mark.skipif(not BASH, reason="Bash fehlt")


def lauf(tmp_path, text, modell="demo/test", key="fake"):
    fake = tmp_path / "pi"
    fake.write_text("""#!/usr/bin/env bash
set -e
[[ "$PWD" == "$HOME" && ! -e .git && -z "$ANDERER_KEY" ]]
[[ "$OPENROUTER_API_KEY" == fake ]]
[[ "$*" == "--provider openrouter --model demo/test --print "* ]]
for flag in --no-session --no-tools --no-extensions --no-mcp --no-skills --no-context-files --no-prompt-templates --no-themes; do
    [[ " $* " == *" $flag "* ]]
done
read -r auftrag
case "$auftrag" in
    fehler) echo intern; echo intern >&2; exit 1 ;;
    leer) exit 0 ;;
    unicode) printf '%02399d' 1; printf 'ä' ;;
    lang) printf '%03000d' 1 ;;
    *) printf '%s' "$auftrag" ;;
esac
""", encoding="utf-8", newline="\n")
    fake.chmod(0o700)
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "HOME") if k in os.environ}
    env.update(PATH=str(tmp_path) + os.pathsep + env["PATH"], ANDERER_KEY="privat",
               PI_FIX_MODEL=modell, OPENROUTER_API_KEY=key)
    return subprocess.run([BASH, str(SKRIPT)], cwd=tmp_path, env=env, input=text,
                          capture_output=True, text=True, timeout=15)


def test_auftrag_bleibt_text(tmp_path):
    text = "Fix $(touch marker) --tools bash"
    result = lauf(tmp_path, text)
    assert result.returncode == 0, result.stderr
    assert result.stdout == text
    assert not (tmp_path / "marker").exists()


@pytest.mark.parametrize("text,modell,key", [
    ("fehler", "demo/test", "fake"), ("leer", "demo/test", "fake"),
    (" ", "demo/test", "fake"), pytest.param("x" * 32769, "demo/test", "fake", id="zu_lang"),
    ("test", "", "fake"), ("test", "--tools", "fake"), ("test", "demo/test", ""),
], ids=["Fehler","leer","Luecke","zu_lang","kein_modell","flag","kein_key"])
def test_fehler_ohne_inhalte(tmp_path, text, modell, key):
    result = lauf(tmp_path, text, modell, key)
    assert result.returncode != 0
    assert result.stdout == ""
    assert "intern" not in result.stderr
    assert "Pi-Auftrag" in result.stderr


@pytest.mark.parametrize("text,laenge", [("lang", 2400), ("unicode", 2399)])
def test_kurze_antwort(tmp_path, text, laenge):
    result = lauf(tmp_path, text)
    assert result.returncode == 0
    assert len(result.stdout) == laenge
