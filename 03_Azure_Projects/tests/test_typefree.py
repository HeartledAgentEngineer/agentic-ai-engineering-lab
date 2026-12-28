"""typeFREE (Diktat): Server und Client offline — Azure-SDK und HTTP als Attrappen."""

from __future__ import annotations

import base64
import io

import httpx
import pytest
from fastapi.testclient import TestClient

from shared_core import azure_free_core as core
from TypeFree.client import app as client_app
from TypeFree.server import main as typefree

WAV_ATTRAppe = b"RIFF$\x00\x00\x00WAVEfmt " + b"\x00" * 16
PNG_ATTRAppe = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16

# Fachverhalten bei lokal geöffnetem Server; die Anmeldung prüft tests/test_auth.py.
pytestmark = pytest.mark.usefixtures("lokal_offen")


class Aufnahme:
    """Hält den letzten httpx.post-Aufruf eines Clients fest (statt Netz)."""

    def __init__(self, antwort: httpx.Response):
        self.antwort = antwort
        self.url = None
        self.kwargs: dict = {}

    def __call__(self, url, **kwargs):
        self.url, self.kwargs = url, kwargs
        return self.antwort


# ── Server ───────────────────────────────────────────────────────────────────


def test_typefree_transcribe_liefert_rohtext(monkeypatch):
    monkeypatch.setattr(core, "transcribe_audio_azure", lambda pfad, **kw: "Hallo aus Azure")
    with TestClient(typefree.app) as client:
        antwort = client.post("/api/v1/transcribe", files={"audio": ("probe.wav", WAV_ATTRAppe, "audio/wav")})
    assert antwort.status_code == 200
    assert antwort.json()["text"] == "Hallo aus Azure"


def test_typefree_transcribe_ohne_datei_ist_422():
    with TestClient(typefree.app) as client:
        antwort = client.post("/api/v1/transcribe", data={"language": "de-DE"})
    assert antwort.status_code == 422


def test_typefree_diktat_glaettet(monkeypatch):
    monkeypatch.setattr(core, "transcribe_audio_azure", lambda pfad, **kw: "Ähm also der Test läuft")

    async def falsche_glaettung(text, *, context="", provider=None, env=None):
        assert text == "Ähm also der Test läuft"
        return core.SmoothResult(
            text="Der Test läuft.", provider="openrouter", model="deepseek/deepseek-v4.1-flash-1214", is_fallback=True
        )

    monkeypatch.setattr(core, "smooth_dictation_text", falsche_glaettung)
    with TestClient(typefree.app) as client:
        antwort = client.post("/api/v1/dictate", files={"audio": ("probe.wav", WAV_ATTRAppe, "audio/wav")})
    daten = antwort.json()
    assert antwort.status_code == 200
    assert daten["geglaettet"] is True
    assert daten["text"] == "Der Test läuft."
    assert daten["ausweichweg"] is True


def test_typefree_diktat_ohne_glaettung_liefert_rohtext(monkeypatch):
    monkeypatch.setattr(core, "transcribe_audio_azure", lambda pfad, **kw: "roher Text")

    async def kaputte_glaettung(*args, **kwargs):
        raise core.LlmUnavailableError("kein LLM-Weg konfiguriert")

    monkeypatch.setattr(core, "smooth_dictation_text", kaputte_glaettung)
    with TestClient(typefree.app) as client:
        antwort = client.post("/api/v1/dictate", files={"audio": ("probe.wav", WAV_ATTRAppe, "audio/wav")})
    daten = antwort.json()
    assert antwort.status_code == 200
    assert daten["geglaettet"] is False
    assert daten["text"] == "roher Text"
    assert "Glättung nicht möglich" in daten["hinweis"]


def test_typefree_konfigurationsfehler_ist_503(monkeypatch):
    def kaputt(pfad, **kw):
        raise core.ConfigurationError("AZURE_SPEECH_REGION fehlt")

    monkeypatch.setattr(core, "transcribe_audio_azure", kaputt)
    with TestClient(typefree.app) as client:
        antwort = client.post("/api/v1/transcribe", files={"audio": ("probe.wav", WAV_ATTRAppe, "audio/wav")})
    assert antwort.status_code == 503


# ── Client ───────────────────────────────────────────────────────────────────


