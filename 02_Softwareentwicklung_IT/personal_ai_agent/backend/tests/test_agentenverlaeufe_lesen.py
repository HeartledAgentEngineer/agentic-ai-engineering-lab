"""Agentenverläufe am PC zusammenstellen (Issue #653). Alle Verläufe und Schlüssel sind erfunden."""
import importlib
import gzip
import json
import os
from pathlib import Path

import pytest

ORDNER = Path(__file__).resolve().parents[2] / "tools" / "archiv"
JETZT = 2_000_000_000.0
GEHEIM = "abcd1234" * 4


@pytest.fixture
def m(monkeypatch):
    monkeypatch.syspath_prepend(str(ORDNER))
    return importlib.import_module("agentenverlaeufe_lesen")


def _datei(pfad, zeilen, alt=True):
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text("\n".join(z if isinstance(z, str) else json.dumps(z, ensure_ascii=False) for z in zeilen),
                    encoding="utf-8")
    zeit = JETZT - (100_000 if alt else 60)
    os.utime(pfad, (zeit, zeit))


def _c(art, inhalt, nr, **mehr):
    return {"type": art, "uuid": f"u{nr}", "timestamp": f"2026-12-01T10:{nr:02d}:00Z",
            "cwd": "/x/wt-musterprojekt", "message": {"role": art, "content": inhalt}, **mehr}


def _text(t):
    return [{"type": "text", "text": t}]


CLAUDE = [
    _c("user", "Bau den Knopf<system-reminder>intern</system-reminder>", 1),
    _c("assistant", [{"type": "thinking", "thinking": "Gedanke"}], 2),
    _c("assistant", _text("Ich sehe nach."), 3),
    _c("user", [{"type": "tool_result", "tool_use_id": "t", "content": "Werkzeugausgabe"}], 4),
    _c("assistant", _text("Unteragent"), 5, isSidechain=True),
    _c("assistant", _text("Der Knopf ist fertig."), 6),
    _c("user", "<task-notification>fertig</task-notification>", 7),
    _c("user", _text("Danke, und jetzt rot"), 8),
    _c("assistant", _text("Ist rot."), 9),
    {"type": "custom-title", "customTitle": "Knopf bauen"},
    '{"type":"user","halb',
]


def _texte(sitzung):
    return [n["text"] for n in sitzung["nachrichten"]]


def test_claude_nur_eingabe_und_letzte_antwort(m, tmp_path):
    _datei(tmp_path / ".claude/projects/p/s1.jsonl", CLAUDE)
    _datei(tmp_path / ".claude/projects/p/s2.jsonl", CLAUDE)                 # abgezweigt, gleicher Verlauf
    (s,), zahlen = m.sammeln(tmp_path, JETZT)
    assert _texte(s) == ["Bau den Knopf", "Der Knopf ist fertig.", "Danke, und jetzt rot", "Ist rot."]
    assert (s["id"], s["titel"], s["projekt"]) == ("claude-code:s1", "Knopf bauen", "musterprojekt")
    assert zahlen["claude-code"]["dateien"] == 2


def test_laufende_letzte_antwort_wartet(m, tmp_path):
    _datei(tmp_path / ".claude/projects/p/s1.jsonl", CLAUDE, alt=False)
    (s,), _ = m.sammeln(tmp_path, JETZT)
    assert _texte(s)[-1] == "Danke, und jetzt rot"


def test_codex_ohne_vorspann_und_unteragenten(m, tmp_path):
    def n(rolle, text, minute):
        art = "output_text" if rolle == "assistant" else "input_text"
        return {"type": "response_item", "timestamp": f"2026-12-02T09:{minute}:00Z",
                "payload": {"type": "message", "role": rolle, "content": [{"type": art, "text": text}]}}
    verlauf = [n("developer", "Regeln", 10), n("user", "<environment_context>x</environment_context>", 11),
               n("user", "Welche Tests fehlen?", 12), n("assistant", "Zwei Stück.", 13)]
    kopf = {"type": "session_meta", "payload": {"cwd": "/a/02_Software/Beispiel", "source": "vscode"}}
    _datei(tmp_path / ".codex/sessions/2026/12/a.jsonl", [kopf, *verlauf])
    for name, quelle in (("b", {"subagent": "x"}), ("c", "exec")):
        _datei(tmp_path / f".codex/sessions/2026/12/{name}.jsonl",
               [{"type": "session_meta", "payload": {"cwd": "/a", "source": quelle}}, *verlauf])
    (s,), _ = m.sammeln(tmp_path, JETZT)
    assert _texte(s) == ["Welche Tests fehlen?", "Zwei Stück."] and s["projekt"] == "Beispiel"


