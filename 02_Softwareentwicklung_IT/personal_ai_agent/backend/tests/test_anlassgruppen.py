"""Prüfungen für die Anlassgruppen (Schritt 1, 12.11.2026).

Synthetisch: temporäre Geschichten-Datei (ERZAEHL_GESCHICHTEN_PFAD), keine
echten Anlässe, kein Netz.

Aufruf:
    cd backend && .venv/Scripts/python -m pytest tests/test_anlassgruppen.py -q
"""

from __future__ import annotations

import json
import os

import pytest

from app.services import anlassgruppen


@pytest.fixture()
def gruppen_datei(tmp_path, monkeypatch):
    ziel = tmp_path / "geschichten.jsonl"
    monkeypatch.setenv("ERZAEHL_GESCHICHTEN_PFAD", str(ziel))
    return tmp_path / "anlassgruppen.jsonl"


def test_anlegen_und_lesen(gruppen_datei):
    ergebnis = anlassgruppen.gruppe_speichern("Urlaub 2003", ["O-1", "E-2"], tage=[{"datum": "2003-10-02", "titel": "Strand"}])
    assert ergebnis["gruppe_id"].startswith("G-")
    gruppen = anlassgruppen.gruppen_liste()
    assert len(gruppen) == 1
    g = gruppen[0]
    assert g["titel"] == "Urlaub 2003" and g["anzahl"] == 2
    assert g["tage"] == [{"datum": "2003-10-02", "titel": "Strand", "notiz": ""}]
    assert gruppen_datei.is_file()  # Datei liegt neben den Geschichten


def test_aendern_gewinnnt_und_datei_bleibt_append_only(gruppen_datei):
    erste = anlassgruppen.gruppe_speichern("Oktober 2003", ["O-1"])
    zweite = anlassgruppen.gruppe_speichern("Oktober 2003 (gebündelt)", ["O-1", "O-2"], gruppe_id=erste["gruppe_id"])
    assert zweite["gruppe_id"] == erste["gruppe_id"]
    gruppen = anlassgruppen.gruppen_liste()
    assert len(gruppen) == 1 and gruppen[0]["titel"] == "Oktober 2003 (gebündelt)"
    zeilen = [z for z in gruppen_datei.read_text(encoding="utf-8").splitlines() if z.strip()]
    assert len(zeilen) == 2  # die alte Fassung bleibt erhalten (Rückweg)


def test_tage_werden_sortiert_ohne_datum_ans_ende(gruppen_datei):
    g = anlassgruppen.gruppe_speichern("Urlaub", ["O-1"], tage=[
        {"datum": "", "titel": "ohne Datum"},
        {"datum": "2003-10-03", "titel": "Tag 2"},
        {"datum": "2003-10-02", "titel": "Tag 1"},
    ])
    assert [t["datum"] for t in g["tage"]] == ["2003-10-02", "2003-10-03", ""]


def test_kennungen_doppelt_zaehlt_einmal(gruppen_datei):
    g = anlassgruppen.gruppe_speichern("Urlaub", ["O-1", "O-1", " O-2 ", ""])
    assert g["kennungen"] == ["O-1", "O-2"]


def test_leerer_titel_ist_ein_fehler(gruppen_datei):
    with pytest.raises(anlassgruppen.GruppenFehler):
        anlassgruppen.gruppe_speichern("   ", ["O-1"])


def test_ohne_kennung_ist_ein_fehler(gruppen_datei):
    with pytest.raises(anlassgruppen.GruppenFehler):
        anlassgruppen.gruppe_speichern("Urlaub", [])


def test_kaputtes_datum_ist_ein_fehler(gruppen_datei):
    with pytest.raises(anlassgruppen.GruppenFehler):
        anlassgruppen.gruppe_speichern("Urlaub", ["O-1"], tage=[{"datum": "02.10.2003", "titel": "x"}])


def test_unbekannte_gruppe_ist_ein_fehler(gruppen_datei):
    with pytest.raises(anlassgruppen.GruppenFehler):
        anlassgruppen.gruppe_speichern("Urlaub", ["O-1"], gruppe_id="G-ffffffffff")


