"""#375: Hermes-Kosten vollständig aus dem Aufruf-Protokoll, mit Verbrauch je Chat."""
import json
import os
import shutil
import sqlite3
import subprocess
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from threading import Thread

import pytest

from orbitdesk import chat_inspektor, hermes_kosten as hk, leitwarte_ui, mobile_server

TOKEN = "kosten-test-token-0123456789abcdef"  # pii-schranke: erlaubt
JETZT = datetime(2026, 12, 22, 15, 0).astimezone()
PREISE = {"m/a": {"prompt": 1e-6, "completion": 2e-6, "cache_read": 1e-7, "cache_write": 1e-6}}


def zeile(sid, tage=0, *, art="aufruf", model="m/a", ein=1_000_000, aus=0, cache=0):
    return json.dumps({"art": art, "ts": (JETZT - timedelta(days=tage)).timestamp(), "session_id": sid, "model": model, "platform": "cli",
                       "input_tokens": ein, "output_tokens": aus, "cache_read_tokens": cache, "cache_write_tokens": 0}) + "\n"


@pytest.fixture
def quelle(tmp_path, monkeypatch):
    log, preise, db = tmp_path / "api_calls.jsonl", tmp_path / "preise.json", tmp_path / "state.db"
    log.write_text(zeile("s1") + zeile("s1", art="nebenaufruf", ein=0, aus=500_000) + zeile("s2", 3, cache=1_000_000) + zeile("s3", 21)
                   + zeile("s4", 40) + zeile("s1", art="fehler") + "kaputt\n" + zeile("s2", model="ohne/preis"), encoding="utf-8")
    preise.write_text(json.dumps({"geholt": JETZT.timestamp(), "preise": PREISE}), encoding="utf-8")
    c = sqlite3.connect(db)
    c.execute("create table sessions(id text, title text, source text, parent_session_id text)")
    c.executemany("insert into sessions values(?,?,?,?)",
                  [("s1", "Alpha bauen", "cli", None), ("s2", "Geheimes Thema", "desktop", None), ("s3", None, "cron", "s1")])
    c.commit(); c.close()
    monkeypatch.setattr(chat_inspektor, "_ist_sensibler_kontext", lambda t: "Geheim" in (t or ""))
    return hk.Kosten(log, preise, db, eigene_preise=tmp_path / "eigen.json", uhr=lambda: JETZT)


def test_summen_je_zeitraum(quelle):
    s = quelle.summen()
    assert s["heute"]["usd"] == pytest.approx(2.0) and s["heute"]["aufrufe"] == 3
    assert s["woche"]["usd"] == pytest.approx(3.1)
    assert s["monat"]["usd"] == pytest.approx(4.1)      # 1.12. ist drin, 12.11. nicht
    assert s["gesamt"]["usd"] == pytest.approx(5.1)
    assert s["heute"]["ohne_preis"] == 1


def test_chats_mit_titel_und_verborgenem_sensiblen(quelle):
    d = quelle.chats("gesamt")
    assert [c["titel"] for c in d["chats"]] == ["Alpha bauen", "Ohne Titel", "Gelöschter Chat"]
    assert d["chats"][0]["usd"] == pytest.approx(2.0) and d["chats"][0]["tokens"] == 1_500_000
    assert d["sensibel"]["anzahl"] == 1 and d["sensibel"]["usd"] == pytest.approx(1.1)
    assert "Geheim" not in json.dumps(d) and '"s2"' not in json.dumps(d)
    assert sum(c["usd"] for c in d["chats"]) + d["sensibel"]["usd"] == pytest.approx(d["summe"]["usd"])


def test_ohne_datenbank_bleibt_die_zuordnung_verborgen(quelle):
    """Lässt sich nicht prüfen, ob ein Chat sensibel ist, erscheint kein Chat einzeln."""
    quelle.db.unlink()
    d = quelle.chats("gesamt")
    assert d["chats"] == [] and d["summe"]["usd"] == pytest.approx(5.1) and "nicht lesbar" in d["hinweis"]


@pytest.mark.parametrize("eltern", ["s2", "geloescht"])
def test_unterchat_eines_sensiblen_oder_unbekannten_chats_bleibt_verborgen(quelle, eltern):
    with sqlite3.connect(quelle.db) as c:
        c.execute("update sessions set title='Harmloser Name', parent_session_id=? where id='s3'", (eltern,))
    d = quelle.chats("gesamt")
    assert "Harmloser Name" not in json.dumps(d) and d["sensibel"]["anzahl"] == 2


def test_ohne_elternspalte_erscheint_kein_chat_einzeln(quelle):
    with sqlite3.connect(quelle.db) as c:
        c.execute("alter table sessions drop column parent_session_id")
    assert quelle.chats("gesamt")["chats"] == [] and quelle.chats("gesamt")["summe"]["aufrufe"] == 6


def test_neu_begonnenes_protokoll_wird_auch_erkannt_wenn_es_groesser_ist(quelle, tmp_path):
    quelle.summen()
    neu = tmp_path / "neu.jsonl"
    neu.write_text(zeile("s1") * 20, encoding="utf-8")
    neu.replace(quelle.log)
    assert quelle.summen()["gesamt"]["aufrufe"] == 20


def test_liest_nur_neue_vollstaendige_zeilen(quelle):
    quelle.summen()
    stand = quelle._stelle
    with quelle.log.open("a", encoding="utf-8") as f:
        f.write(zeile("s1") + zeile("s1")[:30])
    assert quelle.summen()["heute"]["usd"] == pytest.approx(3.0) and quelle._stelle > stand
    with quelle.log.open("a", encoding="utf-8") as f:
        f.write(zeile("s1")[30:])
    assert quelle.summen()["heute"]["usd"] == pytest.approx(4.0)
    quelle.log.write_text(zeile("s1"), encoding="utf-8")   # neu begonnenes Protokoll
    assert quelle.summen()["gesamt"]["usd"] == pytest.approx(1.0)