def test_antigravity_und_prueflaeufe(m, tmp_path):
    def lauf(kennung, frage):
        _datei(tmp_path / f".gemini/antigravity/brain/{kennung}/.system_generated/logs/transcript.jsonl", [
            {"type": "USER_INPUT", "source": "USER_EXPLICIT", "created_at": "2026-12-03T08:00:00Z",
             "content": f"<USER_REQUEST>{frage}</USER_REQUEST><ADDITIONAL_METADATA>x</ADDITIONAL_METADATA>"},
            {"type": "GENERIC", "source": "MODEL", "status": "DONE", "content": "Ausgabe"},
            {"type": "PLANNER_RESPONSE", "status": "DONE", "created_at": "2026-12-03T08:01:00Z", "content": "Gern."}])
    lauf("eins", "Erkläre mir Azure")
    lauf("zwei", "Du bist unabhaengiger Pruefer. Pruefe nur Blocker.")
    (s,), zahlen = m.sammeln(tmp_path, JETZT)
    assert _texte(s) == ["Erkläre mir Azure", "Gern."] and zahlen["antigravity"]["prueflaeufe"] == 1


@pytest.mark.parametrize("text", [
    f"sk-or-v1-{GEHEIM}", f"ghp_{GEHEIM}", f"Authorization: Bearer {GEHEIM}", f"OPENROUTER_API_KEY={GEHEIM}",
    f'"password": "{GEHEIM}"', f"Passwort: {GEHEIM}", GEHEIM * 2, " ".join([GEHEIM[:4]] * 16),
    f"https://nutzer:{GEHEIM}@example.org/x",
    f"-----BEGIN PRIVATE KEY-----\n{GEHEIM}\n-----END PRIVATE KEY-----",  # pii-schranke: erlaubt
    f"-----BEGIN RSA PRIVATE KEY-----\n{GEHEIM}\nabgeschnitten",  # pii-schranke: erlaubt
    f"-----BEGIN PGP PRIVATE KEY BLOCK-----\n{GEHEIM}\n-----END PGP PRIVATE KEY BLOCK-----",  # pii-schranke: erlaubt
    f'\\"password\\": \\"{GEHEIM}\\"', f"AccountKey={GEHEIM}==", f"MASTER_KEY={GEHEIM}", f"redis://:{GEHEIM}@host:6379",
    f"Authorization: Token {GEHEIM}", f"--password {GEHEIM}", f"--token '{GEHEIM}'", f"curl -u name:{GEHEIM} x",
    f"https://api.telegram.org/bot123456789:{GEHEIM}/getMe", f"hf_{GEHEIM}", "PIN: 4829", "Die PIN ist 4829",
])
def test_zugangsdaten_verschwinden(m, text):
    sauber, anzahl = m.bereinigen(f"Vorher {text} nachher")
    assert GEHEIM[:4] not in sauber and "4829" not in sauber and anzahl >= 1 and sauber.startswith("Vorher")


def test_normaler_text_bleibt(m):
    text = "Das Token-Limit ist erreicht. Commit 05777f00, Issue #653, Uhrzeit: 18:21."
    assert m.bereinigen(text) == (text, 0)


def test_titel_wird_vor_dem_kuerzen_bereinigt_und_halbe_emojis_stoeren_nicht(m, tmp_path):
    frage = "Nimm bitte für die Verbindung zum Testserver im Büro dies: password: \"" + GEHEIM + "\" \ud83d"
    _datei(tmp_path / "h/.claude/projects/p/s1.jsonl", [json.dumps(_c("user", frage, 1)), _c("assistant", _text("Ok."), 2)])
    assert m.main(["--heim", str(tmp_path / "h"), "--ziel", str(tmp_path / "z"), "--schreiben"]) == 0
    assert GEHEIM[:4] not in gzip.decompress((tmp_path / "z" / m.PAKET).read_bytes()).decode("utf-8")


def test_lange_zeichenketten_bremsen_nicht(m):
    import time
    start = time.perf_counter()
    m.bereinigen("a1-" * 100_000)
    assert time.perf_counter() - start < 5


def test_schreiben_nur_auf_wunsch_und_nie_ins_repo(m, tmp_path, capsys):
    heim, ziel = tmp_path / "h", tmp_path / "ziel"
    _datei(heim / ".claude/projects/p/s1.jsonl", CLAUDE)
    ruf = ["--heim", str(heim), "--ziel", str(ziel)]
    assert m.main(ruf) == 0 and not ziel.exists()
    assert m.main([*ruf, "--schreiben"]) == 0
    assert [json.loads(z)["id"] for z in gzip.decompress((ziel / m.PAKET).read_bytes()).decode("utf-8").splitlines()] == ["claude-code:s1"]
    assert os.listdir(ziel) == [m.PAKET]
    aus = capsys.readouterr()
    assert "Knopf" not in aus.out + aus.err and str(tmp_path) not in aus.out + aus.err
    (tmp_path / "repo/.git").mkdir(parents=True)
    assert m.main(["--heim", str(heim), "--ziel", str(tmp_path / "repo/x"), "--schreiben"]) == 2
    assert m.main(["--heim", str(tmp_path / "leer"), "--ziel", str(ziel)]) == 3