def test_defekte_zeile_stoert_nicht(gruppen_datei):
    gruppen_datei.write_text('kaputt\n{"gruppe_id": "G-aaa", "titel": "Ok"}\n', encoding="utf-8")
    gruppen = anlassgruppen.gruppen_liste()
    assert len(gruppen) == 1 and gruppen[0]["titel"] == "Ok"

def test_tag_notiz_wird_gespeichert(gruppen_datei):
    """Erinnerung je Tag (15.11.2026): die Notiz kommt mit zurück."""
    g = anlassgruppen.gruppe_speichern(
        "Mallorca 2003", ["O-1"],
        tage=[{"datum": "2003-10-02", "titel": "Strand", "notiz": "Erster Tag am Meer."}])
    assert g["tage"][0]["notiz"] == "Erster Tag am Meer."


def test_tag_notiz_zu_lang_faellt_auf(gruppen_datei):
    with pytest.raises(anlassgruppen.GruppenFehler):
        anlassgruppen.gruppe_speichern(
            "Urlaub", ["O-1"], tage=[{"datum": "2003-10-02", "titel": "x", "notiz": "y" * 501}])

def test_gruppe_aufloesen_verschwindet_aus_der_liste(gruppen_datei):
    """15.11.2026: auflösen nimmt den Oberanlass aus der Liste; die Anlässe
    bleiben eigenständig erhalten (nichts wird gelöscht)."""
    g = anlassgruppen.gruppe_speichern("Mallorca 2003", ["O-1", "O-2"])
    assert len(anlassgruppen.gruppen_liste()) == 1
    ergebnis = anlassgruppen.gruppe_aufloesen(g["gruppe_id"])
    assert ergebnis["ok"] is True
    assert anlassgruppen.gruppen_liste() == []
    assert anlassgruppen.gruppe_aufloesen("G-gibtsnicht")["ok"] is False


def test_mehrere_aktive_gruppen_mit_gleichem_titel_werden_dedupliziert(gruppen_datei):
    """Test 1: 'Mallorca-Urlaub 2003' und 'Mallorca Urlaub 2003' werden zu einer kanonischen Gruppe."""
    # Zwei synthetische Zeilen mit unterschiedlichen IDs aber gleichem Titel direkt schreiben
    z1 = {"gruppe_id": "G-alt1", "titel": "Mallorca-Urlaub 2003", "kennungen": ["O-1", "O-2"], "tage": [], "zeit": "2026-11-15T10:00:00"}
    z2 = {"gruppe_id": "G-neu2", "titel": "Mallorca Urlaub 2003", "kennungen": ["O-2", "O-3"], "tage": [{"datum": "2003-07-01", "titel": "Ankunft"}], "zeit": "2026-11-18T12:00:00"}
    with open(gruppen_datei, "w", encoding="utf-8") as f:
        f.write(json.dumps(z1) + "\n" + json.dumps(z2) + "\n")

    gruppen = anlassgruppen.gruppen_laden()
    assert len(gruppen) == 1
    g = gruppen[0]
    assert g["gruppe_id"] == "G-neu2"  # zeitlich neuere Fassung gewinnt
    assert set(g["kennungen"]) == {"O-1", "O-2", "O-3"}
    assert len(g["tage"]) == 1 and g["tage"][0]["titel"] == "Ankunft"


def test_aktive_gruppe_fuer_titel_und_kein_duplikat_ohne_id(gruppen_datei):
    """Test 2: _aktive_gruppe_fuer_titel findet Gruppen titelgenau; erneutes Speichern ohne ID aktualisiert."""
    erste = anlassgruppen.gruppe_speichern("Mallorca-Urlaub 2003", ["O-1"])
    gefunden = anlassgruppen._aktive_gruppe_fuer_titel("Mallorca Urlaub 2003")
    assert gefunden is not None
    assert gefunden["gruppe_id"] == erste["gruppe_id"]

    # Speichern ohne gruppe_id mit gleichem Namen aktualisiert die bestehende Gruppe
    zweite = anlassgruppen.gruppe_speichern("Mallorca Urlaub 2003", ["O-2"])
    assert zweite["gruppe_id"] == erste["gruppe_id"]
    assert "O-1" in zweite["kennungen"] and "O-2" in zweite["kennungen"]

    # In der Liste existiert weiterhin genau eine Gruppe
    assert len(anlassgruppen.gruppen_liste()) == 1


