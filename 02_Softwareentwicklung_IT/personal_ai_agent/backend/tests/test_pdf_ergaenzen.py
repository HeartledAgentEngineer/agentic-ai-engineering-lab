"""PDF ergänzen: Notiz, Formularfeld, anderes PDF anhängen (Issue #851, Teil 2). Erfundene PDFs, kein Netz."""
import io
import json

import pytest
from fastapi import HTTPException

from app.router import readfree
from app.services.pdf_aendern import PdfAenderungFehler
from app.services.pdf_ergaenzen import ergaenzen, zerlegen, zweites_pdf
from app.services.sprachbefehl_service import analysiere_sprachbefehl


@pytest.mark.parametrize("satz,teile", [
    ("Schreib auf Seite 2 die Notiz: Hier Unterschrift fehlt", {"art": "notiz", "seite": 2, "text": "Hier Unterschrift fehlt"}),
    ("Notiz auf Seite zwei Bitte prüfen und zurückgeben", {"art": "notiz", "seite": 2, "text": "Bitte prüfen und zurückgeben"}),
    ("Notiere auf der letzten Seite: Kopie an Alpha", {"art": "notiz", "seite": -1, "text": "Kopie an Alpha"}),
    ("Trag im Feld Name Alpha Beispiel ein", {"art": "feld", "rest": "Name Alpha Beispiel", "setzen": False}),
    ("Setze das Feld Ort auf Musterstadt", {"art": "feld", "rest": "Ort auf Musterstadt", "setzen": True}),
    ("Kreuze das Kästchen Newsletter an", {"art": "kreuz", "rest": "Newsletter"}),
    ("Orbi, häng das PDF Anlage Drei an", {"art": "anhang", "begriff": "Anlage Drei", "vorn": False}),
    ("Füge bitte das PDF Deckblatt vorne an", {"art": "anhang", "begriff": "Deckblatt", "vorn": True})])
def test_saetze(satz, teile):
    assert zerlegen(satz) == teile
    e = analysiere_sprachbefehl(satz)
    assert e["aktion"] == "pdf_aendern" and len(e["aktionen"]) == 1


@pytest.mark.parametrize("satz", [
    "Lösche die Notiz auf Seite 3", "Notiz: Milch kaufen", "Schreib eine Notiz für Alpha", "Dreh Seite 2 nach rechts", "Öffne das PDF Anlage",
    "Notiz auf Seite blau: x", "Häng das Bild an", "Ich kreuze morgen auf"])
def test_kein_auftrag(satz):
    assert zerlegen(satz) is None


def test_zwei_auftraege_in_einem_satz_werden_nicht_halb_ausgefuehrt():
    e = analysiere_sprachbefehl("Häng das PDF Anlage an und lösche Seite 2")
    assert "pdf_aendern" not in [a["aktion"] for a in e["aktionen"]]


@pytest.mark.parametrize("satz", [
    "Trag im Feld Name Alpha ein und lösche Seite 2 ein", "Setze das Feld Name auf Alpha und lösche Seite 2",
    "Notiz auf Seite 1: prüfen und dann das Feld Ort setzen", "Setze das Feld Name auf Alpha und kreuze Newsletter an",
    "Notiz auf Seite 1: Prüfen und setze das Formularfeld Ort auf Bonn", "Setze das Feld Name auf Alpha und bitte kreuze Newsletter an",
    "Häng das PDF Anlage hinten an und häng das PDF Beta an"])
def test_zweiter_auftrag_landet_nie_im_text(satz):
    with pytest.raises(PdfAenderungFehler, match="zwei Aufträgen"):
        ergaenzen(b"", zerlegen(satz))


T = {"name": "Anlage.pdf", "ordner": "Wohnung", "fileid": 9, "genau": True}


