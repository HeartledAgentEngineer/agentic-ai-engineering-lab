"""WhatsApp-Sicherung im Speicher entschluesseln und zaehlen (Issue #519, Stufe 6).

Nur erfundene Daten: Die Sicherungen baut der Test selbst mit einem erfundenen Schluessel.
Der Schluessel, Pfade und Nachrichtentexte duerfen in keiner Ausgabe stehen.
"""
from __future__ import annotations

import datetime
import hashlib
import hmac
import importlib
import io
import os
import socket
import sqlite3
import stat
import sys
import time
import zipfile
import zlib
from pathlib import Path
from types import SimpleNamespace

import pytest

aead = pytest.importorskip("cryptography.hazmat.primitives.ciphers.aead")

HANDY = Path(__file__).resolve().parents[2] / "tools" / "handy"
SCHLUESSEL = "5e0b7a1c93d2f4e8" "6a9c1d3b5f7e2048" "b1d3f5a79c2e4680" "13579bdf02468ace"
GEHEIM = "erfundener Geheimtext"
IV = bytes(range(16))


def _ms(tag, stunde=12):
    return int(datetime.datetime.fromisoformat(f"{tag}T{stunde:02d}:00:00").timestamp() * 1000)


def _datenbank(wal=False, tabelle="message", zeilen=None):
    con = sqlite3.connect(":memory:")
    con.execute(f"CREATE TABLE {tabelle} (_id INTEGER PRIMARY KEY, timestamp INTEGER, text_data TEXT)")
    if zeilen is None:
        zeilen = [(1, 0, None), (2, _ms("2026-12-20"), GEHEIM), (3, _ms("2026-12-21"), GEHEIM),
                  (4, _ms("2026-12-22", 0), None)]
    con.executemany(f"INSERT INTO {tabelle} VALUES (?, ?, ?)", zeilen)
    con.commit()
    roh = bytearray(con.serialize())
    con.close()
    if wal:
        roh[18] = roh[19] = 2
    return bytes(roh)


def _aes_schluessel(hex_text=SCHLUESSEL):
    zwischen = hmac.new(bytes(32), bytes.fromhex(hex_text), hashlib.sha256).digest()
    return hmac.new(zwischen, b"backup encryption\x01", hashlib.sha256).digest()


def _feld(nummer, daten):
    return bytes([nummer << 3 | 2, len(daten)]) + daten


def _sicherung(inhalt, pruefsumme=True, iv=IV, lang=False, kopf=None, zusatzbyte=False):
    if kopf is None:
        kopf = b"\x08\x01" + _feld(3, _feld(1, iv))
        kopf += _feld(4, _feld(1, b"2.26.1.1") + (_feld(2, b"x" * 100) if lang else b""))
        kopf += b"\x30\x03"
    laenge = bytes([len(kopf)]) if len(kopf) < 128 else bytes([len(kopf) & 127 | 128, len(kopf) >> 7])
    if zusatzbyte:
        laenge = bytes([len(kopf), 1])
    datei = laenge + kopf + aead.AESGCM(_aes_schluessel()).encrypt(iv, inhalt, None)
    return datei + hashlib.md5(datei).digest() if pruefsumme else datei