def test_alias_karte_und_kanonische_id_nur_fuer_aktive_gruppen(gruppen_datei):
    """Test 3: _alias_karte leitet sekundäre aktive IDs weiter; aufgelöste Gruppen werden nicht aliasiert."""
    z1 = {"gruppe_id": "G-alt", "titel": "Mallorca 2003", "kennungen": ["O-1"], "zeit": "2026-11-15T10:00:00"}
    z2 = {"gruppe_id": "G-neu", "titel": "Mallorca 2003", "kennungen": ["O-2"], "zeit": "2026-11-18T10:00:00"}
    # Eine dritte Gruppe, die aufgelöst ist:
    z3 = {"gruppe_id": "G-aufgeloest", "titel": "Mallorca 2003", "kennungen": ["O-3"], "zeit": "2026-11-19T10:00:00", "aufgeloest": True}
    with open(gruppen_datei, "w", encoding="utf-8") as f:
        f.write(json.dumps(z1) + "\n" + json.dumps(z2) + "\n" + json.dumps(z3) + "\n")

    alias = anlassgruppen._alias_karte()
    assert alias.get("G-alt") == "G-neu"
    # G-aufgeloest darf NICHT aliasiert werden
    assert "G-aufgeloest" not in alias
    assert anlassgruppen._kanonische_id("G-alt") == "G-neu"
    assert anlassgruppen._kanonische_id("G-neu") == "G-neu"
    assert anlassgruppen._kanonische_id("G-aufgeloest") == "G-aufgeloest"


def test_gruppe_aufloesen_neutralisiert_sekundaere_zeilen(gruppen_datei):
    """Test 4: gruppe_aufloesen neutralisiert auch sekundäre Zeilen mit aufgeloest: True."""
    z1 = {"gruppe_id": "G-alt", "titel": "Mallorca 2003", "kennungen": ["O-1"], "zeit": "2026-11-15T10:00:00"}
    z2 = {"gruppe_id": "G-neu", "titel": "Mallorca 2003", "kennungen": ["O-2"], "zeit": "2026-11-18T10:00:00"}
    with open(gruppen_datei, "w", encoding="utf-8") as f:
        f.write(json.dumps(z1) + "\n" + json.dumps(z2) + "\n")

    assert len(anlassgruppen.gruppen_liste()) == 1
    # Lösen über sekundäre ID auf
    ergebnis = anlassgruppen.gruppe_aufloesen("G-alt")
    assert ergebnis["ok"] is True

    # Beide IDs müssen aufgelöst sein
    assert anlassgruppen.gruppen_liste() == []
    assert len(anlassgruppen._alias_karte()) == 0


def test_gruppe_speichern_bewahrt_notiz_und_geschichte_bei_none(gruppen_datei):
    """Teil-Updates ohne notiz/geschichte dürfen bestehende Inhalte nicht löschen."""
    g = anlassgruppen.gruppe_speichern(
        "Ostsee 2005",
        ["E-1"],
        notiz="Wir wohnten direkt am Deich.",
    )
    mit_geschichte = anlassgruppen.gruppe_geschichte_speichern(
        g["gruppe_id"],
        "Ein wunderbarer Sommer an der Ostsee.",
        perspektive="erzaehler",
    )
    assert mit_geschichte["notiz"] == "Wir wohnten direkt am Deich."
    assert mit_geschichte["geschichte"] == "Ein wunderbarer Sommer an der Ostsee."
    assert mit_geschichte["geschichte_perspektive"] == "erzaehler"

    # Unteranlass ergänzen, ohne notiz/geschichte mitzugeben (None): beide bleiben
    nach_update = anlassgruppen.gruppe_speichern(
        "Ostsee 2005",
        ["E-1", "E-2"],
        gruppe_id=g["gruppe_id"],
    )
    assert nach_update["notiz"] == "Wir wohnten direkt am Deich."
    assert nach_update["geschichte"] == "Ein wunderbarer Sommer an der Ostsee."

    # Explizites "" leert notiz bewusst, lässt geschichte aber stehen
    nach_leeren = anlassgruppen.gruppe_speichern(
        "Ostsee 2005",
        ["E-1", "E-2"],
        gruppe_id=g["gruppe_id"],
        notiz="",
    )
    assert nach_leeren["notiz"] == ""
    assert nach_leeren["geschichte"] == "Ein wunderbarer Sommer an der Ostsee."


