"""Offline-Tests für azure_free_core — kein Netz, kein Azure-Konto nötig."""

from __future__ import annotations

import asyncio
import xml.etree.ElementTree as ET
from types import SimpleNamespace

import pytest

from shared_core import azure_free_core as core


# ── SSML (Modul 2) ───────────────────────────────────────────────────────────


def test_ssml_ist_wohlgeformtes_xml_mit_stimme_und_tempo():
    ssml = core.build_ssml("Hallo Welt", voice="de-DE-ConradNeural", rate="+20%")
    wurzel = ET.fromstring(ssml)  # wirft bei ungültigem XML
    assert wurzel.tag == f"{{{core.SSML_NAMESPACE}}}speak"
    stimme = wurzel.find(f"{{{core.SSML_NAMESPACE}}}voice")
    assert stimme is not None
    assert stimme.get("name") == "de-DE-ConradNeural"
    assert "rate='+20%'" in ssml
    assert "xml:lang='de-DE'" in ssml


def test_ssml_maskiert_sonderzeichen():
    ssml = core.build_ssml("Tom & Jerry <b>")
    ET.fromstring(ssml)
    assert "Tom &amp; Jerry &lt;b&gt;" in ssml
    assert "<b>" not in ssml


def test_ssml_rate_und_pitch_werden_geprueft():
    with pytest.raises(ValueError):
        core.build_ssml("Text", rate="20%")
    with pytest.raises(ValueError):
        core.build_ssml("Text", rate="schnell")
    with pytest.raises(ValueError):
        core.build_ssml("Text", pitch="+2")
    with pytest.raises(ValueError):
        core.build_ssml("   ")


def test_ssml_pitch_optional():
    ohne = core.build_ssml("Hallo")
    assert "pitch" not in ohne
    mit = core.build_ssml("Hallo", pitch="-3Hz")
    assert "pitch='-3Hz'" in mit


def test_speak_ohne_text_oder_ssml_faellt_auf():
    with pytest.raises(ValueError):
        core.speak_text_azure_ssml()


# ── OCR (Modul 3) ────────────────────────────────────────────────────────────


def test_zeilen_aus_read_ergebnis_werden_zusammengefuegt():
    ergebnis = SimpleNamespace(
        blocks=[
            SimpleNamespace(
                lines=[SimpleNamespace(text="Erste Zeile"), SimpleNamespace(text=" Zweite Zeile ")]
            ),
            SimpleNamespace(lines=[SimpleNamespace(text="Dritte")]),
        ]
    )
    assert core._read_lines_from_result(ergebnis) == "Erste Zeile\nZweite Zeile\nDritte"


def test_leeres_read_ergebnis_ergibt_leeren_text():
    assert core._read_lines_from_result(SimpleNamespace(blocks=None)) == ""
    assert core._read_lines_from_result(SimpleNamespace(blocks=[])) == ""


def test_ocr_ohne_endpunkt_meldet_konfigurationsfehler():
    with pytest.raises(core.ConfigurationError):
        core.extract_text_from_image_azure(b"\x89PNG", env={})


def test_ocr_mit_leeren_bilddaten_faellt_auf():
    with pytest.raises(ValueError):
        core.extract_text_from_image_azure(b"", env={"AZURE_VISION_ENDPOINT": "https://beispiel"})


# ── STT (Modul 1) ────────────────────────────────────────────────────────────


def test_transcribe_braucht_genau_eine_quelle():
    with pytest.raises(ValueError):
        core.transcribe_audio_azure()
    with pytest.raises(ValueError):
        core.transcribe_audio_azure("datei.wav", use_default_microphone=True)


def test_transcribe_ohne_region_meldet_konfigurationsfehler():
    with pytest.raises(core.ConfigurationError):
        core.transcribe_audio_azure("datei.wav", env={})


# ── Glättung (Modul 4) ───────────────────────────────────────────────────────