def test_client_schickt_wav_und_zeigt_text(monkeypatch, tmp_path, capsys):
    wav = tmp_path / "probe.wav"
    wav.write_bytes(WAV_ATTRAppe)
    post = Aufnahme(
        httpx.Response(
            200,
            json={"rohtext": "hallo welt", "text": "Hallo Welt.", "geglaettet": True, "provider": "attrappe", "model": "m"},
        )
    )
    monkeypatch.setattr(client_app.httpx, "post", post)
    assert client_app.main(["--datei", str(wav), "--server", "http://test:1"]) == 0
    assert post.url == "http://test:1/api/v1/dictate"
    assert post.kwargs["files"]["audio"][1] == WAV_ATTRAppe
    assert post.kwargs["headers"] == {}  # ohne ENTRA_* kein Token
    assert "Hallo Welt." in capsys.readouterr().out


def test_client_sendet_entra_token(monkeypatch, tmp_path):
    wav = tmp_path / "probe.wav"
    wav.write_bytes(WAV_ATTRAppe)
    post = Aufnahme(httpx.Response(200, json={"rohtext": "a", "text": "a"}))
    monkeypatch.setattr(client_app.httpx, "post", post)
    monkeypatch.setattr(client_app, "auth_kopf", lambda: {"Authorization": "Bearer t"})
    assert client_app.main(["--datei", str(wav)]) == 0
    assert post.kwargs["headers"] == {"Authorization": "Bearer t"}


def test_client_meldet_serverfehler(monkeypatch, tmp_path):
    wav = tmp_path / "probe.wav"
    wav.write_bytes(WAV_ATTRAppe)
    monkeypatch.setattr(client_app.httpx, "post", Aufnahme(httpx.Response(401, text="Entra-Token fehlt")))
    assert client_app.main(["--datei", str(wav)]) == 1


def test_typefree_smooth_glaettet_text(monkeypatch):
    """Codex R9-7: /api/v1/smooth liefert das Glättungsergebnis samt Weg und Modell."""
    aufrufe = []

    async def falsche_glaettung(text, context=""):
        aufrufe.append((text, context))
        return core.SmoothResult(text="Hallo, Welt.", provider="github_azure", model="gpt-4o-mini", is_fallback=False)

    monkeypatch.setattr(core, "smooth_dictation_text", falsche_glaettung)
    with TestClient(typefree.app) as client:
        antwort = client.post("/api/v1/smooth", json={"text": "hallo welt", "context": "Mail"})
    assert antwort.status_code == 200
    daten = antwort.json()
    assert daten["text"] == "Hallo, Welt."
    assert daten["provider"] == "github_azure"
    assert daten["ausweichweg"] is False
    assert aufrufe == [("hallo welt", "Mail")]


def test_typefree_smooth_ohne_llm_ist_502_ohne_fremdtext(monkeypatch):
    async def kein_llm(text, context=""):
        raise core.LlmUnavailableError("Alle LLM-Wege gescheitert: github_azure: AuthenticationError (HTTP 401)")

    monkeypatch.setattr(core, "smooth_dictation_text", kein_llm)
    with TestClient(typefree.app) as client:
        antwort = client.post("/api/v1/smooth", json={"text": "hallo welt"})
    assert antwort.status_code == 502
    assert antwort.json()["detail"] == "Azure-Aufruf fehlgeschlagen (LlmUnavailableError)."


def test_typefree_smooth_nur_leerzeichen_ist_422():
    """R10: reine Leerzeichen sind ein Eingabefehler (422), kein 500 aus dem Kern."""
    with TestClient(typefree.app) as client:
        antwort = client.post("/api/v1/smooth", json={"text": "   "})
    assert antwort.status_code == 422


class _WinFunktion:
    """Nachgebaute Windows-API-Funktion: zeichnet Aufrufe auf, nimmt argtypes/restype an."""

    def __init__(self, protokoll, name, ergebnis):
        self.protokoll, self.name, self.ergebnis = protokoll, name, ergebnis

    def __call__(self, *args):
        self.protokoll.append((self.name, args))
        return self.ergebnis(*args) if callable(self.ergebnis) else self.ergebnis


def _windows_attrappe(monkeypatch, *, setzen_gelingt):
    import ctypes
    from types import SimpleNamespace

    puffer = ctypes.create_string_buffer(256)
    protokoll: list = []

    def f(name, ergebnis):
        return _WinFunktion(protokoll, name, ergebnis)

    kern = SimpleNamespace(
        GlobalAlloc=f("GlobalAlloc", 111),
        GlobalLock=f("GlobalLock", ctypes.addressof(puffer)),
        GlobalUnlock=f("GlobalUnlock", 1),
        GlobalFree=f("GlobalFree", 0),
    )
    user = SimpleNamespace(
        CreateWindowExW=f("CreateWindowExW", 222),
        DestroyWindow=f("DestroyWindow", 1),
        OpenClipboard=f("OpenClipboard", 1),
        EmptyClipboard=f("EmptyClipboard", 1),
        SetClipboardData=f("SetClipboardData", 333 if setzen_gelingt else 0),
        CloseClipboard=f("CloseClipboard", 1),
    )
    monkeypatch.setattr(client_app.ctypes, "windll", SimpleNamespace(kernel32=kern, user32=user), raising=False)
    return protokoll, puffer