def test_ohne_protokoll_keine_null_als_messwert(tmp_path):
    k = hk.Kosten(tmp_path / "x", tmp_path / "y", tmp_path / "z", eigene_preise=tmp_path / "e")
    assert k.summen() is None and k.chats("heute")["grund"]


def test_preise_werden_ohne_schluessel_geholt(quelle):
    rufe = []

    def holen(url):
        rufe.append(url)
        return {"data": [{"id": "m/a", "pricing": {"prompt": "0.000002", "completion": "0"}}]}
    assert quelle.preise_auffrischen(holen) is False and not rufe            # Hermes-Liste ist frisch
    quelle.preise_datei.unlink()
    assert quelle.preise_auffrischen(holen) is True and rufe == [hk.PREIS_URL]
    assert quelle.summen()["gesamt"]["usd"] > 0

    def kaputt(url):
        raise OSError("offline")
    quelle.eigene_preise.write_text(json.dumps({"geholt": 0, "preise": PREISE}), encoding="utf-8")
    assert quelle.preise_auffrischen(kaputt) is False                         # alte Preise bleiben nutzbar
    assert quelle.summen()["gesamt"]["usd"] == pytest.approx(5.1)


def test_route_nur_mit_token(quelle, monkeypatch):
    monkeypatch.setattr(hk, "standard", lambda: quelle)
    srv = mobile_server.server_erstellen("127.0.0.1", 0, token=TOKEN, board_fn=lambda: {})
    Thread(target=srv.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}/api/hermes/kosten?zeitraum="
        with pytest.raises(urllib.error.HTTPError) as fehler:
            urllib.request.urlopen(url + "gesamt", timeout=5)
        assert fehler.value.code == 401
        with urllib.request.urlopen(urllib.request.Request(url + "gesamt", headers={"Authorization": f"Bearer {TOKEN}"}), timeout=5) as a:
            assert len(json.loads(a.read())["chats"]) == 3
        with urllib.request.urlopen(urllib.request.Request(url + "quatsch", headers={"Authorization": f"Bearer {TOKEN}"}), timeout=5) as a:
            assert json.loads(a.read())["zeitraum"] == "woche"
    finally:
        srv.shutdown(); srv.server_close()


def test_karte_oeffnet_die_liste():
    html, js = leitwarte_ui.render_html(), leitwarte_ui.render_js()
    assert 'id="kosten-fenster"' in html and 'id="kosten-zeitraum"' in html
    assert "/api/hermes/kosten?zeitraum=" in js
    assert "Umsatzsteuer" in html and "geschätzt" in html and 'id="kosten-zeitwahl"' in html
    assert ".kont { pointer-events:auto; }" in html      # sonst faengt die Buehne jeden Tipp auf die Karte ab
    from orbitdesk.hermes_kosten import ZEITRAEUME
    assert all(f'data-zeitraum="{z}"' in html for z in ZEITRAEUME)      # jeder Zeitraum steht zur Auswahl


def test_aufschluesselung_je_modell_und_unbekanntes_bleibt_unbekannt(quelle):
    ohne = json.loads(zeile("s1", model="ohne/preis", ein=10))
    for feld in ("cache_read_tokens", "cache_write_tokens", "output_tokens"):
        ohne.pop(feld)
    luecke = json.loads(zeile("s1", ein=5, cache=20))
    luecke.pop("output_tokens")
    with quelle.log.open("a", encoding="utf-8") as f:
        f.write(json.dumps(ohne) + "\n" + json.dumps(luecke) + "\n")
    d = quelle.chats("heute")
    chat = next(c for c in d["chats"] if c["titel"] == "Alpha bauen")
    a, b = chat["je_modell"]
    assert a == {"modell": "m/a", "aufrufe": 3, "eingabe": 1_000_025, "zwischenspeicher": 20, "ausgabe": 500_000, "lueckenhaft": True,
                 "usd": pytest.approx(2.000007), "usd_eingabe": pytest.approx(1.000005), "usd_zwischenspeicher": pytest.approx(0.000002),
                 "usd_ausgabe": pytest.approx(1.0)}
    assert b == {"modell": "ohne/preis", "aufrufe": 1, "eingabe": None, "zwischenspeicher": None, "ausgabe": None, "lueckenhaft": False, "usd": None,
                 "usd_eingabe": None, "usd_zwischenspeicher": None, "usd_ausgabe": None}
    assert "ohne/preis" in json.dumps(d) and "Geheim" not in json.dumps(d)
    assert sum(m["usd"] or 0 for m in chat["je_modell"]) == pytest.approx(chat["usd"])


def test_ganze_karte_und_zeile_klappen_auf():
    js = leitwarte_ui.render_js()
    for teil in ('box.addEventListener("click", kostenOeffnen)', "Alle Chats ›", "Eingabe neu", "Zwischenspeicher", "Vor der Messung", '"unbekannt"',
                 "% des Verbrauchs in diesem Zeitraum", 'setAttribute("aria-expanded"'):
        assert teil in js, teil


def _tage(zeitraum, jetzt):
    ab, bis = hk.grenzen(zeitraum, jetzt.astimezone())
    return datetime.fromtimestamp(ab), None if bis == float("inf") else datetime.fromtimestamp(bis)