def test_oberanlass_vorschau_geschichte_und_routen(tmp_path, monkeypatch):
    """Vorschau kappt auf max_bilder=8, sortiert chronologisch; Geschichte nutzt eigene Notizen."""
    from fastapi.testclient import TestClient
    from app.config import settings
    from app.main import app
    from app.services import erzaehl_service

    ereignisse_datei = tmp_path / "ereignisse.jsonl"
    geschichten_datei = tmp_path / "geschichten.jsonl"
    monkeypatch.setenv("ERZAEHL_EREIGNISSE_PFAD", str(ereignisse_datei))
    monkeypatch.setenv("ERZAEHL_GESCHICHTEN_PFAD", str(geschichten_datei))
    monkeypatch.setattr(settings, "api_key", "oberanlass-geheim")

    e1 = {
        "kennung": "E-10",
        "titel": "Erster Strandtag",
        "datum": "2003-07-02",
        "jahr": 2003,
        "anzahl_dateien": 12,
        "datei_kennungen": [f"10{i}" for i in range(12)],
    }
    e2 = {
        "kennung": "E-11",
        "titel": "Anreise",
        "datum": "2003-07-01",
        "jahr": 2003,
        "anzahl_dateien": 3,
        "datei_kennungen": ["201", "202", "203"],
    }
    ereignisse_datei.write_text(
        json.dumps(e2) + "\n" + json.dumps(e1) + "\n",
        encoding="utf-8",
    )
    geschichten_datei.write_text("", encoding="utf-8")

    # Eigene Notiz am Unteranlass + eigene Notiz am Oberanlass
    erzaehl_service.geschichte_speichern("E-10", "Warmes Wasser und viel Wind.", "tippen")
    g = anlassgruppen.gruppe_speichern(
        "Mallorca 2003",
        ["E-10", "E-11"],
        tage=[{"datum": "2003-07-01", "titel": "Flug", "notiz": "Früh am Flughafen."}],
        notiz="Familienurlaub komplett.",
    )

    vorschau = erzaehl_service.oberanlass_vorschau(g["gruppe_id"], max_bilder=8)
    assert vorschau["ok"] is True
    assert vorschau["gesamt_bilder"] == 15
    assert [u["kennung"] for u in vorschau["unteranlaesse"]] == ["E-11", "E-10"]  # chronologisch!
    assert len(vorschau["unteranlaesse"][0]["vorschau_dateien"]) == 3
    assert len(vorschau["unteranlaesse"][1]["vorschau_dateien"]) == 8  # auf max. 8 gekappt
    assert vorschau["unteranlaesse"][1]["anzahl_dateien"] == 12

    # HTTP-Routen hinter require_api_key
    c = TestClient(app)
    assert c.get(f"/api/erzaehlen/anlassgruppen/{g['gruppe_id']}/vorschau").status_code == 401
    r_v = c.get(
        f"/api/erzaehlen/anlassgruppen/{g['gruppe_id']}/vorschau?max_bilder=8",
        headers={"X-API-Key": "oberanlass-geheim"},
    )
    assert r_v.status_code == 200
    assert r_v.json()["unteranlaesse"][1]["vorschau_dateien"] == [100 + i for i in range(8)]

    r_g = c.post(
        f"/api/erzaehlen/anlassgruppen/{g['gruppe_id']}/geschichte",
        json={"perspektive": "ich"},
        headers={"X-API-Key": "oberanlass-geheim"},
    )
    assert r_g.status_code == 200
    daten_g = r_g.json()
    assert daten_g["ok"] is True and daten_g["geschichte"].strip()
    assert "Familienurlaub komplett" in daten_g["daten"]["notiz"]
    assert "Warmes Wasser und viel Wind" in daten_g["daten"]["notiz"]

    # Append-only gespeichert & über gruppe_holen abrufbar
    geladen = anlassgruppen.gruppe_holen(g["gruppe_id"])
    assert geladen["geschichte"] == daten_g["geschichte"]
    assert c.get(
        "/api/erzaehlen/anlassgruppen/G-unbekannt/vorschau",
        headers={"X-API-Key": "oberanlass-geheim"},
    ).status_code == 404

