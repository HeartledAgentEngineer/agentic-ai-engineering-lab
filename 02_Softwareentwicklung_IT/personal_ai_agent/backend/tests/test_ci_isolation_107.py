"""Regressionstests fuer Test-Isolation -- Issue #107, nur synthetische Daten."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys

from app.services import chat_verlauf, voice_session


def test_voice_tts_cache_schreibt_in_tmp_nicht_ins_projekt(tmp_path, monkeypatch):
    basis = Path(getattr(voice_session.settings, "base_dir", Path(voice_session.__file__).resolve().parents[3]))
    echter_cache = basis / "data" / "voice_tts_cache"
    vorher = set(echter_cache.glob("*.mp3")) if echter_cache.exists() else set()
    monkeypatch.setattr(voice_session.llm_service, "speak", lambda *a, **kw: b"ID3fakemp3")
    daten = voice_session.synthetisiere_satz_cached("Hallo Test", voice="test-voice", model="test-model")
    assert daten == b"ID3fakemp3"
    cache_pfad = Path(os.environ["VOICE_TTS_CACHE_DIR"]).resolve()
    assert cache_pfad.is_relative_to(tmp_path.resolve())
    assert any(cache_pfad.glob("*.mp3"))
    nachher = set(echter_cache.glob("*.mp3")) if echter_cache.exists() else set()
    assert nachher == vorher


def test_chroma_und_chatverlauf_in_tests_isoliert(tmp_path):
    echtes_chroma = (Path(__file__).resolve().parents[2] / "chroma_data").resolve()
    assert not Path(os.environ["CHROMA_PERSIST_DIR"]).resolve().is_relative_to(echtes_chroma)
    assert chat_verlauf._verlauf_datei
    assert Path(chat_verlauf._verlauf_datei).resolve().is_relative_to(tmp_path.resolve())
    assert Path(chat_verlauf._persist_dir).resolve() == tmp_path.resolve()
    assert not Path(chat_verlauf._verlauf_datei).resolve().is_relative_to(echtes_chroma)


def test_geerbter_voice_cache_wird_vor_testimporten_ersetzt(tmp_path):
    """Echte pytest-Collection muss den geerbten Cache schon vor Fixtures ersetzen."""
    probe = tmp_path / "pytest-probe"
    probe.mkdir()
    shutil.copyfile(Path(__file__).with_name("conftest.py"), probe / "conftest.py")
    (probe / "test_collection.py").write_text(
        "import os\nfrom pathlib import Path\n"
        "cache = Path(os.environ['VOICE_TTS_CACHE_DIR']).resolve()\n"
        "assert cache != Path(os.environ['PAA_GEERBTER_CACHE']).resolve(), 'GEERBTER_CACHE_AKTIV'\n"
        "assert cache.is_dir()\n"
        "def test_collection():\n    print('COLLECTION_CACHE_ISOLIERT')\n",
        encoding="utf-8",
    )
    home = tmp_path / "home"
    home.mkdir()
    env = {k: v for k, v in os.environ.items() if not (
        k.upper().startswith(("OPENROUTER_", "OPENAI_", "ANTHROPIC_", "PCLOUD_", "HERMES_", "STATSFM_"))
        or k.upper() == "API_KEY"
    )}
    for key in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP", "XDG_CONFIG_HOME"):
        env[key] = str(home)
    env.update({
        "VOICE_TTS_CACHE_DIR": str(tmp_path / "geerbter-cache"),
        "PAA_GEERBTER_CACHE": str(tmp_path / "geerbter-cache"),
        "CHROMA_PERSIST_DIR": str(home / "chroma"),
        "PYTHONPATH": str(Path(__file__).resolve().parents[1]),
        "PYTEST_ADDOPTS": "",
        "PYTHONUTF8": "1",
    })
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "test_collection.py", "-q", "-s",
         "--confcutdir", str(probe), "--basetemp", str(tmp_path / "child-tmp"),
         "-o", f"cache_dir={tmp_path / 'child-cache'}"],
        cwd=probe, env=env, capture_output=True, text=True, encoding="utf-8", timeout=90,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "COLLECTION_CACHE_ISOLIERT" in result.stdout
    assert not (tmp_path / "geerbter-cache").exists()