def test_provider_reihenfolge_standard_und_wahl():
    assert core.provider_order(None, {}) == ["github_azure", "openrouter", "azure_foundry"]
    assert core.provider_order(None, {"LLM_PROVIDER": "openrouter"}) == [
        "openrouter",
        "github_azure",
        "azure_foundry",
    ]
    assert core.provider_order("azure_foundry", {})[0] == "azure_foundry"


def test_provider_reihenfolge_lehnt_unbekanntes_ab():
    with pytest.raises(core.ConfigurationError):
        core.provider_order(None, {"LLM_PROVIDER": "quatsch"})


def test_provider_verfuegbarkeit():
    assert core.provider_available("github_azure", {"GITHUB_TOKEN": "t"})
    assert not core.provider_available("github_azure", {})
    assert core.provider_available("openrouter", {"OPENROUTER_API_KEY": "k"})
    assert core.provider_available(
        "azure_foundry", {"AZURE_FOUNDRY_ENDPOINT": "https://x", "AZURE_FOUNDRY_DEPLOYMENT": "d"}
    )
    assert not core.provider_available("azure_foundry", {"AZURE_FOUNDRY_ENDPOINT": "https://x"})
    with pytest.raises(core.ConfigurationError):
        core.provider_available("unbekannt", {})


def test_plausibilitaet_kurzer_text_und_kuerzung():
    assert core.smoothing_plausible("Kurzer Text.", "Kurz.")
    lang = "wort " * 60
    assert core.smoothing_plausible(lang, lang[: int(len(lang) * 0.7)])
    assert not core.smoothing_plausible(lang, lang[: int(len(lang) * 0.3)])
    assert not core.smoothing_plausible(lang, "")


def test_auftragstext_mit_und_ohne_kontext():
    mit = core._build_user_prompt("Rohtext hier", "Vorheriger Kontext")
    assert "NICHT wiederholen" in mit
    assert "Rohtext hier" in mit
    assert "Vorheriger Kontext" in mit
    ohne = core._build_user_prompt("Rohtext hier", "")
    assert ohne.startswith("Bereinige diesen gesprochenen Text:")


def test_smooth_lehnt_leeren_text_ab():
    with pytest.raises(ValueError):
        asyncio.run(core.smooth_dictation_text("   "))


def test_smooth_ohne_zugangsdaten_meldet_unverfuegbar():
    with pytest.raises(core.LlmUnavailableError):
        asyncio.run(core.smooth_dictation_text("Ein Satz zum Glätten.", env={}))


# ── Auth-Weiche ──────────────────────────────────────────────────────────────


def test_auth_modus_standard_ist_entra_auch_mit_schluessel():
    """Vorgabe 16.11.2026: Anmeldung über Entra ID, nicht über Schlüssel."""
    assert core.choose_auth_mode("vision", {}) == "entra"
    for dienst, var in (("speech", "AZURE_SPEECH_KEY"), ("vision", "AZURE_VISION_KEY"), ("foundry", "AZURE_FOUNDRY_KEY")):
        assert core.choose_auth_mode(dienst, {var: "k"}) == "entra"
        assert core.choose_auth_mode(dienst, {var: "k", "AZURE_AUTH_MODE": "auto"}) == "entra"
        assert core.choose_auth_mode(dienst, {var: "k", "AZURE_AUTH_MODE": "entra"}) == "entra"


def test_auth_modus_key_nur_bei_ausdruecklichem_schalter():
    assert core.choose_auth_mode("speech", {"AZURE_AUTH_MODE": "key"}) == "key"
    assert core.choose_auth_mode("speech", {"AZURE_AUTH_MODE": " KEY "}) == "key"


def test_vision_credential_ohne_schalter_ist_default_azure_credential(monkeypatch):
    attrappe = object()
    monkeypatch.setattr(core, "get_default_credential", lambda: attrappe)
    assert core.get_credential("vision", env={"AZURE_VISION_KEY": "k"}) is attrappe


def test_auth_modus_lehnt_unbekanntes_ab():
    with pytest.raises(core.ConfigurationError):
        core.choose_auth_mode("vision", {"AZURE_AUTH_MODE": "jwt"})
    with pytest.raises(core.ConfigurationError):
        core.choose_auth_mode("unbekannt", {})