def test_zwischenablage_hat_besitzerfenster_und_gibt_speicher_ab(monkeypatch):
    """R10-6: OpenClipboard mit eigenem Fenster, nicht NULL; Speicher gehört danach der Zwischenablage."""
    protokoll, puffer = _windows_attrappe(monkeypatch, setzen_gelingt=True)
    client_app._in_zwischenablage("Hallo")
    namen = [name for name, _ in protokoll]
    assert ("OpenClipboard", (222,)) in protokoll
    assert "GlobalFree" not in namen
    assert namen[-1] == "DestroyWindow"
    assert puffer.raw[:12] == "Hallo\0".encode("utf-16-le")


def test_zwischenablage_gibt_speicher_bei_fehler_frei(monkeypatch):
    protokoll, _ = _windows_attrappe(monkeypatch, setzen_gelingt=False)
    with pytest.raises(RuntimeError, match="SetClipboardData"):
        client_app._in_zwischenablage("Hallo")
    assert ("GlobalFree", (111,)) in protokoll
    assert ("CloseClipboard", ()) in protokoll


def test_zwischenablage_ohne_fenster_bricht_vor_dem_leeren_ab(monkeypatch):
    """R11-2: Ohne Besitzerfenster wird die Zwischenablage nicht geöffnet (und nicht geleert)."""
    protokoll, _ = _windows_attrappe(monkeypatch, setzen_gelingt=True)
    client_app.ctypes.windll.user32.CreateWindowExW.ergebnis = 0
    with pytest.raises(RuntimeError, match="Fenster"):
        client_app._in_zwischenablage("Hallo")
    namen = [name for name, _ in protokoll]
    assert "OpenClipboard" not in namen
    assert "EmptyClipboard" not in namen
    assert ("GlobalFree", (111,)) in protokoll


@pytest.mark.parametrize("text", ["\x1c", "\u2028", " \t\n"])
def test_typefree_smooth_sonderleerzeichen_ist_422(text):
    """R11-3: alles, was str.strip() als leer ansieht, ist 422."""
    with TestClient(typefree.app) as client:
        antwort = client.post("/api/v1/smooth", json={"text": text})
    assert antwort.status_code == 422


def test_typefree_transcribe_anmeldefehler_ist_502_ohne_sdk_text(monkeypatch):
    """R11-1: scheitert die Entra-Anmeldung für Speech, gibt es 502 ohne SDK-Text."""

    class Anmeldung:
        def get_token(self, scope):
            raise RuntimeError("ClientAuthenticationError: secret=geheim123")

    monkeypatch.setenv("AZURE_SPEECH_REGION", "swedencentral")
    monkeypatch.setenv("AZURE_SPEECH_RESOURCE_ID", "/subscriptions/x/resourceGroups/y")
    monkeypatch.setattr(core, "_import_speechsdk", lambda: object())
    monkeypatch.setattr(core, "get_default_credential", lambda: Anmeldung())
    with TestClient(typefree.app) as client:
        antwort = client.post("/api/v1/transcribe", files={"audio": ("a.wav", WAV_ATTRAppe, "audio/wav")})
    assert antwort.status_code == 502
    assert "geheim123" not in antwort.text
    assert antwort.json()["detail"] == "Azure-Aufruf fehlgeschlagen (AzureFreeCoreError)."


def test_typefree_aufraeumen_laeuft_nicht_in_der_ereignisschleife(monkeypatch):
    """R14-2: das Löschen der Temp-WAV (bis ~3 s Wiederholungen) läuft über den Thread-Pool."""
    ueber_pool = []
    echter_pool = typefree.run_in_threadpool

    async def pool_merken(funktion, *args, **kwargs):
        ueber_pool.append(funktion)
        return await echter_pool(funktion, *args, **kwargs)

    monkeypatch.setattr(typefree, "run_in_threadpool", pool_merken)
    monkeypatch.setattr(core, "transcribe_audio_azure", lambda *a, **kw: "Text")
    with TestClient(typefree.app) as client:
        antwort = client.post("/api/v1/transcribe", files={"audio": ("a.wav", b"RIFF", "audio/wav")})
    assert antwort.status_code == 200
    assert typefree._tempdatei_entfernen in ueber_pool