@pytest.fixture
def umg(tmp_path, monkeypatch, capsys):
    monkeypatch.syspath_prepend(str(HANDY))
    m = importlib.import_module("whatsapp_sicherung_lesen")
    db = tmp_path / "Databases"
    db.mkdir()
    schluessel = tmp_path / "wa_sicherung.key"
    schluessel.write_text(SCHLUESSEL + "\n", encoding="ascii")
    rechte = SimpleNamespace(mode=stat.S_IFREG | 0o600, nlink=1, uid=1000)

    def attrappe(st):
        return SimpleNamespace(st_mode=rechte.mode, st_nlink=rechte.nlink, st_uid=rechte.uid,
                               st_size=st.st_size, st_mtime=st.st_mtime)

    echt_lstat, echt_fstat = os.lstat, os.fstat
    monkeypatch.setattr(m.sicherung, "_lstat", lambda p: attrappe(echt_lstat(p))
                        if str(p) == str(schluessel) else echt_lstat(p))
    monkeypatch.setattr(m, "_fstat_schluessel", lambda fd: attrappe(echt_fstat(fd)))
    monkeypatch.setattr(m.sicherung, "_aktueller_nutzer", lambda: 1000)
    monkeypatch.setattr(m, "_index_tag", lambda pfad: None)

    def kein_netz(*a, **k):
        raise AssertionError("Netzwerk")
    monkeypatch.setattr(socket.socket, "connect", kein_netz)

    def lauf(*zusatz):
        vorher = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
        code = m.main(["--datenbank-ordner", str(db), "--schluessel", str(schluessel), *zusatz])
        aus = capsys.readouterr()
        assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == vorher
        for geheim in (SCHLUESSEL, GEHEIM, str(tmp_path), "Databases", "2.26.1.1"):
            assert geheim not in aus.out + aus.err
        return code, aus.out, aus.err

    def ablegen(inhalt, name="msgstore.db.crypt15"):
        (db / name).write_bytes(inhalt)
        return db / name

    return SimpleNamespace(m=m, db=db, schluessel=schluessel, rechte=rechte, lauf=lauf,
                           ablegen=ablegen, mp=monkeypatch, tmp=tmp_path)


@pytest.mark.parametrize("bau", [
    lambda: _sicherung(zlib.compress(_datenbank())),
    lambda: _sicherung(zlib.compress(_datenbank(wal=True))),        # wie WhatsApp: WAL-Kennung
    lambda: _sicherung(_datenbank()),                               # ohne Packung
    lambda: _sicherung(zlib.compress(_datenbank()), pruefsumme=False),
    lambda: _sicherung(zlib.compress(_datenbank()), lang=True),     # Kopflaenge ueber 127
    lambda: _sicherung(zlib.compress(_datenbank()), zusatzbyte=True),
    lambda: _sicherung(zlib.compress(_datenbank()), zusatzbyte=True, lang=True),
])
def test_zaehlt_nachrichten(umg, bau):
    umg.ablegen(bau())
    code, out, err = umg.lauf()
    assert (code, err) == (0, "")
    assert "Eintraege gesamt: 4, davon mit Text: 2" in out
    assert "neueste Nachricht: 2026-12-22" in out
    assert "neu gegenueber dem Suchindex: unbekannt" in out


def test_leere_datenbank(umg):
    umg.ablegen(_sicherung(zlib.compress(_datenbank(zeilen=[]))))
    code, out, _ = umg.lauf()
    assert code == 0 and "Eintraege gesamt: 0, davon mit Text: 0" in out and "neueste Nachricht: keine" in out


def test_neu_nach_letztem_indextag(umg):
    umg.ablegen(_sicherung(zlib.compress(_datenbank())))
    umg.mp.setattr(umg.m, "_index_tag", lambda pfad: datetime.date(2026, 12, 20))
    assert "nach dem letzten Tag im Suchindex: 2" in umg.lauf()[1]