def test_end_of_stream_gilt_als_normales_dateiende():
    """Das Speech-SDK meldet das Dateiende als canceled/EndOfStream — kein Fehler."""

    class FakeReason:
        EndOfStream = "EndOfStream"

    class FakeSdk:
        CancellationReason = FakeReason

        class CancellationDetails:  # nur als Fallback-Attrappe nötig
            @staticmethod
            def from_result(_result):
                return None

            def __init__(self, _result):
                pass

    dateiende = SimpleNamespace(cancellation_details=SimpleNamespace(reason="EndOfStream", error_details=""))
    assert core._ist_dateiende(FakeSdk, dateiende) is True

    echter_fehler = SimpleNamespace(cancellation_details=SimpleNamespace(reason="Error", error_details="401"))
    assert core._ist_dateiende(FakeSdk, echter_fehler) is False

    ohne_details = SimpleNamespace(cancellation_details=None, reason="Canceled")
    assert core._ist_dateiende(FakeSdk, ohne_details) is False


# ── Codex R9: Fehlertexte und Foundry-Schlüssel ──────────────────────────────


class _HttpFehler(Exception):
    status_code = 401


def test_fehlergrund_nennt_klasse_und_status_ohne_text():
    grund = core._fehlergrund(_HttpFehler("Incorrect API key provided: sk-geheim"))
    assert grund == "_HttpFehler (HTTP 401)"
    assert "sk-geheim" not in grund


def test_smooth_gibt_anbieter_fehlertext_nicht_weiter(monkeypatch):
    async def kaputt(name, auftrag, env):
        raise _HttpFehler("Incorrect API key provided: sk-geheim")

    monkeypatch.setattr(core, "_smooth_with_provider", kaputt)
    with pytest.raises(core.LlmUnavailableError) as info:
        asyncio.run(core.smooth_dictation_text("Hallo Welt, das ist ein Test.", env={"GITHUB_TOKEN": "x"}))
    assert "sk-geheim" not in str(info.value)
    assert "HTTP 401" in str(info.value)


FOUNDRY_ENV = {
    "AZURE_FOUNDRY_ENDPOINT": "https://beispiel.services.ai.azure.com",
    "AZURE_FOUNDRY_DEPLOYMENT": "modell",
    "AZURE_FOUNDRY_KEY": "schluessel",
}


def _foundry_schluessel_bei(monkeypatch, env):
    """Startet die Foundry-Glättung mit Attrappen und liefert den verwendeten api_key."""
    benutzt = {}

    class Antwort:
        choices = [SimpleNamespace(message=SimpleNamespace(content="Geglättet."))]

    class Client:
        def __init__(self, base_url, api_key, timeout):
            benutzt["api_key"] = api_key
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

        async def _create(self, **kwargs):
            return Antwort()

        async def close(self):
            pass

    import openai

    monkeypatch.setattr(openai, "AsyncOpenAI", Client)
    monkeypatch.setattr(core, "_foundry_aad_token", lambda: "entra-token")
    asyncio.run(core._smooth_with_provider("azure_foundry", "Text", env))
    return benutzt["api_key"]


def test_foundry_nutzt_entra_trotz_gesetztem_schluessel(monkeypatch):
    """Codex R9-5: Ohne AZURE_AUTH_MODE=key bleibt ein Schlüssel ungenutzt."""
    assert _foundry_schluessel_bei(monkeypatch, dict(FOUNDRY_ENV)) == "entra-token"


def test_foundry_nutzt_schluessel_nur_im_schluesselmodus(monkeypatch):
    env = dict(FOUNDRY_ENV, AZURE_AUTH_MODE="key")
    assert _foundry_schluessel_bei(monkeypatch, env) == "schluessel"


# ── Codex R10: Vision-Fehler und Konfigurationswerte ─────────────────────────


