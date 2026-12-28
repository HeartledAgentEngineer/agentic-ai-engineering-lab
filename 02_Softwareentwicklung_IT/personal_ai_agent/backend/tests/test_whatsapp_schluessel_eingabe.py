"""Verdeckte Schluesseleingabe (Issue #734). Alle Schluessel sind erfunden."""
import importlib
import os
import sys
from pathlib import Path

import pytest

HANDY = Path(__file__).resolve().parents[2] / "tools" / "handy"
SCHLUESSEL = "0a1b2c3d" * 8
VIERER = [SCHLUESSEL[i:i + 4] for i in range(0, 64, 4)]


@pytest.fixture
def m(monkeypatch):
    monkeypatch.syspath_prepend(str(HANDY))
    return importlib.import_module("whatsapp_schluessel_eingabe")


def _lauf(m, capsys, stuecke, ablage=""):
    """``None`` in ``stuecke`` ist eine Pause, danach kommt neue Eingabe."""
    folge = list(stuecke)

    def lesen(warten):
        if not folge:
            return ""
        if folge[0] is None:
            folge.pop(0)
            return "" if warten is not None else lesen(None)
        return folge.pop(0)
    ergebnis = m.abfragen(lesen, lambda: ablage)
    aus = capsys.readouterr().out
    assert not any(v in aus for v in VIERER)
    return ergebnis, aus


def test_vier_zeilen_mit_umbruechen_und_leerzeichen(m, capsys):
    text = "\n".join(" ".join(VIERER[i:i + 4]) for i in range(0, 16, 4)) + "\n"
    assert _lauf(m, capsys, [text])[0] == SCHLUESSEL


def test_eingefuegt_in_stuecken_und_mit_terminalklammern(m, capsys):
    assert _lauf(m, capsys, ["\x1b[200~" + SCHLUESSEL[:30] + "\n", SCHLUESSEL[30:] + "\x1b[201~"])[0] == SCHLUESSEL


def test_getippt_mit_ruecktaste(m, capsys):
    getippt = SCHLUESSEL[:10] + "f\x7f" + SCHLUESSEL[10:]
    assert _lauf(m, capsys, [z for zeichen in getippt for z in (zeichen, None)])[0] == SCHLUESSEL


def test_leeres_enter_nimmt_die_zwischenablage(m, capsys):
    assert _lauf(m, capsys, ["\n"], " ".join(VIERER))[0] == SCHLUESSEL


def test_zu_kurz_zu_lang_und_fremde_zeichen_fragen_neu(m, capsys):
    ergebnis, aus = _lauf(m, capsys, ["abcd\n", None, "\n", None, SCHLUESSEL + "0", None, "xyz", None, SCHLUESSEL])
    assert ergebnis == SCHLUESSEL and aus.count("Passt nicht") == aus.count("Bitte noch einmal") > 1


def test_endet_nach_fuenf_versuchen_und_bei_abbruch(m, capsys):
    assert _lauf(m, capsys, ["\n", None] * 9)[1].count("Passt nicht") == m.VERSUCHE
    assert _lauf(m, capsys, ["\x04"])[0] == "" == _lauf(m, capsys, [])[0]


@pytest.mark.skipif(sys.platform == "win32", reason="braucht ein Terminal")
def test_am_echten_terminal_ohne_echo(m):
    import pty
    pid, fd = pty.fork()
    if pid == 0:
        sys.stdin = open(0, closefd=False)
        sys.stdout = open(1, "w", closefd=False)
        os._exit(0 if m.am_terminal() == SCHLUESSEL else 7)
    gelesen = b""
    while b"Sterne" not in gelesen:
        gelesen += os.read(fd, 4096)
    os.write(fd, "\n".join(VIERER).encode())
    try:
        while (stueck := os.read(fd, 4096)):
            gelesen += stueck
    except OSError:
        pass
    assert os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]) == 0
    assert VIERER[0].encode() not in gelesen