@pytest.mark.parametrize("zeitraum, jetzt, ab, bis", [
    ("letzter_monat", datetime(2027, 1, 1, 0, 5), datetime(2026, 12, 1), datetime(2027, 1, 1)),      # Jahreswechsel
    ("letzter_monat", datetime(2027, 3, 31, 9), datetime(2027, 2, 1), datetime(2027, 3, 1)),         # kurzer Februar
    ("jahr", datetime(2027, 1, 1, 0, 5), datetime(2027, 1, 1), None),
    ("letztes_jahr", datetime(2027, 1, 1, 0, 5), datetime(2026, 1, 1), datetime(2027, 1, 1)),
    ("diese_woche", datetime(2027, 1, 3, 23), datetime(2026, 12, 28), None),                          # Sonntag gehört zur Woche ab Montag
    ("letzte_woche", datetime(2027, 1, 3, 23), datetime(2026, 12, 21), datetime(2026, 12, 28)),
    ("gestern", datetime(2026, 10, 26, 8), datetime(2026, 10, 25), datetime(2026, 10, 26)),           # Tag der Zeitumstellung, 25 Stunden
    ("woche", datetime(2026, 10, 27, 8), datetime(2026, 10, 21), None),
    ("tage30", datetime(2026, 12, 30, 8), datetime(2026, 12, 1), None),
    ("tage90", datetime(2026, 12, 30, 8), datetime(2026, 10, 2), None),
    ("h24", datetime(2026, 12, 22, 15, 7), datetime(2026, 12, 21, 15, 5), None),
    ("h48", datetime(2026, 12, 22, 15, 7), datetime(2026, 12, 20, 15, 5), None),
    ("stunde", datetime(2026, 12, 22, 15, 7), datetime(2026, 12, 22, 14, 5), None),
    ("min15", datetime(2026, 12, 22, 15, 7), datetime(2026, 12, 22, 14, 50), None),
    ("std3", datetime(2026, 12, 22, 15, 7), datetime(2026, 12, 22, 12, 5), None),
    ("jahr_roll", datetime(2026, 12, 22, 15, 7), datetime(2025, 12, 23), None),
])
def test_grenzen_der_zeitraeume(zeitraum, jetzt, ab, bis):
    assert _tage(zeitraum, jetzt) == (ab, bis)


def test_karte_und_liste_nennen_dieselbe_summe(quelle):
    summen = quelle.summen()
    assert set(summen) == set(hk.ZEITRAEUME)
    for z in hk.ZEITRAEUME:
        assert quelle.chats(z)["summe"] == summen[z], z
    assert summen["h48"]["usd"] == pytest.approx(2.0) and summen["letzter_monat"]["usd"] == pytest.approx(1.0) and summen["gestern"]["aufrufe"] == 0
    with quelle.log.open("a", encoding="utf-8") as f:
        f.write(zeile("s1"))
    assert quelle.summen()["heute"]["usd"] == pytest.approx(3.0)      # gemerkte Summe wird bei neuen Zeilen verworfen


def test_chats_ohne_protokollierten_aufruf_stehen_dabei_sensible_nicht(quelle):
    with sqlite3.connect(quelle.db) as c:
        c.execute("alter table sessions add column started_at real")
        c.executemany("insert into sessions values(?,?,?,?,?)",
                      [("s8", "Alter Chat", "cli", None, (JETZT - timedelta(days=2)).timestamp()), ("s9", "Geheimer Chat", "cli", None, JETZT.timestamp())])
    d = quelle.chats("woche")
    alt = next(c for c in d["chats"] if c["titel"] == "Alter Chat")
    assert alt["aufrufe"] == 0 and alt["usd"] == 0 and alt["je_modell"] == []
    assert "Geheimer" not in json.dumps(d) and d["sensibel"]["anzahl"] == 2
    assert "Alter Chat" not in json.dumps(quelle.chats("heute")) and quelle.chats("gesamt")["seit"] == "2026-11-12"
    assert d["seit"] == ""


def test_einzelner_chat_ueber_alle_zeitraeume_sensible_nie(quelle):
    """#507: Die Einzelabfrage nennt dieselben Werte wie die Liste und verrät nichts über sensible Chats."""
    for z in hk.ZEITRAEUME:
        for c in quelle.chats(z)["chats"]:
            einer = quelle.einzeln(c["kennung"])["zeitraeume"]
            assert set(einer) == set(hk.ZEITRAEUME) and {k: einer[z][k] for k in ("usd", "tokens", "aufrufe", "je_modell")} == {k: c[k] for k in ("usd", "tokens", "aufrufe", "je_modell")}
    alpha = next(c for c in quelle.chats("gesamt")["chats"] if c["titel"] == "Alpha bauen")
    assert quelle.einzeln(alpha["kennung"])["zeitraeume"]["gestern"]["aufrufe"] == 0
    assert quelle.einzeln(quelle.kennung("s2")) is None and quelle.einzeln("000000000000") is None
    quelle.db.unlink()
    assert quelle.einzeln(alpha["kennung"]) is None


def test_eurokurs_mit_datum_oder_gar_nicht(quelle):
    antwort = "<Cube time='2026-12-22'><Cube currency='USD' rate='1.0695'/><Cube currency='JPY' rate='173.21'/></Cube>"
    rufe = []
    assert quelle.kurs() is None and quelle.chats("heute")["kurs"] is None
    assert quelle.kurs_auffrischen(lambda url: rufe.append(url) or antwort) is True and rufe == [hk.KURS_URL]
    assert quelle.kurs() == {"wert": 1.0695, "datum": "2026-12-22"} == quelle.chats("heute")["kurs"]
    assert quelle.kurs_auffrischen(lambda url: 1 / 0) is False                # Kurs von heute liegt vor: kein Abruf
    quelle.uhr = lambda: JETZT + timedelta(days=4)
    assert quelle.kurs_auffrischen(lambda url: "<html>gestört</html>") is False and quelle.kurs()["wert"] == 1.0695      # Feiertage
    quelle.uhr = lambda: JETZT + timedelta(days=hk.KURS_ALTER_TAGE + 1)
    assert quelle.kurs() is None                                               # veraltet: lieber Dollar