def test_vision_fehler_wird_ohne_sdk_text_gemeldet(monkeypatch):
    """R10-3: HTTP-Fehler der Vision-SDK werden zu AzureFreeCoreError ohne Fremdtext."""
    import azure.ai.vision.imageanalysis as vision

    class KaputterClient:
        def __init__(self, endpoint, credential):
            pass

        def analyze(self, **kwargs):
            raise _HttpFehler("Access denied for key sk-geheim")

    monkeypatch.setattr(vision, "ImageAnalysisClient", KaputterClient)
    monkeypatch.setattr(core, "get_credential", lambda dienst, env=None: object())
    with pytest.raises(core.AzureFreeCoreError) as info:
        core.extract_text_from_image_azure(b"\x89PNG", env={"AZURE_VISION_ENDPOINT": "https://beispiel"})
    assert "sk-geheim" not in str(info.value)
    assert "HTTP 401" in str(info.value)
    assert info.value.__cause__ is None


@pytest.mark.parametrize(
    "aufruf",
    [
        pytest.param(lambda: core.choose_auth_mode("speech", {"AZURE_AUTH_MODE": "sk-geheim"}), id="auth-modus"),
        pytest.param(lambda: core.provider_order(None, {"LLM_PROVIDER": "sk-geheim"}), id="llm-provider"),
    ],
)
def test_konfigurationsfehler_nennt_den_wert_nicht(aufruf):
    """R10-3: ungültige Werte (vielleicht ein falsch eingetragener Schlüssel) werden nicht ausgegeben."""
    with pytest.raises(core.ConfigurationError) as info:
        aufruf()
    assert "sk-geheim" not in str(info.value)


def test_ungueltige_credential_einstellung_wird_konfigurationsfehler(monkeypatch):
    """R12-1: ValueError aus DefaultAzureCredential (mit dem Wert im Text) wird ConfigurationError ohne Wert."""
    import azure.identity

    def kaputt():
        raise ValueError("Invalid value for AZURE_TOKEN_CREDENTIALS: 'sk-geheim'")

    monkeypatch.setattr(azure.identity, "DefaultAzureCredential", kaputt)
    with pytest.raises(core.ConfigurationError) as info:
        core.get_default_credential()
    assert "sk-geheim" not in str(info.value)
    assert info.value.__cause__ is None


def test_azure_identity_protokolliert_keine_fehlertexte():
    """R12-1: azure-identity schreibt Anmeldefehler selbst ins Log; der Logger ist stumm geschaltet."""
    import logging

    assert logging.getLogger("azure.identity").getEffectiveLevel() >= logging.CRITICAL


# ── Codex R13: Foundry-Modus zuerst, Token im Hintergrund ────────────────────


def test_foundry_ungueltiger_modus_wird_auch_ohne_schluessel_abgelehnt(monkeypatch):
    env = {k: v for k, v in FOUNDRY_ENV.items() if k != "AZURE_FOUNDRY_KEY"}
    env["AZURE_AUTH_MODE"] = "irgendwas"
    with pytest.raises(core.ConfigurationError):
        _foundry_schluessel_bei(monkeypatch, env)


def test_foundry_schluesselmodus_ohne_schluessel_ist_konfigurationsfehler(monkeypatch):
    env = {k: v for k, v in FOUNDRY_ENV.items() if k != "AZURE_FOUNDRY_KEY"}
    env["AZURE_AUTH_MODE"] = "key"
    with pytest.raises(core.ConfigurationError, match="AZURE_FOUNDRY_KEY"):
        _foundry_schluessel_bei(monkeypatch, env)


def test_foundry_token_wird_ausserhalb_der_ereignisschleife_geholt(monkeypatch):
    """R13-2: der blockierende Tokenabruf läuft in einem Hilfsthread, nicht im Event-Loop-Thread."""
    import threading

    threads = {}
    monkeypatch.setattr(core, "_foundry_aad_token", lambda: threads.setdefault("token", threading.get_ident()) and "t")

    class Client:
        def __init__(self, base_url, api_key, timeout):
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

        async def _create(self, **kwargs):
            threads["loop"] = threading.get_ident()
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="Ok."))])

        async def close(self):
            pass

    import openai

    monkeypatch.setattr(openai, "AsyncOpenAI", Client)
    env = {k: v for k, v in FOUNDRY_ENV.items() if k != "AZURE_FOUNDRY_KEY"}
    asyncio.run(core._smooth_with_provider("azure_foundry", "Text", env))
    assert threads["token"] != threads["loop"]


