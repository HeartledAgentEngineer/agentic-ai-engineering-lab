"""PDFs in der ganzen Cloud finden (Issue #849). Erfundene Ordner, kein Netz."""
import json
import threading
import time

import pytest

from app.services.cloud_pdfs import CloudPdfs
from app.services.pcloud_service import PCloudFehler, PCloudZuGross
from app.services.sprachbefehl_service import analysiere_sprachbefehl


def _d(name, nr):
    return {"name": name, "ist_ordner": False, "folderid": None, "fileid": nr, "groesse": 1, "geaendert": "Tue, 05 May 2026 10:00:00 +0000"}


def _o(name, nr):
    return {"name": name, "ist_ordner": True, "folderid": nr, "fileid": None, "groesse": None, "geaendert": None}


class Cloud:
    def __init__(self):
        self.kaputt, self.gross, self.gelesen, self.aeste = set(), set(), [], []
        self.inhalt = {0: [_d("Anleitung Heizung.pdf", 1), _o("Wohnung", 10),
                           _o("Crypto Folder", 66), _o("Leer", 30)],
                       10: [_d("Mietvertrag 2019.pdf", 2), _d("Foto.jpg", 3), _o("Auszug", 11), _o("node_modules", 77), _o(".git", 78)], 11: [_d("Übergabe-Protokoll.PDF", 4)], 30: []}

    def liste(self, nr):
        self.gelesen.append(nr)
        if nr in self.kaputt:
            raise PCloudFehler("weg")
        return self.inhalt[nr]

    def baum(self, nr, max_bytes, timeout):
        self.aeste.append(nr)
        if nr in self.gross:
            raise PCloudZuGross("gross")
        return {"folderid": nr, "contents": [
            {"name": e["name"], "isfolder": True, **self.baum(e["folderid"], max_bytes, timeout)} if e["ist_ordner"]
            else {"name": e["name"], "fileid": e["fileid"], "modified": e["geaendert"]} for e in self.liste(nr)
            if e["folderid"] not in (77, 78)]}


@pytest.fixture
def cloud():
    return Cloud()


@pytest.fixture
def dienst(cloud, tmp_path):
    return CloudPdfs(cloud, str(tmp_path / "cloud_pdfs.json"))


def _suche(dienst, begriff):
    stand = dienst.suche(begriff)
    for _ in range(300):
        if not stand["laeuft"]:
            return stand["treffer"]
        time.sleep(0.01)
        stand = dienst.suche(begriff, nachfrage=True)
    raise AssertionError("haengt")


@pytest.mark.parametrize("begriff,erwartet", [
    ("Mietvertrag", [(2, True)]), ("mietvertrak", [(2, True)]), ("Übergabe Protokoll", [(4, True)]),
    ("uebergabeprotokoll", [(4, True)]), ("Wohnung", [(2, False), (4, False)]), ("Mietvertrag Wohnung", [(2, False)]),
    ("Heizung", [(1, True)]), ("Foto", []), ("Mietvertrag Bratpfanne", [])])
def test_findet_in_allen_ordnern_ueber_name_und_ordner(dienst, begriff, erwartet):
    assert sorted((t["fileid"], t["genau"]) for t in _suche(dienst, begriff)) == erwartet


def test_treffer_nennt_ordner_und_tag_gesperrte_und_technische_bleiben_zu(dienst, cloud):
    assert _suche(dienst, "Protokoll") == [
        {"name": "Übergabe-Protokoll.PDF", "fileid": 4, "ordner": "Wohnung/Auszug", "datum": "2026-05-05", "genau": True}]
    assert sorted(cloud.gelesen) == [0, 10, 11, 30]


def test_verzeichnis_bleibt_nach_neustart_und_wird_bei_leerer_suche_erneuert(dienst, cloud, tmp_path):
    _suche(dienst, "Heizung")
    cloud.gelesen.clear()
    neu = CloudPdfs(cloud, dienst._ablage)
    assert neu.suche("Heizung")["treffer"] and not neu.suche("Gibtsnicht")["laeuft"] and not cloud.gelesen
    cloud.inhalt[30] = [_d("Zeugnis.pdf", 9)]
    ablage = tmp_path / "cloud_pdfs.json"
    daten = json.loads(ablage.read_text(encoding="utf-8"))
    ablage.write_text(json.dumps({**daten, "zeit": time.time() - 7200}), encoding="utf-8")
    alt = CloudPdfs(cloud, str(ablage))
    assert alt.suche("Heizung")["laeuft"] is False
    assert [t["fileid"] for t in _suche(alt, "Zeugnis")] == [9]