def test_falscher_schluessel_und_beschaedigte_datei(umg):
    gut = _sicherung(zlib.compress(_datenbank()))
    umg.ablegen(gut)
    umg.schluessel.write_text("0" * 64, encoding="ascii")
    code, out, err = umg.lauf()
    assert code == 1 and umg.m.M_ECHTHEIT in err and "Eintraege" not in out
    umg.schluessel.write_text(SCHLUESSEL, encoding="ascii")
    for stelle in (len(gut) // 2, len(gut) - 20):                   # Inhalt und Echtheitsmarke
        kaputt = bytearray(gut)
        kaputt[stelle] ^= 1
        umg.ablegen(bytes(kaputt))
        code, out, err = umg.lauf()
        assert code == 1 and umg.m.M_ECHTHEIT in err and "Eintraege" not in out


@pytest.mark.parametrize("inhalt", [
    b"", b"\x05", b"\xff" * 40, b"\x00" * 60,
    _sicherung(b"x", kopf=b"\x08\x01"),                              # keine IV im Kopf
    _sicherung(b"x", kopf=_feld(3, _feld(1, b"kurz"))),              # IV falsch lang
    _sicherung(b"x", kopf=_feld(3, _feld(1, IV)) + b"\x0b"),         # unbekannte Feldart
    _sicherung(b"x")[:30],
])
def test_unbekannter_kopf_bricht_ab(umg, inhalt):
    umg.ablegen(inhalt)
    code, out, err = umg.lauf()
    assert code == 1 and umg.m.M_FORMAT in err and "Eintraege" not in out


def test_grenze_beim_entpacken(umg):
    umg.ablegen(_sicherung(zlib.compress(b"SQLite format 3\x00" + bytes(3 * 1024 * 1024))))
    code, _, err = umg.lauf("--max-klartext-mib", "1")
    assert code == 1 and umg.m.M_ZU_GROSS in err


def test_groesse_der_datei_vor_dem_lesen(umg):
    umg.ablegen(bytes(1024 * 1024 + 1))
    code, _, err = umg.lauf("--max-mib", "1")
    assert code == 3 and umg.m.sicherung.M_GROESSE in err


@pytest.mark.parametrize("inhalt", [
    b"kein bekannter Inhalt", zlib.compress(_datenbank())[:-10], zlib.compress(b"etwas anderes"),
])
def test_unbekannter_inhalt(umg, inhalt):
    umg.ablegen(_sicherung(inhalt))
    code, _, err = umg.lauf()
    assert code == 1 and umg.m.M_INHALT in err


@pytest.mark.parametrize("inhalt", [
    _datenbank(tabelle="anderes"), _datenbank()[:4096], b"SQLite format 3\x00" + b"\x07" * 5000,
])
def test_defektes_schema(umg, inhalt):
    umg.ablegen(_sicherung(zlib.compress(inhalt)))
    code, out, err = umg.lauf()
    assert code == 1 and umg.m.M_SCHEMA in err and "Eintraege" not in out


def _zip(*mitglieder):
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w", zipfile.ZIP_DEFLATED) as z:
        for name, daten in mitglieder:
            z.writestr(name, daten)
    return puffer.getvalue()


def test_zusatzdateien_werden_nach_art_gezaehlt(umg):
    umg.ablegen(_sicherung(zlib.compress(_datenbank())))
    umg.ablegen(_sicherung(_zip((GEHEIM + ".db", _datenbank()), ("b", b"x")), pruefsumme=False),
                "msgstore-increment-1.db.crypt15")
    umg.ablegen(_sicherung(zlib.compress(_datenbank())), "msgstore-increment-2.db.crypt15")
    umg.ablegen(b"kaputt", "msgstore-increment-3.db.crypt15")
    code, out, _ = umg.lauf()
    assert code == 0
    assert "Zusatzdateien: 3, neueste vor " in out
    assert "Zusatzdateien nach Inhalt: Datenbank 1, ZIP 1, nicht lesbar 1" in out
    assert "in den ZIP-Dateien: 2 Teile, davon Datenbanken 1" in out
    assert "noch nicht mitgezaehlt" in out


def test_hauptsicherung_als_zip_ist_ehrlich_nicht_lesbar(umg):
    umg.ablegen(_sicherung(_zip(("a", b"x")), pruefsumme=False))
    code, _, err = umg.lauf()
    assert code == 3 and umg.m.M_MEHRTEILIG in err


@pytest.mark.parametrize("feld, wert", [("mode", stat.S_IFREG | 0o644), ("nlink", 2), ("uid", 1)])
def test_ungeschuetzter_schluessel_wird_nicht_benutzt(umg, feld, wert):
    umg.ablegen(_sicherung(zlib.compress(_datenbank())))
    setattr(umg.rechte, feld, wert)
    code, _, err = umg.lauf()
    assert code == 3 and umg.m.sicherung.M_SCHL_SCHUTZ in err


def test_schluessel_zwischen_pruefung_und_lesen_getauscht(umg):
    umg.ablegen(_sicherung(zlib.compress(_datenbank())))
    umg.mp.setattr(umg.m, "_fstat_schluessel", lambda fd: SimpleNamespace(
        st_mode=stat.S_IFREG | 0o644, st_nlink=1, st_uid=1000, st_size=65, st_mtime=0))
    code, _, err = umg.lauf()
    assert code == 3 and umg.m.sicherung.M_SCHL_SCHUTZ in err


def test_fehlende_voraussetzungen(umg):
    code, _, err = umg.lauf()
    assert code == 3 and umg.m.sicherung.M_KEINE in err
    umg.ablegen(_sicherung(zlib.compress(_datenbank())))
    umg.schluessel.write_text("zu kurz", encoding="ascii")
    code, _, err = umg.lauf()
    assert code == 3 and umg.m.sicherung.M_SCHL_FORM in err
    umg.schluessel.unlink()
    code, _, err = umg.lauf()
    assert code == 3 and umg.m.sicherung.M_SCHL_FEHLT in err


def test_bibliothek_fehlt(umg):
    umg.ablegen(_sicherung(zlib.compress(_datenbank())))
    umg.mp.setitem(sys.modules, "cryptography.hazmat.primitives.ciphers.aead", None)
    code, _, err = umg.lauf()
    assert code == 3 and umg.m.M_BIBLIOTHEK in err


def test_datei_aendert_sich_beim_lesen(umg):
    umg.ablegen(_sicherung(zlib.compress(_datenbank())))
    staende = iter([1, 2])
    umg.mp.setattr(umg.m, "_marke", lambda st: next(staende))
    code, _, err = umg.lauf()
    assert code == 3 and umg.m.M_GEAENDERT in err


def test_unerwarteter_fehler_nennt_nur_die_klasse(umg):
    umg.ablegen(_sicherung(zlib.compress(_datenbank())))

    def bumm(*a, **k):
        raise RuntimeError(GEHEIM)
    umg.mp.setattr(umg.m, "_zaehlen", bumm)
    code, _, err = umg.lauf()
    assert code == 1 and "RuntimeError" in err


def test_index_tag_liest_nur_whatsapp(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(HANDY))
    m = importlib.import_module("whatsapp_sicherung_lesen")
    pfad = tmp_path / "index.db"
    con = sqlite3.connect(pfad)
    con.execute("CREATE TABLE chunks (source TEXT, ende TEXT)")
    con.executemany("INSERT INTO chunks VALUES (?, ?)",
                    [("whatsapp", "2026-10-05T10:00:00"), ("chatgpt", "2026-12-01T10:00:00")])
    con.commit()
    con.close()
    assert m._index_tag(str(pfad)) == datetime.date(2026, 10, 5)
    assert m._index_tag(str(tmp_path / "fehlt.db")) is None


# ── Schluessel ablegen ───────────────────────────────────────────────────────

@pytest.fixture
def ablage(tmp_path, monkeypatch, capsys):
    monkeypatch.syspath_prepend(str(HANDY))
    m = importlib.import_module("whatsapp_sicherung_lesen")
    ziel = tmp_path / "neu" / "agent" / "wa.key"

    def lauf(eingabe):
        monkeypatch.setattr(m, "_verdeckt_fragen", lambda text: eingabe)
        code = m.main(["--schluessel-ablegen", "--schluessel", str(ziel)])
        aus = capsys.readouterr()
        assert SCHLUESSEL not in aus.out + aus.err and str(tmp_path) not in aus.out + aus.err
        return code, aus.out, aus.err
    return SimpleNamespace(m=m, ziel=ziel, lauf=lauf)


def test_schluessel_ablegen(ablage):
    vierer = " ".join(SCHLUESSEL[i:i + 4] for i in range(0, 64, 4)).upper()
    assert ablage.lauf(vierer)[0] == 0
    assert ablage.ziel.read_text(encoding="ascii") == SCHLUESSEL + "\n"
    if os.name == "posix":
        assert stat.S_IMODE(ablage.ziel.stat().st_mode) == 0o600
    code, _, err = ablage.lauf("1" * 64)                             # nie ueberschreiben
    assert code == 2 and ablage.m.M_SCHL_SCHON_DA in err
    assert ablage.ziel.read_text(encoding="ascii") == SCHLUESSEL + "\n"


def test_schluessel_ablegen_falsche_form(ablage):
    code, _, err = ablage.lauf("zu kurz")
    assert code == 2 and ablage.m.M_EINGABE in err and not ablage.ziel.exists()


def test_schluessel_nie_im_repo(ablage):
    ablage.ziel.parent.mkdir(parents=True)
    (ablage.ziel.parent / ".git").mkdir()
    code, _, err = ablage.lauf(SCHLUESSEL)
    assert code == 2 and not ablage.ziel.exists()