def test_pydantic_2_ist_als_abhaengigkeit_festgelegt():
    """R13-1: field_validator braucht Pydantic 2."""
    from pathlib import Path

    anforderungen = (Path(__file__).resolve().parents[1] / "shared_core" / "requirements_azure.txt").read_text(encoding="utf-8")
    assert "pydantic>=2" in anforderungen


# ── Codex R14: Token-Zwischenspeicher threadsicher ───────────────────────────


def test_foundry_token_parallel_nur_einmal_erneuert(monkeypatch):
    """R14-1: parallele Threads erneuern den Token nur einmal und sehen ein stimmiges Paar."""
    import threading
    import time as zeit

    aufrufe = []

    class Anmeldung:
        def get_token(self, scope):
            aufrufe.append(1)
            zeit.sleep(0.05)
            return SimpleNamespace(token=f"t{len(aufrufe)}", expires_on=zeit.time() + 3600)

    monkeypatch.setattr(core, "get_default_credential", lambda: Anmeldung())
    monkeypatch.setitem(core._FOUNDRY_TOKEN, "paar", None)
    ergebnisse = []
    threads = [threading.Thread(target=lambda: ergebnisse.append(core._foundry_aad_token())) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(aufrufe) == 1
    assert set(ergebnisse) == {"t1"}


def test_foundry_token_bald_abgelaufen_wird_erneuert(monkeypatch):
    import time as zeit

    monkeypatch.setitem(core._FOUNDRY_TOKEN, "paar", ("alt", zeit.time() + 60))
    monkeypatch.setattr(
        core,
        "get_default_credential",
        lambda: SimpleNamespace(get_token=lambda scope: SimpleNamespace(token="neu", expires_on=zeit.time() + 3600)),
    )
    assert core._foundry_aad_token() == "neu"


# ── Codex R15: Stimme und Sprache im SSML ────────────────────────────────────


@pytest.mark.parametrize("stimme", ["de-DE-ConradNeural", "de-DE-Seraphina:DragonHDLatestNeural"])
def test_ssml_erlaubte_stimmen(stimme):
    assert f"name='{stimme}'" in core.build_ssml("Hallo", voice=stimme)


@pytest.mark.parametrize("stimme", ["x'/><evil/>", "a b", "", "de&DE"])
def test_ssml_ungueltige_stimme_ist_valueerror(stimme):
    with pytest.raises(ValueError, match="Stimme"):
        core.build_ssml("Hallo", voice=stimme)


def test_ssml_ungueltige_sprache_ist_valueerror():
    with pytest.raises(ValueError, match="Sprache"):
        core.build_ssml("Hallo", language="de'><x")


# ── Codex R18: Auth-Modus je Dienst ──────────────────────────────────────────


def test_dienstbezogener_modus_hat_vorrang():
    env = {"AZURE_SPEECH_AUTH_MODE": "key", "AZURE_VISION_AUTH_MODE": "key"}
    assert core.choose_auth_mode("speech", env) == "key"
    assert core.choose_auth_mode("vision", env) == "key"
    assert core.choose_auth_mode("foundry", env) == "entra"
    assert core.choose_auth_mode("speech", {"AZURE_AUTH_MODE": "key", "AZURE_SPEECH_AUTH_MODE": "entra"}) == "entra"


def test_dienstbezogener_ungueltiger_modus_wird_abgelehnt():
    with pytest.raises(core.ConfigurationError):
        core.choose_auth_mode("speech", {"AZURE_SPEECH_AUTH_MODE": "sk-geheim"})


def test_smoke_schluessel_setzt_nur_speech_und_vision():
    """--schluessel: Speech/Vision im Schlüsselmodus, Foundry unberührt; gleich in jeder Shell."""
    import importlib.util
    from pathlib import Path

    pfad = Path(__file__).resolve().parents[1] / "shared_core" / "test_smoke.py"
    spec = importlib.util.spec_from_file_location("smoke_modul_r18", pfad)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    umgebung: dict[str, str] = {}
    modul._schluesselmodus_setzen(umgebung)
    assert core.choose_auth_mode("speech", umgebung) == "key"
    assert core.choose_auth_mode("vision", umgebung) == "key"
    assert core.choose_auth_mode("foundry", umgebung) == "entra"


def test_smoke_schluessel_haelt_foundry_trotz_globalem_key_bei_entra():
    """R19: ein übrig gebliebenes AZURE_AUTH_MODE=key schaltet Foundry nicht in den Schlüsselmodus."""
    import importlib.util
    from pathlib import Path

    pfad = Path(__file__).resolve().parents[1] / "shared_core" / "test_smoke.py"
    spec = importlib.util.spec_from_file_location("smoke_modul_r19", pfad)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    umgebung = {"AZURE_AUTH_MODE": "key"}
    modul._schluesselmodus_setzen(umgebung)
    assert core.choose_auth_mode("foundry", umgebung) == "entra"
    ausdruecklich = {"AZURE_AUTH_MODE": "key", "AZURE_FOUNDRY_AUTH_MODE": "key"}
    modul._schluesselmodus_setzen(ausdruecklich)
    assert core.choose_auth_mode("foundry", ausdruecklich) == "key"


def test_smoke_schluessel_beachtet_foundry_modus_aus_der_env_datei(monkeypatch, tmp_path):
    """R20-1: AZURE_FOUNDRY_AUTH_MODE aus der .env gewinnt, weil --schluessel erst nach load_env greift."""
    import importlib.util
    import os
    from pathlib import Path

    pfad = Path(__file__).resolve().parents[1] / "shared_core" / "test_smoke.py"
    spec = importlib.util.spec_from_file_location("smoke_modul_r20", pfad)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)

    for name in ("AZURE_SPEECH_AUTH_MODE", "AZURE_VISION_AUTH_MODE", "AZURE_FOUNDRY_AUTH_MODE", "AZURE_AUTH_MODE"):
        monkeypatch.delenv(name, raising=False)
    gesehen = {}

    def load_env_attrappe(*a, **kw):
        os.environ.setdefault("AZURE_FOUNDRY_AUTH_MODE", "key")  # wie load_dotenv(override=False)
        return None

    def ende(*a, **kw):
        gesehen["foundry"] = core.choose_auth_mode("foundry")
        gesehen["speech"] = core.choose_auth_mode("speech")
        raise SystemExit(0)

    import azure_free_core as smoke_kern  # the module object test_smoke.py imports

    monkeypatch.setattr(smoke_kern, "load_env", load_env_attrappe)
    monkeypatch.setattr(modul, "pakete_pruefen", lambda: [])
    monkeypatch.setattr(smoke_kern, "extract_text_from_image_azure", ende)
    monkeypatch.setattr(smoke_kern, "speak_text_azure_ssml", ende)
    monkeypatch.setattr(smoke_kern, "smooth_dictation_text", ende)
    monkeypatch.setattr(modul, "ZUGANG_PFLICHT", [], raising=False)
    try:
        modul.main(["--schluessel"])
    except SystemExit:
        pass
    finally:
        for name in ("AZURE_SPEECH_AUTH_MODE", "AZURE_VISION_AUTH_MODE", "AZURE_FOUNDRY_AUTH_MODE"):
            os.environ.pop(name, None)
    assert gesehen.get("foundry") == "key"
    assert gesehen.get("speech") == "key"