def test_karte_schaltet_zeitraum_und_waehrung():
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt")
    js = leitwarte_ui.render_js()
    code = "var kostenKurs = null;" + js[js.index("  function usd("):js.index("  function passt(")] + js[js.index("  var KOSTEN_AUFSCHLAG"):js.index("  function kostenModelle(")]
    code += """
      const aus = [euroUndDollar(20.51), euro(0.004)]; kostenKurs = { wert: 1.0695, datum: "2026-12-24" };
      aus.push(euroUndDollar(20.51), euro(0.004), euro(0), euro(2139), kostenBetrag(null)); console.log(JSON.stringify(aus));"""
    r = subprocess.run([node, "-"], input=code, capture_output=True, encoding="utf-8", timeout=20)
    assert r.returncode == 0, r.stderr[-800:]
    assert json.loads(r.stdout) == ["$20.51", "< $0.01", "25,48 € ($20.51)", "< 0,01 €", "0,00 €", "2.657,04 €", "unbekannt"]
    assert "orbitdesk_kostenzeitraum" in js and "ev.stopPropagation(); setzen(naechster.id" in js


@pytest.fixture
def mit_vorgeschichte(quelle):
    """Ein Chat vor dem Protokoll, zwei Aufrufe mit echter Abrechnung und der Schlüsselstand von OpenRouter (#524)."""
    c = sqlite3.connect(quelle.db)
    c.execute("drop table sessions")
    c.execute("create table sessions(id text, title text, source text, parent_session_id text, model text, started_at real, last_activity_at real, "
              "billing_provider text, input_tokens int, cache_read_tokens int, cache_write_tokens int, output_tokens int, api_call_count int, estimated_cost_usd real)")
    def tag(n):
        return (JETZT - timedelta(days=n)).timestamp()
    c.executemany("insert into sessions values(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [
        ("alt", "Früher Chat", "cli", None, "m/a", tag(80), tag(79), "openrouter", 1000, 5000, 0, 100, 7, 4.0),
        ("alt2", "Geheimes Früher", "cli", None, "m/a", tag(80), tag(78), "openrouter", 10, 0, 0, 0, 1, 1.0),
        ("azure", "Anderer Anbieter", "cli", None, "m/a", tag(80), tag(79), "azure", 10, 0, 0, 0, 1, 9.0),
        ("s1", "Alpha bauen", "cli", None, "m/a", tag(40), tag(0), "openrouter", 10, 0, 0, 0, 1, 50.0)])
    c.commit(); c.close()
    with quelle.log.open("a", encoding="utf-8") as f:
        f.write(json.dumps(dict(json.loads(zeile("s1", model="ohne/preis")), kennung="gen-1")) + "\n")
        f.write(json.dumps(dict(json.loads(zeile("s1", cache=1_000_000)), kennung="gen-2")) + "\n")
    quelle.abrechnung.write_text("zeit_utc;kosten_usd;kennung\nx;0.5;gen-1\nx;3,3;gen-2\n", encoding="utf-8")
    quelle.schluesselstand.write_text("Schluessel;Verbrauch USD\nandere;999\nHermes Agent;20,000000\n", encoding="utf-8-sig")
    os.utime(quelle.schluesselstand, (tag(41), tag(41)))      # abgelesen, bevor das Protokoll begann
    return quelle


def test_vor_der_messung_schliesst_die_luecke_zum_schluesselstand(mit_vorgeschichte):
    q = mit_vorgeschichte
    s, d = q.summen(), q.chats("gesamt")
    assert d["vorher"] == pytest.approx(15.0)      # 20 am Schlüssel, davon 4 + 1 in bekannten Chats
    assert s["gesamt"]["usd"] == pytest.approx(5.1 + 20 + 3.8) == d["summe"]["usd"]
    assert sum(c["usd"] for c in d["chats"]) + d["sensibel"]["usd"] + d["vorher"] == pytest.approx(d["summe"]["usd"])
    alt = next(c for c in d["chats"] if c["titel"] == "Früher Chat")
    assert (alt["usd"], alt["aufrufe"], alt["tokens"]) == (pytest.approx(4.0), 7, 6100)
    assert "Geheim" not in json.dumps(d)


def test_vor_der_messung_nur_in_zeitraeumen_die_alles_davor_enthalten(mit_vorgeschichte):
    q = mit_vorgeschichte
    assert {z for z in hk.ZEITRAEUME if q.chats(z)["vorher"]} == {"tage90", "jahr_roll", "jahr", "gesamt"}
    for z in hk.ZEITRAEUME:
        assert q.summen()[z]["usd"] == q.chats(z)["summe"]["usd"]


def test_abgerechnete_aufrufe_zaehlen_mit_dem_echten_betrag(mit_vorgeschichte):
    alpha = next(c for c in mit_vorgeschichte.chats("heute")["chats"] if c["titel"] == "Alpha bauen")
    je = {m["modell"]: m for m in alpha["je_modell"]}
    assert je["ohne/preis"]["usd"] == pytest.approx(0.5) and alpha["ohne_preis"] == 0
    assert je["m/a"]["usd"] == pytest.approx(2.0 + 3.3)      # 2,0 geschätzt, 3,3 statt geschätzter 1,1 abgerechnet
    assert je["m/a"]["usd_zwischenspeicher"] == pytest.approx(0.3)
    for m in je.values():
        assert m["usd_eingabe"] + m["usd_zwischenspeicher"] + m["usd_ausgabe"] == pytest.approx(m["usd"])


