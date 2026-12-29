"""PDF-Seiten auf Zuruf ändern (Issue #851). Erfundene PDFs, kein Netz."""
import io
import json

import httpx
import pytest
from fastapi import HTTPException

from app.router import readfree
from app.services import pdf_aendern
from app.services.pcloud_service import PCloudFehler, PCloudService
from app.services.pdf_aendern import PdfAenderungFehler, plan
from app.services.sprachbefehl_service import analysiere_sprachbefehl


def _kurz(satz, anzahl=5):
    return [n if not g else (n, g) for n, g in plan(satz, anzahl)["folge"]]


@pytest.mark.parametrize("satz,folge", [
    ("Dreh Seite 2 nach rechts", [1, (2, 90), 3, 4, 5]),
    ("Kannst du bitte die zweite Seite nach links drehen?", [1, (2, 270), 3, 4, 5]),
    ("Dreh die letzte Seite auf den Kopf.", [1, 2, 3, 4, (5, 180)]),
    ("Drehe Seite 1 um 180 Grad", [(1, 180), 2, 3, 4, 5]),
    ("Dreh Seite 1 um 90 Grad nach links", [(1, 270), 2, 3, 4, 5]),
    ("Lösche Seite 3 bis 5", [1, 2]),
    ("Bitte Seite 1, 3 und 5 löschen", [2, 4]),
    ("Entferne Seite drei", [1, 2, 4, 5]),
    ("Behalte nur Seite 2 und 3", [2, 3]),
    ("Verschiebe Seite 4 an den Anfang", [4, 1, 2, 3, 5]),
    ("Verschieb Seite 1 hinter Seite 3", [2, 3, 1, 4, 5]),
    ("Verschiebe Seite 5 vor Seite 2", [1, 5, 2, 3, 4]),
    ("Verschiebe die erste Seite ans Ende", [2, 3, 4, 5, 1]),
    ("Lösche Seite 1 und dreh Seite 2 nach rechts", [(2, 90), 3, 4, 5]),
    ("Seite 1 löschen und Seite 2 nach rechts drehen", [(2, 90), 3, 4, 5])])
def test_saetze(satz, folge):
    assert _kurz(satz) == folge


@pytest.mark.parametrize("satz,meldung", [
    ("Lösche auf Seite 3 den Namen", "keinen Text"), ("Lösche den Absatz auf Seite 2", "keinen Text"),
    ("Lösche Seite 9", "nur 5 Seiten"), ("Lösche alle Seiten", "keine Seite übrig"), ("Dreh Seite 2", "Richtung"),
    ("Dreh Seite 2 um 90 Grad", "Richtung"), ("Verschiebe Seite 2", "Wohin"), ("Lösche das", "Welche Seite"),
    ("Mach es schöner", "nicht verstanden"), ("Lösche Seite 2 und dreh Seite 2 nach rechts", "schon weg"),
    ("Behalte Seite 1 bis 5", "nichts ändern"), ("Lösche Seite 5 bis 3", "Seitenbereich"), ("Lösche nicht Seite 3", "keinen Text"),
    ("Dreh Seite 1 um 90 Grad nach rechts und Seite 2 um 180 Grad", "einzeln"),
    ("Dreh Seite 1 um 180 Grad und die letzte Seite nach links", "einzeln"),
    ("Dreh Seite 1 um 180 Grad und dann noch mal um 180 Grad", "einzeln"),
    ("Lösche Seite 0", "Welche Seite"), ("Lösche alles außer Seite 3", "keinen Text")])
def test_unklares_wird_nie_geraten(satz, meldung):
    with pytest.raises(PdfAenderungFehler, match=meldung):
        plan(satz, 5)


@pytest.mark.parametrize("satz,ja", [
    ("Dreh Seite 2 nach rechts", True), ("Paul, lösch bitte Seite 3", True), ("Lösche Seite 1 und dreh Seite 2 nach rechts", True),
    ("Lösche die Notiz auf Seite 3", False), ("Lies Seite 3 vor", False), ("Lösche meine Erinnerungen", False),
    ("Auf der einen Seite will ich das behalten", False)])
def test_sprachbefehl(satz, ja):
    e = analysiere_sprachbefehl(satz)
    assert (e.get("aktion") == "pdf_aendern") is ja
    if ja:
        assert e["parameter"] == {"satz": satz} and len(e["aktionen"]) == 1


def test_halber_auftrag_wird_nicht_uebernommen():
    e = analysiere_sprachbefehl("Lösche Seite 2 und drehe Seite 3")          # Drehrichtung fehlt
    assert "pdf_aendern" not in [a["aktion"] for a in e["aktionen"]]


# ── Mit echten PDF-Dateien ─────────────────────────────────────────────
@pytest.fixture
def pdf():
    pypdf = pytest.importorskip("pypdf")        # in der CI vorhanden, siehe requirements.txt

    def bauen(breiten=(101, 102, 103), passwort=None):
        w = pypdf.PdfWriter()
        for b in breiten:
            w.add_blank_page(width=b, height=200)
        w.add_outline_item("Anfang", 0)
        if passwort:
            w.encrypt(passwort)
        aus = io.BytesIO()
        w.write(aus)
        return aus.getvalue()
    bauen.lesen = lambda d: [(int(s.mediabox.width), s.rotation) for s in pypdf.PdfReader(io.BytesIO(d)).pages]
    bauen.lesezeichen = lambda d: len(pypdf.PdfReader(io.BytesIO(d)).outline)
    return bauen