def test_zu_grosser_ast_wird_geteilt(dienst, cloud):
    cloud.gross = {10}
    assert [t["ordner"] for t in _suche(dienst, "Protokoll")] == ["Wohnung/Auszug"] and _suche(dienst, "Mietvertrag")
    assert sorted(cloud.aeste) == [10, 11, 30]                 # technische Ordner werden gar nicht erst gefragt


def test_obergrenze_laesst_das_tiefste_weg_und_sagt_es(dienst, cloud, monkeypatch):
    cloud.gross = {10}
    monkeypatch.setattr("app.services.cloud_pdfs.HOECHSTENS_AESTE", 0)
    assert _suche(dienst, "Mietvertrag") and not _suche(dienst, "Protokoll")
    assert dienst.suche("Protokoll")["teilweise"] is True


def test_erste_treffer_schon_waehrend_des_lesens(dienst, cloud):
    cloud.gross = {10}
    warten, original = threading.Event(), cloud.liste
    cloud.liste = lambda nr: (warten.wait(5) if nr == 11 else None, original(nr))[1]
    dienst.suche("Mietvertrag")
    for _ in range(300):
        stand = dienst.suche("Mietvertrag", nachfrage=True)
        if stand["treffer"]:
            break
        time.sleep(0.01)
    assert stand["laeuft"] and stand["erster"] and stand["treffer"][0]["fileid"] == 2
    warten.set()
    assert _suche(dienst, "Protokoll") and not dienst.suche("Protokoll")["erster"]


def test_nicht_erreichbar_ist_kein_leeres_ergebnis(dienst, cloud, caplog):
    cloud.kaputt = {10, 11}
    with pytest.raises(PCloudFehler):
        _suche(dienst, "Mietvertrag")
    cloud.kaputt = set()
    assert _suche(dienst, "Mietvertrag") and "Mietvertrag" not in caplog.text and "Wohnung" not in caplog.text


@pytest.mark.parametrize("kaputt", [False, True])
def test_einlesen_endet_waehrend_der_antwort(dienst, cloud, kaputt):
    def sofort():
        dienst._laeuft, dienst._fehler = True, None
        dienst._einlesen()
    dienst._anstossen = sofort
    cloud.kaputt = {10, 11} if kaputt else set()
    if kaputt:
        with pytest.raises(PCloudFehler):
            dienst.suche("Mietvertrag")
    else:
        assert [t["fileid"] for t in dienst.suche("Mietvertrag")["treffer"]] == [2]


@pytest.mark.parametrize("satz,begriff,vorlesen", [
    ("Suche PDF Probe", "Probe", False),
    ("Paul, such mal bitte das PDF Mietvertrag in meiner Cloud.", "Mietvertrag", False),
    ("Ey, such mir in der Cloud nach dem Mietvertrag Neustadt", "Mietvertrag Neustadt", False),
    ("Kannst du mir das PDF über die Heizung öffnen?", "Heizung", False),
    ("Öffne die PDF-Datei Rechnung und Garantie aus meiner pCloud", "Rechnung und Garantie", False),
    ("Lies mir das PDF Mietvertrag vor", "Mietvertrag", True),
    ("Such das PDF Mietvertrag in der Cloud und lies es mir vor", "Mietvertrag", True),
    ("Kannst du mir das PDF Mietvertrag vorlesen", "Mietvertrag", True)])
def test_freie_saetze(satz, begriff, vorlesen):
    e = analysiere_sprachbefehl(satz)
    assert (e["aktion"], e["parameter"]) == ("pdf_suchen", {"begriff": begriff, "vorlesen": vorlesen}) and len(e["aktionen"]) == 1


@pytest.mark.parametrize("satz", [
    "Was steht in dem PDF Mietvertrag?", "Zeig mir, wie ich ein PDF erstelle", "Such in der Cloud nach Bildern vom Zelt",
    "Such im Internet nach einem PDF über Zelte", "Such das PDF Mietvertrag auf dem PC", "Öffne das PDF",
    "Öffne den PDF-Reader", "Ich habe heute ein PDF in der Cloud gefunden", "Lies mir meine Nachrichten vor", "Suche Mietvertrag"])
def test_andere_saetze_bleiben_beim_agenten(satz):
    assert analysiere_sprachbefehl(satz).get("aktion") != "pdf_suchen"