def test_ohne_schluesselstand_bleiben_die_alten_chats(mit_vorgeschichte):
    mit_vorgeschichte.schluesselstand.unlink()
    d = mit_vorgeschichte.chats("gesamt")
    assert d["vorher"] == 0 and any(c["titel"] == "Früher Chat" for c in d["chats"])


def ablesen(q, usd, zeit, **mehr):
    q.verbrauch_datei.write_text(json.dumps({"verbrauch_usd": usd, "zeit": zeit, **mehr}), encoding="utf-8")


def test_laufender_abgleich_zeigt_was_noch_keinem_chat_gehoert(mit_vorgeschichte):
    q = mit_vorgeschichte
    vorher, jetzt = q.summen()["gesamt"]["usd"], q.uhr().timestamp()
    assert q.chats("gesamt")["abgleich"] is None
    ablesen(q, vorher + 2.5, jetzt)
    d = q.chats("gesamt")
    assert d["abgleich"]["offen"] == pytest.approx(2.5) and d["abgleich"]["usd"] == pytest.approx(vorher + 2.5)
    assert d["summe"]["usd"] == pytest.approx(vorher + 2.5) == q.summen()["gesamt"]["usd"]
    assert q.chats("heute")["abgleich"] is None and q.chats("woche")["abgleich"] is None
    for z in hk.ZEITRAEUME:
        assert q.summen()[z]["usd"] == pytest.approx(q.chats(z)["summe"]["usd"])


def test_schaetzung_ueber_der_abrechnung_kuerzt_nichts(mit_vorgeschichte):
    q = mit_vorgeschichte
    vorher = q.summen()["gesamt"]["usd"]
    ablesen(q, vorher - 1, q.uhr().timestamp())
    d = q.chats("gesamt")
    assert d["abgleich"]["offen"] == pytest.approx(-1) and d["summe"]["usd"] == pytest.approx(vorher)


def test_spaetere_aufrufe_zaehlen_nicht_gegen_eine_alte_ablesung(mit_vorgeschichte):
    q = mit_vorgeschichte
    q.summen()
    ablesen(q, 20.0, q._beginn - 1)      # abgelesen, bevor der erste Aufruf protokolliert war
    assert q.chats("gesamt")["abgleich"]["offen"] == pytest.approx(0, abs=1e-6)


@pytest.mark.parametrize("inhalt", ["", "[]", "{}", '{"verbrauch_usd": "7", "zeit": 1}', '{"verbrauch_usd": true, "zeit": 1}',
                                    '{"verbrauch_usd": -1, "zeit": 1}', '{"verbrauch_usd": NaN, "zeit": 1}', '{"verbrauch_usd": 5, "zeit": 99999999999}'])
def test_unbrauchbare_ablesung_aendert_nichts(mit_vorgeschichte, inhalt):
    q = mit_vorgeschichte
    vorher = q.summen()["gesamt"]["usd"]
    q.verbrauch_datei.write_text(inhalt, encoding="utf-8")
    assert q.chats("gesamt")["abgleich"] is None and q.summen()["gesamt"]["usd"] == vorher


# --- #561: Projekte und Schlüssel ---------------------------------------------------------------------------------------

@pytest.fixture
def mit_projekten(quelle, monkeypatch, tmp_path):
    """s1 im Projektordner, s3 dessen Unterchat, neu im Hauptordner, s2 sensibel."""
    monkeypatch.setattr(hk.chat_zuordnung, "zuordnung_lesen", lambda: {"hermes:fest": "beta"})
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: t == "geheim")
    with sqlite3.connect(quelle.db) as c:
        c.execute("alter table sessions add column cwd text")
        c.execute("update sessions set cwd='C:\\repo\\02_IT\\Alpha\\src' where id='s1'")
        c.executemany("insert into sessions values(?,?,?,?,?)", [("neu", "Alpha und Beta", "cli", None, "C:/repo"), ("fest", "Bestätigt", "cli", None, None),
                                                                ("zu", "Harmlos", "cli", None, "/x/wt-geheim/02_it/alpha"), ("fremd", "Fremder Baum", "cli", None, "/x/wt-anders/02_it/alpha")])
    with quelle.log.open("a", encoding="utf-8") as f:
        f.write("".join(zeile(s) for s in ("neu", "fest", "zu", "fremd")))
    quelle._projekte_fn = lambda: ({"02_it/alpha": "alpha"}, {"alpha", "beta", "geheim"})
    return quelle


def _projekte(d):
    return {c["titel"]: (c["projekt"], c["beleg"]) for c in d["chats"]}


def test_projekt_nur_mit_beleg_und_reste_getrennt(mit_projekten):
    d = mit_projekten.chats("gesamt")
    p = _projekte(d)
    assert p["Alpha bauen"] == ("alpha", "ordner") and p["Ohne Titel"] == ("alpha", "ordner")      # Unterchat über den Elternchat
    assert p["Bestätigt"] == ("beta", "bestaetigt")
    assert p["Alpha und Beta"] == p["Fremder Baum"] == ("", "")             # nie aus dem Titel geraten
    assert "Harmlos" not in p and d["sensibel"]["anzahl"] == 2 and "geheim" not in json.dumps(d)    # sensibles Projekt: nur Summe
    assert mit_projekten.einzeln(hk.Kosten.kennung("zu")) is None
    assert sum(c["usd"] for c in d["chats"]) + d["sensibel"]["usd"] == pytest.approx(d["summe"]["usd"])
    assert "repo" not in json.dumps(d) and "wt-" not in json.dumps(d), "Arbeitsordner verlassen den Dienst nicht"