# ── Codex R22: python-dotenv fehlt, Installationshinweis ─────────────────────


def test_load_env_ohne_dotenv_ist_konfigurationsfehler(monkeypatch, tmp_path):
    """R22-4: fehlt python-dotenv, gibt es eine klare ConfigurationError statt ModuleNotFoundError."""
    import builtins

    datei = tmp_path / ".env"
    datei.write_text("X=1\n", encoding="utf-8")
    echter_import = builtins.__import__

    def ohne_dotenv(name, *args, **kwargs):
        if name == "dotenv":
            raise ImportError("kein dotenv")
        return echter_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", ohne_dotenv)
    with pytest.raises(core.ConfigurationError, match="python-dotenv"):
        core.load_env(datei)


def test_installationshinweis_nutzt_das_projekt_venv():
    """R22-3: Paketmeldungen installieren ins .venv des Projekts, nicht global."""
    assert ".venv/Scripts/python.exe" in core._INSTALLATIONSHINWEIS
    assert "shared_core/requirements_azure.txt" in core._INSTALLATIONSHINWEIS


# ── Codex R23: Zeilenumbruch am Ende, doppelte dotenv-Meldung ────────────────


@pytest.mark.parametrize(
    "aufruf",
    [
        pytest.param({"voice": "de-DE-ConradNeural\n"}, id="stimme"),
        pytest.param({"language": "de-DE\n"}, id="sprache"),
        pytest.param({"rate": "+10%\n"}, id="tempo"),
        pytest.param({"pitch": "+2Hz\n"}, id="tonhoehe"),
    ],
)
def test_ssml_zeilenumbruch_am_ende_ist_ungueltig(aufruf):
    with pytest.raises(ValueError):
        core.build_ssml("Hallo", **aufruf)