def test_anderes_pdf_muss_eindeutig_sein():
    assert zweites_pdf("Anlage", 5, {"treffer": [T, {**T, "fileid": 5}]}) == T
    for wert, wort in (({"treffer": [T, {**T, "fileid": 7, "ordner": ""}]}, "Mehrere PDFs passen: „Anlage.pdf“ in Wohnung"),
                       ({"treffer": [{**T, "fileid": 5}]}, "nicht"), ({"treffer": [T], "erster": True, "laeuft": True}, "noch ein")):
        with pytest.raises(PdfAenderungFehler, match=wort):
            zweites_pdf("Anlage", 5, wert)


# ── Mit echten PDF-Dateien, in der CI ──────────────────────────────────
@pytest.fixture
def bau():
    pypdf = pytest.importorskip("pypdf")
    from pypdf.generic import ArrayObject, DictionaryObject, FloatObject, NameObject, StreamObject, TextStringObject

    def bauen(breiten=(101, 102), felder=()):
        w = pypdf.PdfWriter()
        for b in breiten:
            w.add_blank_page(width=b, height=200)
        refs = ArrayObject()
        for name, typ in felder:
            f = DictionaryObject({NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Widget"),
                                  NameObject("/FT"): NameObject(typ), NameObject("/T"): TextStringObject(name),
                                  NameObject("/Rect"): ArrayObject([FloatObject(x) for x in (10, 10, 90, 30)])})
            if typ == "/Tx":
                f[NameObject("/DA")] = TextStringObject("/Helv 10 Tf 0 g")
            else:
                bilder = DictionaryObject()
                for z in ("/Ja", "/Off"):
                    s = StreamObject()
                    s[NameObject("/Type")], s[NameObject("/Subtype")] = NameObject("/XObject"), NameObject("/Form")
                    s[NameObject("/BBox")] = ArrayObject([FloatObject(x) for x in (0, 0, 80, 20)])
                    bilder[NameObject(z)] = w._add_object(s)
                f[NameObject("/AP")] = DictionaryObject({NameObject("/N"): bilder})
                f[NameObject("/AS")] = NameObject("/Off")
            refs.append(w._add_object(f))
        if felder:
            w.pages[0][NameObject("/Annots")] = refs
            schrift = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                                        NameObject("/BaseFont"): NameObject("/Helvetica"), NameObject("/Encoding"): NameObject("/WinAnsiEncoding")})
            w._root_object[NameObject("/AcroForm")] = DictionaryObject({
                NameObject("/Fields"): refs, NameObject("/DA"): TextStringObject("/Helv 10 Tf 0 g"),
                NameObject("/DR"): DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/Helv"): w._add_object(schrift)})})})
        aus = io.BytesIO()
        w.write(aus)
        return aus.getvalue()
    bauen.lesen = lambda d: pypdf.PdfReader(io.BytesIO(d))
    return bauen


def test_notiz_steht_auf_der_richtigen_seite(bau):
    alt = bau()
    v, neu = ergaenzen(alt, zerlegen("Notiere auf der letzten Seite: Größe prüfen"))
    seiten = bau.lesen(neu).pages
    assert "/Annots" not in seiten[0] and [a.get_object()["/Contents"] for a in seiten[1]["/Annots"]] == ["Größe prüfen"]
    assert v["schritte"] == ["Notiz auf Seite 2: „Größe prüfen“"] and (v["vorher"], v["nachher"]) == (2, 2)
    for nr in (0, 3):
        with pytest.raises(PdfAenderungFehler):
            ergaenzen(alt, zerlegen(f"Notiz auf Seite {nr}: x"))


def test_formularfelder(bau):
    alt = bau(felder=[("Name", "/Tx"), ("Name Kind", "/Tx"), ("Newsletter", "/Btn")])
    v, neu = ergaenzen(alt, zerlegen("Trag im Feld Name Kind Änne Beispiel ein"))
    felder = bau.lesen(neu).get_fields()
    assert felder["Name Kind"]["/V"] == "Änne Beispiel" and not felder["Name"].get("/V")
    assert v["schritte"] == ["Feld „Name Kind“: „Änne Beispiel“"]
    for satz, wert in (("Trag im Feld Name -50 ein", "-50"), ("Setze das Feld Name auf (offen)", "(offen)"),
                       ("Trag im Feld Name mit Balkon ein", "mit Balkon"), ("Trag im Feld Name ein Kind ein", "ein Kind"),
                       ("Setze das Feld Name auf +49 und Co", "+49 und Co")):
        assert bau.lesen(ergaenzen(alt, zerlegen(satz))[1]).get_fields()["Name"]["/V"] == wert
    v, neu2 = ergaenzen(neu, zerlegen("Setze das Feld Name Kind auf Beta"))
    assert v["schritte"] == ["Feld „Name Kind“: „Beta“ statt „Änne Beispiel“"]
    v, neu3 = ergaenzen(neu2, zerlegen("Kreuze Newsletter an"))
    assert bau.lesen(neu3).get_fields()["Newsletter"]["/V"] == "/Ja" and v["schritte"] == ["Feld „Newsletter“ angekreuzt"]
    kreuz = next(a.get_object() for a in bau.lesen(neu3).pages[0]["/Annots"] if a.get_object()["/T"] == "Newsletter")
    assert kreuz["/AS"] == "/Ja"
    for satz, wort in (("Trag im Feld Beruf Tester ein", "Vorhanden: „Name“"), ("Trag im Feld Name ein", "Was soll"),
                       ("Kreuze Werbung an", "gibt es nicht")):
        with pytest.raises(PdfAenderungFehler, match=wort):
            ergaenzen(alt, zerlegen(satz))
    with pytest.raises(PdfAenderungFehler, match="kein ausfüllbares"):
        ergaenzen(bau(), zerlegen("Trag im Feld Name Alpha ein"))


def test_anhaengen_hinten_und_vorn(bau):
    a, b = bau((101, 102)), bau((201,))
    breiten = lambda d: [int(s.mediabox.width) for s in bau.lesen(d).pages]  # noqa: E731
    v, neu = ergaenzen(a, zerlegen("Häng das PDF Anlage an"), (T, b))
    assert breiten(neu) == [101, 102, 201] and v["nachher"] == 3 and "„Anlage.pdf“ aus Wohnung hinten" in v["schritte"][0]
    assert breiten(ergaenzen(a, zerlegen("Häng das PDF Anlage vorne an"), (T, b))[1]) == [201, 101, 102]
    with pytest.raises(PdfAenderungFehler, match="höchstens 100"):
        ergaenzen(a, zerlegen("Häng das PDF Anlage an"), (T, bau((201,) * 99)))


def test_speichern_gilt_auch_fuer_das_zweite_pdf(bau, monkeypatch):
    pdfs, gespeichert = {5: bau(), 9: bau((201,))}, []

    class Dienst:
        datei_bytes = staticmethod(lambda fileid, max_bytes: pdfs[fileid])
        datei_ort = staticmethod(lambda fileid: {"name": "Probe.pdf", "folderid": 7})
        daneben_speichern = staticmethod(lambda *a: gespeichert.append(a) or {"name": a[1], "fileid": 99})
    monkeypatch.setattr(readfree, "_dienst", lambda: Dienst)
    monkeypatch.setattr(readfree.cloud_pdfs, "ergaenzen", lambda *a: None)
    monkeypatch.setattr(readfree.cloud_pdfs, "suche", lambda begriff: {"treffer": [T]})
    satz = "Häng das PDF Anlage an"
    v = json.loads(readfree.aendern_vorschau(readfree.Aenderung(fileid=5, satz=satz)).body)
    auftrag = readfree.Speichern(fileid=5, satz=satz, pruefsumme=v["pruefsumme"])
    readfree.aendern_speichern(auftrag)
    assert len(gespeichert) == 1 and len(bau.lesen(gespeichert[0][2]).pages) == 3
    pdfs[9] = bau((202,))
    with pytest.raises(HTTPException) as e:
        readfree.aendern_speichern(auftrag)
    assert e.value.status_code == 409 and len(gespeichert) == 1