def test_zuordnung_von_hand_und_ruecknahme(mit_projekten):
    k, q = hk.Kosten.kennung, mit_projekten
    assert q.projekt_setzen(k("neu"), "beta") is True and _projekte(q.chats("gesamt"))["Alpha und Beta"] == ("beta", "hand")
    assert "neu" not in json.loads(q.hand_datei.read_text(encoding="utf-8"))                       # nur die kurze Kennung
    assert q.projekt_setzen(k("neu"), "") is True and _projekte(q.chats("gesamt"))["Alpha und Beta"] == ("", "")
    for chat, projekt in (("s1", "beta"), ("s2", "beta"), ("zu", "beta"), ("neu", "geheim"), ("neu", "erfunden"), ("gibtsnicht", "beta")):
        assert q.projekt_setzen(k(chat), projekt) is False, (chat, projekt)


def test_schluessel_nur_mit_namen_und_messdatum(mit_vorgeschichte):
    q = mit_vorgeschichte
    assert q.chats("gesamt")["schluessel"]["liste"] == [{"name": "andere", "usd": 999.0}, {"name": "Hermes Agent", "usd": 20.0}]
    q.schluesselstand.write_text("Schluessel;Verbrauch USD\nsk-xx...ab1;3\nGeheimes Ding;2\nOffen;\n", encoding="utf-8-sig")
    s = q.schluessel()
    assert [e["name"] for e in s["liste"]] == ["Schlüssel ohne Namen", "Geschützter Schlüssel", "Offen"] and s["liste"][2]["usd"] is None
    assert s["zeit"][:10] == datetime.fromtimestamp(q.schluesselstand.stat().st_mtime).date().isoformat()
    q.schluesselstand.unlink()
    assert q.schluessel() is None


def test_projektordner_kommen_aus_der_schrankenliste(tmp_path):
    (tmp_path / ".githooks").mkdir()
    (tmp_path / ".githooks" / "branch-projekte.txt").write_text("# x\n@immer A.md\nab|alpha-beta 02_IT/Alpha_Beta/ .github/x.yml\n", encoding="utf-8")
    assert hk.projekt_ordner(tmp_path) == {"02_it/alpha_beta": "alpha-beta"} and hk.projekt_ordner(tmp_path / "leer") == {}


def test_route_zum_zuordnen(mit_projekten, monkeypatch):
    monkeypatch.setattr(hk, "standard", lambda: mit_projekten)
    srv = mobile_server.server_erstellen("127.0.0.1", 0, token=TOKEN, board_fn=lambda: {})
    Thread(target=srv.serve_forever, daemon=True).start()

    def ruf(daten, token=TOKEN):
        kopf = {"Content-Type": "application/json", "Authorization": f"Bearer {token}"}
        try:
            with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}/api/hermes/kosten/projekt",
                                                               data=json.dumps(daten).encode(), headers=kopf), timeout=5) as a:
                return a.status
        except urllib.error.HTTPError as f:
            return f.code
    try:
        gut = {"chat": hk.Kosten.kennung("neu"), "projekt": "beta"}
        assert ruf(gut, "falsch") == 401 and not mit_projekten.hand_datei.exists()
        assert ruf(gut) == 200 and ruf({"chat": 1, "projekt": "beta"}) == 400 and ruf(dict(gut, projekt="erfunden")) == 409
    finally:
        srv.shutdown(); srv.server_close()


def test_sperre_gilt_fuer_die_ganze_elternkette(mit_projekten, monkeypatch):
    q = mit_projekten
    monkeypatch.setattr(hk.chat_zuordnung, "zuordnung_lesen", lambda: {"hermes:fest": "weiterbildung", "hermes:offen": "geheim"})
    monkeypatch.setattr(chat_inspektor, "ist_sensibles_thema", lambda t: t in ("geheim", "unbekannt-geheim"))
    with sqlite3.connect(q.db) as c:
        c.executemany("insert into sessions values(?,?,?,?,?)", [("kind", "Kind", "cli", "zu", "/repo/02_it/alpha"), ("offen", "Offen", "cli", None, "/repo/02_it/alpha"),
                                                                ("neuwt", "Neuer Baum", "cli", None, "/x/wt-unbekannt-geheim/a"), ("enkel", "Enkel", "cli", "neu", "")])
    with q.log.open("a", encoding="utf-8") as f:
        f.write("".join(zeile(s) for s in ("kind", "offen", "neuwt", "enkel")))
    p, k = _projekte(q.chats("gesamt")), hk.Kosten.kennung
    assert not {"Kind", "Offen", "Neuer Baum"} & set(p) and p["Bestätigt"] == ("examtrainer", "bestaetigt")
    assert p["Gelöschter Chat"] == ("", "geloescht")
    assert q.projekt_setzen(k("neu"), "beta") and _projekte(q.chats("gesamt"))["Enkel"] == ("beta", "eltern")
    assert q.projekt_setzen(k("enkel"), "") is False and q.projekt_setzen(k("enkel"), "alpha") is True


def test_kaputte_handdatei_und_fehlendes_repo(mit_projekten):
    q = mit_projekten
    q.hand_datei.write_text("{kaputt", encoding="utf-8")
    with pytest.raises(ValueError):
        q.projekt_setzen(hk.Kosten.kennung("neu"), "beta")
    assert q.hand_datei.read_text(encoding="utf-8") == "{kaputt" and q.chats("gesamt")["summe"]

    def ohne_repo():
        raise RuntimeError("kein Repo")
    q._projekte_fn, q._projekte_stand = ohne_repo, (float("-inf"), ({}, set()))
    assert q.chats("gesamt")["projekte"] == [] and q.chats("gesamt")["chats"]



