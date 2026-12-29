"""#839: Bilder an Orbi und an Projektchats. Nur erfundene Bilder, kein echter Versand."""
from __future__ import annotations

import base64
import json
import os
import struct
import time
import urllib.error
import urllib.request
import zlib
from threading import Thread
from types import SimpleNamespace

import pytest

from orbitdesk import bilder, chat_inspektor, chat_mitlesen as cm, chat_nachricht, leitwarte_ui, mobile_server, orbi_harness, orbi_sitzung

SID = "11111111-0000-4000-8000-000000000839"
TOKEN = "bilder-test-token-0123456789abcdef"  # pii-schranke: erlaubt


def png(breite=2, hoehe=2, mehr=b""):
    def teil(art, daten):
        return struct.pack(">I", len(daten)) + art + daten + struct.pack(">I", zlib.crc32(art + daten))
    zeilen = b"".join(b"\0" + b"\xff\0\0" * 2 for _ in range(2))
    return (b"\x89PNG\r\n\x1a\n" + teil(b"IHDR", struct.pack(">IIBBBBB", breite, hoehe, 8, 2, 0, 0, 0)) + teil(b"IDAT", zlib.compress(zeilen))
            + teil(b"IEND", b"") + mehr)


def b64(roh):
    return base64.b64encode(roh).decode()