def test_smoke_meldet_fehlendes_dotenv_nur_einmal(monkeypatch, capsys):
    """R23-1: fehlt python-dotenv, steht der Installationshinweis nur beim Paketcheck."""
    import importlib.util
    from pathlib import Path

    pfad = Path(__file__).resolve().parents[1] / "shared_core" / "test_smoke.py"
    spec = importlib.util.spec_from_file_location("smoke_modul_r23", pfad)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    import azure_free_core as smoke_kern

    def ohne_dotenv(*a, **kw):
        raise smoke_kern.ConfigurationError("Paket python-dotenv fehlt — installieren mit: " + smoke_kern._INSTALLATIONSHINWEIS)

    monkeypatch.setattr(modul, "pakete_pruefen", lambda: ["python-dotenv"])
    monkeypatch.setattr(smoke_kern, "load_env", ohne_dotenv)
    monkeypatch.setattr(smoke_kern, "smooth_dictation_text", lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("x")))
    for name in modul.ZUGANG_PFLICHT:
        monkeypatch.delenv(name, raising=False)
    modul.main([])
    ausgabe = capsys.readouterr().out
    assert ausgabe.count("requirements_azure.txt") == 1


# ── Codex R24: XML-verbotene Zeichen im Text ─────────────────────────────────


def test_ssml_entfernt_xml_verbotene_zeichen():
    import xml.dom.minidom

    ssml = core.build_ssml("Hal\x00lo\x07 Welt￾")
    assert "\x00" not in ssml and "\x07" not in ssml and "￾" not in ssml
    assert "Hallo Welt" in ssml
    xml.dom.minidom.parseString(ssml)  # gültiges XML


def test_ssml_nur_verbotene_zeichen_ist_leer():
    with pytest.raises(ValueError, match="leer"):
        core.build_ssml("\x00\x01")


def test_readfree_nullzeichen_ergibt_gueltiges_ssml(monkeypatch):
    """R24-2: ReadFree reicht kein ungültiges XML an Azure weiter."""
    import xml.dom.minidom

    from fastapi.testclient import TestClient

    from ReadFree.server import main as readfree

    gesendet = {}

    def sprich(*, ssml, play):
        gesendet["ssml"] = ssml
        return b"RIFF" + b"\0" * 100

    monkeypatch.setattr(core, "speak_text_azure_ssml", sprich)
    monkeypatch.setenv("AUTH_LOKAL_OFFEN", "1")
    from shared_core import api_common

    monkeypatch.setattr(api_common, "LOKALE_HOSTS", api_common.LOKALE_HOSTS | {"testclient"})
    with TestClient(readfree.app) as client:
        antwort = client.post("/api/v1/speak", json={"text": "Hallo\u0000Welt"})
    assert antwort.status_code == 200
    xml.dom.minidom.parseString(gesendet["ssml"])