def test_neue_fassung_und_original_unberuehrt(pdf):
    alt = pdf()
    kopie = bytes(alt)
    assert pdf.lesen(pdf_aendern.aendern(alt, "Lösche Seite 1 und dreh Seite 3 nach rechts")) == [(102, 0), (103, 90)]
    assert pdf.lesen(pdf_aendern.aendern(alt, "Verschiebe Seite 3 an den Anfang")) == [(103, 0), (101, 0), (102, 0)]
    gedreht = pdf_aendern.aendern(alt, "Dreh Seite 1 nach links")
    assert pdf.lesen(gedreht)[0] == (101, 270) and pdf.lesezeichen(gedreht) == 1
    assert alt == kopie


def test_vorschau_warnt_vor_verlusten(pdf):
    v = pdf_aendern.vorschau(pdf(), "Lösche Seite 2")
    assert (v["vorher"], v["schritte"]) == (3, ["Seite 2: weggelassen"]) and "Lesezeichen" in v["hinweise"][0]
    assert pdf_aendern.vorschau(pdf(), "Dreh Seite 2 nach rechts")["hinweise"] == []


def test_geschuetzt_und_beschaedigt(pdf):
    for daten, wort in ((pdf(passwort="erfunden"), "geschützt"), (b"%PDF-kaputt", "beschädigt")):
        with pytest.raises(PdfAenderungFehler, match=wort):
            pdf_aendern.vorschau(daten, "Lösche Seite 1")


class Dienst:
    def __init__(self, daten):
        self.daten, self.gespeichert = daten, []

    def ist_konfiguriert(self):
        return True

    def datei_bytes(self, fileid, max_bytes):
        return self.daten

    def datei_ort(self, fileid):
        return {"name": "Probe (geändert 01.01.2026).pdf", "folderid": 7}

    def daneben_speichern(self, *a):
        self.gespeichert.append(a)
        return {"name": a[1], "fileid": 99}


def test_gespeichert_wird_nur_was_die_vorschau_zeigte(pdf, monkeypatch):
    dienst, ergaenzt = Dienst(pdf()), []
    monkeypatch.setattr(readfree, "_dienst", lambda: dienst)
    monkeypatch.setattr(readfree.cloud_pdfs, "ergaenzen", lambda *a: ergaenzt.append(a))
    satz = "Lösche Seite 2"
    v = json.loads(readfree.aendern_vorschau(readfree.Aenderung(fileid=5, satz=satz)).body)
    assert v["folge"] == [[1, 0], [3, 0]] and not dienst.gespeichert
    auftrag = readfree.Speichern(fileid=5, satz=satz, pruefsumme=v["pruefsumme"])
    neu = json.loads(readfree.aendern_speichern(auftrag).body)
    ordner, name, daten = dienst.gespeichert[0]
    assert ordner == 7 and pdf.lesen(daten) == [(101, 0), (103, 0)] and neu == {"name": name, "fileid": 99}
    assert name.startswith("Probe (geändert ") and name.count("geändert") == 1 and ergaenzt[0][:3] == (5, name, 99)
    with pytest.raises(HTTPException) as e:             # andere Änderung mit der Summe dieser Vorschau
        readfree.aendern_speichern(readfree.Speichern(fileid=5, satz="Lösche Seite 1", pruefsumme=v["pruefsumme"]))
    assert e.value.status_code == 409 and len(dienst.gespeichert) == 1
    dienst.daten = pdf((101, 102))
    with pytest.raises(HTTPException) as e:
        readfree.aendern_speichern(auftrag)
    assert e.value.status_code == 409 and len(dienst.gespeichert) == 1


# ── pCloud: nur neu anlegen, nie überschreiben ─────────────────────────
@pytest.fixture
def cloud(monkeypatch):
    monkeypatch.setattr(PCloudService, "token", property(lambda self: "erfunden"))
    return PCloudService()


def test_ablage_ueberschreibt_nie(cloud, monkeypatch, caplog):
    rufe = []

    def post(url, **k):
        rufe.append((url, k["params"]))
        return httpx.Response(200, json={"result": 0, "metadata": [{"fileid": 3, "name": "Geheim (1).pdf", "size": 4}]})
    monkeypatch.setattr("app.services.pcloud_service.httpx.post", post)
    caplog.set_level("INFO")
    assert cloud.daneben_speichern(7, "Geheim.pdf", b"%PDF") == {"name": "Geheim (1).pdf", "fileid": 3}
    assert rufe[0][0].endswith("/uploadfile") and rufe[0][1]["renameifexists"] == 1 and rufe[0][1]["folderid"] == 7
    assert "Geheim" not in caplog.text
    with pytest.raises(PCloudFehler, match="nicht vollstaendig"):
        cloud.daneben_speichern(7, "Geheim.pdf", b"%PDF-lang")

    def weg(url, **k):
        raise httpx.ConnectError("https://x/?auth=erfunden")
    monkeypatch.setattr("app.services.pcloud_service.httpx.post", weg)
    with pytest.raises(PCloudFehler, match="Unklar") as e:
        cloud.daneben_speichern(7, "Geheim.pdf", b"%PDF")
    assert "auth" not in str(e.value)


@pytest.mark.parametrize("meta,ok", [
    ({"name": "a.pdf", "parentfolderid": 7}, True), ({"name": "a.pdf", "parentfolderid": 0}, True),
    ({"name": "a.pdf", "parentfolderid": 7, "encrypted": True}, False), ({"name": "a.pdf", "parentfolderid": 7, "canmodify": False}, False),
    ({"name": "a", "parentfolderid": 7, "isfolder": True}, False), ({}, False)])
def test_ort_nur_fuer_erlaubte_dateien(cloud, monkeypatch, meta, ok):
    monkeypatch.setattr(PCloudService, "_api", lambda self, pfad, **f: {"metadata": meta})
    if ok:
        assert cloud.datei_ort(1) == {"name": "a.pdf", "folderid": meta["parentfolderid"]}
    else:
        with pytest.raises(PCloudFehler):
            cloud.datei_ort(1)