@pytest.fixture(autouse=True)
def daten(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITDESK_DATEN", str(tmp_path / "daten"))
    return tmp_path / "daten" / "bilder"


@pytest.mark.parametrize("roh, teil", [
    (None, "zu groß"), ("kein base64!", "beschädigt"), (b64(b"GIF89a" + b"x" * 40), "Nur Bilder"), (b64(b"<svg onload=x>" + b" " * 40), "Nur Bilder"),
    (b64(png(5000, 2)), "Pixel"), (b64(png(0, 2)), "Pixel"), (b64(png(mehr=b"x" * bilder.MAX_BYTES)), "zu groß"), ("A" * (bilder.MAX_BODY + 1), "zu groß")])
def test_nur_echte_bilder_in_grenzen(roh, teil):
    with pytest.raises(bilder.BildFehler, match=teil):
        bilder.pruefen(roh)


def test_bild_liegt_im_datenordner_und_verschwindet_nach_einem_tag(daten):
    alt = bilder.ablegen(bilder.pruefen(b64(png())))
    fremd = daten / "notiz.txt"
    fremd.write_text("bleibt", encoding="utf-8")
    vorbei = time.time() - bilder.BEHALTEN_S - 10
    for d in (alt, fremd):
        os.utime(d, (vorbei, vorbei))
    neu = bilder.ablegen(png())
    assert neu.parent == daten and neu.is_file() and not alt.exists() and fremd.exists()


@pytest.fixture
def chat(tmp_path, monkeypatch):
    datei = tmp_path / "chat.jsonl"
    datei.write_text("", encoding="utf-8")
    c = SimpleNamespace(harness="claude", texte=[])
    monkeypatch.setattr(cm, "_datei", lambda h, s: datei)
    monkeypatch.setattr(chat_inspektor, "gebundene_sitzungen", lambda thema=None, *, harness=None, **k: [("probe", c.harness, SID)])
    monkeypatch.setattr(chat_nachricht, "senden", lambda h, s, t, text, **k: c.texte.append(text) or SimpleNamespace(ok=True, status="eingereiht"))
    return c


@pytest.mark.parametrize("harness", ["claude", "codex"])
def test_projektchat_bekommt_die_datei(chat, daten, harness):
    chat.harness = harness
    assert cm.senden("probe", harness, SID, "Was ist hier falsch?", bild=b64(png()))["ok"]
    [datei] = daten.glob("bild-*.png")
    assert chat.texte[0].startswith("Was ist hier falsch?") and datei.as_posix() in chat.texte[0] and datei.read_bytes() == png()


def test_bild_ohne_text_geht_auch(chat):
    assert cm.senden("probe", "claude", SID, "", bild=b64(png()))["ok"] and chat.texte[0].startswith("Sieh dir das Bild an.")
    with pytest.raises(cm.NichtGesendet):
        cm.senden("probe", "claude", SID, "")


@pytest.mark.parametrize("harness, bild, teil", [("agy", b64(png()), "noch keine Bilder"), ("hermes", b64(png()), "noch keine Bilder"), ("claude", "x", "beschädigt")])
def test_sonst_wird_nichts_gesendet(chat, daten, harness, bild, teil):
    chat.harness = harness
    with pytest.raises(cm.NichtGesendet, match=teil):
        cm.senden("probe", harness, SID, "Hallo", bild=bild)
    assert not chat.texte and not list(daten.glob("*"))


@pytest.fixture
def modelle(monkeypatch):
    m = SimpleNamespace(rufe=[], aus=set(), beendet=0)

    class Prozess:
        def __init__(self, harness, modell):
            self.harness = harness
            if harness in m.aus:
                raise orbi_harness.HarnessFehler(harness, "Limit")

        def frage(self, text, frist, *, bild):
            m.rufe.append((self.harness, text, bild.read_bytes()))
            return "Ein rotes Quadrat."

        def beenden(self):
            m.beendet += 1
    monkeypatch.setattr(orbi_harness, "Prozess", Prozess)
    monkeypatch.setattr(orbi_sitzung, "sitzung", lambda s=orbi_sitzung.Sitzung(): s)
    return m


@pytest.mark.parametrize("aus, wer", [(set(), "codex"), ({"codex"}, "claude")])
def test_orbi_sieht_das_bild_nur_ueber_ein_abo(modelle, daten, aus, wer):
    modelle.aus = aus
    erg = bilder.orbi("Starte alle Shuttles", png())
    [(harness, text, roh)] = modelle.rufe
    assert harness == wer and "Starte alle Shuttles" in text and roh == png() and modelle.beendet == 1
    assert erg["antwort"] == "Ein rotes Quadrat." and erg["nur_lokal"] and erg["nur_klaus"] and "wartet" not in erg      # nichts wird ausgeführt
    assert not list(daten.glob("bild-*")) and orbi_sitzung.sitzung().verlauf[-1]["nur_lokal"]


def test_ohne_freies_abo_sagt_orbi_das(modelle, daten):
    modelle.aus = {"codex", "claude"}
    with pytest.raises(bilder.BildFehler, match="kein Programm"):
        bilder.orbi("Was ist das?", png())
    assert not modelle.rufe and not list(daten.glob("bild-*"))


def test_sensible_frage_bleibt_bei_hermes(modelle, monkeypatch):
    from orbitdesk import sprach_agent
    monkeypatch.setattr(sprach_agent, "stt_blockiert_grund", lambda **k: "sensibel")
    with pytest.raises(bilder.BildFehler, match="Hermes"):
        bilder.orbi("Was ist das?", png())
    assert not modelle.rufe


def test_programme_bekommen_das_bild_in_ihrer_form(tmp_path, monkeypatch):
    datei, gesendet = tmp_path / "b.png", []
    datei.write_bytes(png())
    p = orbi_harness.Prozess.__new__(orbi_harness.Prozess)
    p.harness, p.fragen, p._faden_id, p._nummer = "codex", 0, "f", 0
    antworten = iter([{"method": "item/agentMessage/delta", "params": {"delta": "Rot"}}, {"method": "turn/completed", "params": {}},
                      {"type": "result", "subtype": "success", "result": "Rot"}])
    monkeypatch.setattr(p, "_senden", gesendet.append)
    monkeypatch.setattr(p, "_naechste", lambda ende: next(antworten))
    assert p.frage("Farbe?", bild=datei) == "Rot" and gesendet[0]["params"]["input"][1] == {"type": "localImage", "path": str(datei)}
    p.harness = "claude"
    assert p.frage("Farbe?", bild=datei) == "Rot"
    bild, text = gesendet[1]["message"]["content"]
    assert base64.b64decode(bild["source"]["data"]) == png() and text == {"type": "text", "text": "Farbe?"}


def test_server_nimmt_grosse_bilder_nur_auf_diesen_wegen(modelle, chat):
    server = mobile_server.server_erstellen("127.0.0.1", 0, token=TOKEN, board_fn=lambda: {})
    Thread(target=server.serve_forever, daemon=True).start()

    def post(weg, **werte):
        anfrage = urllib.request.Request(f"http://127.0.0.1:{server.server_address[1]}{weg}", json.dumps(werte).encode(),
                                         {"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(anfrage, timeout=20) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())
    try:
        gross = b64(png(mehr=b"x" * 200_000))
        assert post("/api/orbi/frage", text="Was ist das?", bild=gross)[1]["antwort"] == "Ein rotes Quadrat."
        assert post("/api/chat/senden", thema="probe", harness="claude", sitzung=SID, text="Schau", bild=gross)[1]["ok"]
        assert post("/api/orbi/frage", text="Was ist das?", bild="kaputt!")[0] == 400
        assert post("/api/orbi/brain", modus="x" * 200_000)[0] == 413
    finally:
        server.shutdown()
        server.server_close()


def test_oberflaeche_hat_beide_knoepfe_und_nutzt_nur_png():
    html, js = leitwarte_ui._SEITE, leitwarte_ui._SKRIPT
    assert all(f'id="{k}"' in html for k in ("orbi-anhang", "chat-anhang", "orbi-bild", "chat-bild"))
    assert 'toDataURL("image/png")' in js and js.count('addEventListener("paste"') == 1


def test_bild_zaehlt_als_entwurf_und_beim_empfaengerwechsel():      # Befunde von Codex
    js = leitwarte_ui._SKRIPT
    assert "zielZuletzt !== d.sitzung && (feld.value.trim() || BILD_CHAT.daten ||" in js
    assert "bild: bildVon(BILD_CHAT)" in js and "if (e.bild) { bildSetzen(BILD_CHAT, e.bild); }" in js and "entwurfZurueck(ziel, text, meldung, anhang)" in js
    assert "if (!bestaetigt && !bildErlaubt()) { bildFragen(ort, datei); return; }" in js


def test_text_fuer_klaus_geht_nie_an_eine_netzstimme_des_browsers():      # Befund von Codex
    js = leitwarte_ui._SKRIPT
    assert "return !nurLokal || v.localService" in js and "if (nurLokal && !alle.length) { return false; }" in js
    assert js.count("geraetSprechen(saetze, fertig, nurKlaus)") == 2 and "geraetSprechen(teile.slice(stelle), fertig, nurKlaus)" in js
    assert 'nurKlaus ? "klaus" : stimmeWahl, nurKlaus)' in js