def test_schutz_hat_vorrang_vor_arbeitsbaum_auch_fuer_kinder(mit_projekten):
    q = mit_projekten
    q._projekte_fn = lambda: ({"geschuetzt": "geheim", "geschuetzt/src": "alpha"}, {"alpha", "geheim"})
    with sqlite3.connect(q.db) as c:
        c.execute("update sessions set cwd='/repo/wt-alpha/geschuetzt/src' where id='s1'")
    assert not {"Alpha bauen", "Ohne Titel"} & set(_projekte(q.chats("gesamt")))
    assert q.einzeln(q.kennung("s3")) is None
    assert not q.projekt_setzen(q.kennung("s1"), "alpha")
    assert q._aus_ordner("/repo/wt-alpha/wt-geheim/src") == "geheim"


def test_ordner_lesefehler_sperrt_details_und_zuordnung(mit_projekten, monkeypatch):
    q = mit_projekten
    vorher = q.chats("gesamt")["summe"]
    verbinden = sqlite3.connect

    def ohne_ordnerzugriff(*args, **kwargs):
        con = verbinden(*args, **kwargs)
        con.set_authorizer(lambda op, t, spalte, *_: sqlite3.SQLITE_DENY
                           if op == sqlite3.SQLITE_READ and spalte == "cwd" else sqlite3.SQLITE_OK)
        return con

    monkeypatch.setattr(sqlite3, "connect", ohne_ordnerzugriff)
    d = q.chats("gesamt")
    assert not d["chats"] and d["summe"] == vorher
    assert q.einzeln(q.kennung("neu")) is None
    assert not q.projekt_setzen(q.kennung("neu"), "beta")


def test_kostengruppen_auch_fuer_reservierte_namen():
    import shutil
    import subprocess
    from orbitdesk import leitwarte_ui

    node = shutil.which("node")
    if not node:
        pytest.skip("Node fehlt")
    js = leitwarte_ui.render_js()
    fn = js[js.index("  function kostenGruppen("):js.index("  function kostenOrdnen(")]
    probe = """
    const namen = ['constructor','__proto__','toString','alpha','constructor'];
    const d = {chats: namen.map(projekt => ({projekt, usd: 1, tokens: 2, aufrufe: 1, ohne_preis: 0}))};
    const gruppen = kostenGruppen(d);
    if (gruppen.length !== 4 || gruppen.find(g => g.name === 'constructor').usd !== 2) process.exit(1);
    """
    subprocess.run([node, "-e", fn + probe], timeout=10, check=True)


def test_schluesselwechsel_im_selben_chat_zeitraum_und_ohne_doppelzaehlung(quelle):
    def zeile_mit_schluessel(sid, tage=0, *, key=None, kennung=None, ein=1_000_000):
        daten = json.loads(zeile(sid, tage, ein=ein))
        if key is not None:
            daten["key_name"] = key
        if kennung is not None:
            daten["kennung"] = kennung
        return json.dumps(daten) + "\n"

    # Neuer sauberer Verlauf: s1 wechselt zwischen Konto-Alpha (heute) und Konto-Beta (gestern + heute),
    # plus ein abgerechneter Aufruf mit Schlüssel aus der CSV und ein Aufruf ganz ohne Schlüsselfeld.
    quelle.log.write_text(
        zeile_mit_schluessel("s1", 0, key="Konto-Alpha", ein=1_000_000)
        + zeile_mit_schluessel("s1", 0, key="Konto-Beta", ein=2_000_000)
        + zeile_mit_schluessel("s1", 1, key="Konto-Beta", ein=500_000)
        + zeile_mit_schluessel("s1", 0, kennung="gen-csv", ein=1_000_000)
        + zeile_mit_schluessel("s1", 0, ein=300_000),
        encoding="utf-8",
    )
    quelle.abrechnung.write_text("zeit_utc;kosten_usd;kennung;schluessel\nx;4,5;gen-csv;Konto-CSV\n", encoding="utf-8")

    heute = quelle.chats("heute")
    gestern = quelle.chats("gestern")
    gesamt = quelle.chats("gesamt")

    # Zeitraumgrenzen: gestern enthält nur den 0,50-$-Aufruf auf Konto-Beta
    assert gestern["summe"]["usd"] == pytest.approx(0.5)
    assert [(e["name"], e["usd"]) for e in gestern["schluessel_aufrufe"]["liste"]] == [("Konto-Beta", pytest.approx(0.5))]
    assert gestern["schluessel_aufrufe"]["unbekannt"]["aufrufe"] == 0

    # Heute: Konto-CSV (4,50 abgerechnet statt 1,00 geschätzt -> keine Doppeladdition), Konto-Beta (2,00), Konto-Alpha (1,00) + Restposten (0,30)
    assert heute["summe"]["usd"] == pytest.approx(4.5 + 2.0 + 1.0 + 0.3)
    auf_heute = {e["name"]: e["usd"] for e in heute["schluessel_aufrufe"]["liste"]}
    assert auf_heute == {"Konto-CSV": pytest.approx(4.5), "Konto-Beta": pytest.approx(2.0), "Konto-Alpha": pytest.approx(1.0)}
    assert heute["schluessel_aufrufe"]["unbekannt"]["aufrufe"] == 1
    assert heute["schluessel_aufrufe"]["unbekannt"]["usd"] == pytest.approx(0.3)
    assert sum(auf_heute.values()) + heute["schluessel_aufrufe"]["unbekannt"]["usd"] == pytest.approx(heute["summe"]["usd"])

    # Chat s1 zeigt alle nachgewiesenen Schlüssel ohne den unbekannten zu raten
    chat_s1 = next(c for c in gesamt["chats"] if c["titel"] == "Alpha bauen")
    assert set(chat_s1["schluessel"]) == {"Konto-Alpha", "Konto-Beta", "Konto-CSV"}


