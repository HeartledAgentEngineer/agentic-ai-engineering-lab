"""Plattform-Schutz und restype des Rauchtest-Skripts (Issue #238).

Der echte Rauchtest öffnet Fenster und belegt die Zwischenablage und wird hier
nicht gestartet. Geprüft wird nur, dass das Skript außerhalb von Windows sauber
abbricht, ohne `ctypes.windll` zu berühren, und dass `vordergrund_titel` dem
Aufrufmuster von `warte_auf_vordergrund` folgt (restype/argtypes gesetzt).
"""
import ctypes
import types

import pytest

import rauchtest_live


class _WindllVerbote:
    """Ersatz für `ctypes`: Jeder Zugriff auf `windll` ist ein Fehler."""

    @property
    def windll(self):
        raise AssertionError('ctypes.windll wurde berührt, obwohl sys.platform nicht win32 ist')


def test_main_meldet_fremde_plattform_ohne_windll(monkeypatch, capsys):
    monkeypatch.setattr(rauchtest_live.sys, 'platform', 'linux')
    monkeypatch.setattr(rauchtest_live, 'ctypes', _WindllVerbote())

    assert rauchtest_live.main() == 2

    fehler = capsys.readouterr().err
    assert 'Rauchtest läuft nur unter Windows (sys.platform=linux).' in fehler


class _FakeFunktion:
    """Funktionsattrappe, die `restype`/`argtypes` als Attribute annimmt."""

    def __init__(self, ergebnis=None):
        self.ergebnis = ergebnis
        self.restype = None
        self.argtypes = None
        self.aufrufe = []

    def __call__(self, *argumente):
        # Typangaben im Augenblick des Aufrufs festhalten: Sie muessen VOR dem
        # Windows-Aufruf gesetzt sein, nicht erst danach (Codex-Ergebnispruefung #238).
        self.aufrufe.append({'argumente': argumente, 'restype': self.restype,
                             'argtypes': self.argtypes})
        return self.ergebnis


class _FakeUser32:
    def __init__(self):
        self.GetForegroundWindow = _FakeFunktion(ergebnis=123456)
        self.GetWindowTextW = _FakeFunktion()


class _FakeCtypes:
    """Ersatz für `ctypes`: nur `windll` ist nachgebaut, der Rest kommt echt durch."""

    def __init__(self, user32):
        self.windll = types.SimpleNamespace(user32=user32)

    def __getattr__(self, name):
        return getattr(ctypes, name)


def test_vordergrund_titel_setzt_restype_und_argtypes(monkeypatch):
    user32 = _FakeUser32()
    monkeypatch.setattr(rauchtest_live, 'ctypes', _FakeCtypes(user32))

    rauchtest_live.vordergrund_titel()

    (vordergrund,) = user32.GetForegroundWindow.aufrufe
    assert vordergrund['restype'] is ctypes.c_void_p
    (fenstertext,) = user32.GetWindowTextW.aufrufe
    assert fenstertext['argtypes'] == [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
    assert fenstertext['argumente'][0] == 123456   # Handle aus GetForegroundWindow