def test_geschuetzter_unterchat_mit_schluesselwechsel_leckt_keine_daten(quelle):
    roher_rest = "sk-" + "or-v1-abc1234567890"  # pii-schranke: erlaubt
    with sqlite3.connect(quelle.db) as c:
        c.execute("update sessions set title='Harmloser Unterchat', parent_session_id='s2' where id='s3'")
    eintrag1 = dict(json.loads(zeile("s3", 0, ein=1_000_000)), key_name=roher_rest)
    eintrag2 = dict(json.loads(zeile("s3", 0, ein=500_000)), key_name="Geheimer Schluessel")
    quelle.log.write_text(json.dumps(eintrag1) + "\n" + json.dumps(eintrag2) + "\n", encoding="utf-8")

    d = quelle.chats("heute")
    roh = json.dumps(d)
    assert d["chats"] == [] and d["sensibel"]["anzahl"] == 1 and d["sensibel"]["usd"] == pytest.approx(1.5)
    assert "Harmloser Unterchat" not in roh and "Geheim" not in roh and roher_rest not in roh and "s3" not in roh
    namen = {e["name"] for e in d["schluessel_aufrufe"]["liste"]}
    assert namen == {"Schlüssel ohne Namen", "Geschützter Schlüssel"}


def test_schluesselstand_markiert_quelle_zeitraum_und_veraltet(mit_vorgeschichte):
    q = mit_vorgeschichte
    alt = q.schluessel()
    assert alt["quelle"] == "OpenRouter-Schlüsselstand"
    assert alt["zeitraum"].startswith("Gesamt bis ")
    assert alt["veraltet"] is True

    frisch_ts = (JETZT - timedelta(days=1)).timestamp()
    os.utime(q.schluesselstand, (frisch_ts, frisch_ts))
    frisch = q.schluessel()
    assert frisch["veraltet"] is False and frisch["quelle"] == "OpenRouter-Schlüsselstand"


def test_kosten_ui_schluessel_zuordnung_ruecknahme_und_waehrung():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node fehlt")
    js = leitwarte_ui.render_js()
    ausschnitt = (
        "var kostenKurs = { wert: 1.0695, datum: '2026-12-24' };\n"
        + js[js.index("  function usd("):js.index("  function passt(")]
        + js[js.index("  var KOSTEN_AUFSCHLAG"):js.index("  function kostenModelle(")]
        + js[js.index("  function kostenSchluesselZeigen("):js.index("  function kostenListeZeichnen(")]
    )
    probe = """
    function machEl(tag) {
      const e = { tag, textContent: "", value: "", hidden: false, disabled: false, attrs: {}, children: [], listeners: {},
        setAttribute(k, v) { this.attrs[k] = v; },
        addEventListener(k, fn) { this.listeners[k] = fn; },
        appendChild(c) { this.children.push(c); return c; },
        querySelector(sel) { return this._q && this._q[sel]; }
      };
      return e;
    }
    const summary = machEl("summary"), inhalt = machEl("div");
    const box = machEl("details"); box._q = { summary, div: inhalt };
    function el(id) { return id === "kosten-schluessel" ? box : machEl("div"); }
    function leeren(x) { x.children = []; }
    function knoten(tag, text, eltern, cls) {
      const k = machEl(tag); if (text !== undefined) k.textContent = text; if (cls) k.className = cls;
      if (eltern) eltern.appendChild(k); return k;
    }
    function token() { return "tok"; }
    const calls = [];
    let geladen = 0;
    function kostenLaden(bleiben) { geladen += bleiben ? 1 : 10; }
    globalThis.fetch = async (url, opt) => { calls.push({ url, body: JSON.parse(opt.body) }); return { ok: true, json: async () => ({}) }; };

    kostenSchluesselZeigen(
      { quelle: "OpenRouter-Schlüsselstand", zeitraum: "Gesamt bis 10.12.2026", zeit: "2026-12-10T10:00:00+01:00", veraltet: true,
        liste: [{ name: "Hermes Agent", usd: 20.0 }] },
      { schluessel_aufrufe: { zeitraum: "heute", liste: [{ name: "Konto-Alpha", aufrufe: 2, usd: 1.0 }], unbekannt: { aufrufe: 1, usd: 0.5 } } }
    );
    const texte = inhalt.children.map(c => c.textContent || c.children.map(k => k.textContent).join(" | "));
    if (!summary.textContent.includes("(veraltet)")) process.exit(2);
    if (!texte.some(t => t.includes("bitte nicht addieren"))) process.exit(3);
    if (!texte.some(t => t.includes("Unbekannter Schlüssel (1 Aufrufe ohne Schlüsselfeld)"))) process.exit(4);
    if (!texte.some(t => t.includes("€"))) process.exit(5);

    (async () => {
      const p1 = machEl("div");
      kostenProjektZeile(p1, { kennung: "abc", titel: "Freier Chat", projekt: "", beleg: "" }, { projekte: ["alpha", "beta"] });
      const sel1 = p1.children[0].children.find(c => c.tag === "select");
      sel1.value = "beta";
      await sel1.listeners.change();
      const p2 = machEl("div");
      kostenProjektZeile(p2, { kennung: "abc", titel: "Freier Chat", projekt: "beta", beleg: "hand" }, { projekte: ["alpha", "beta"] });
      const sel2 = p2.children[0].children.find(c => c.tag === "select");
      sel2.value = "";
      await sel2.listeners.change();
      if (calls.length !== 2 || calls[0].body.projekt !== "beta" || calls[1].body.projekt !== "" || geladen !== 2) process.exit(6);
    })();
    """
    r = subprocess.run([node, "-"], input=ausschnitt + probe, capture_output=True, encoding="utf-8", timeout=20)
    assert r.returncode == 0, f"rc={r.returncode} stderr={r.stderr[-800:]}"
