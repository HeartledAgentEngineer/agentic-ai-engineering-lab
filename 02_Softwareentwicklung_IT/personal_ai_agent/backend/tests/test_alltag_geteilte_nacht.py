"""Eine Nacht je Tag, auch wenn sie geteilt ist (11.11.2026). Nur erfundene Daten.

Fehler: ``_naechte_je_tag`` behielt bei mehreren Nacht-Blöcken zum selben Tag nur den letzten.
1. Geteilte Nacht (Wachlücke über 3 Std.) zählte nur mit dem zweiten Teil.
2. Ein Abendschlaf am selben Tag (kein Nickerchen, z. B. 20:00–23:30) ersetzte die ganze Nacht.
Regel jetzt: Zur Nacht zum Tag D zählen die Blöcke, die vor D 12:00 beginnen; mehrere davon werden
zusammengezählt, die Lücke dazwischen ist eine Wachphase.
"""
from __future__ import annotations

from app.services import alltag_auswertung as aw


def _schlaf(kennung: str, beginn: str, ende: str):
    return {"quelle_kennung": kennung, "beginn": f"{beginn}:00+01:00", "ende": f"{ende}:00+01:00", "phasen": []}


def _stunde(tag: str, stimmung: int):
    return {"art": "stunde", "von": f"{tag}T10:00:00+01:00", "bis": f"{tag}T11:00:00+01:00",
            "stimmung": stimmung, "explizite_zeit": True}


GETEILT = [_schlaf("a", "2026-11-09T22:00", "2026-11-10T01:00"),
           _schlaf("b", "2026-11-10T05:30", "2026-11-10T08:00")]


def test_geteilte_nacht_wird_zusammengezaehlt():
    nacht = aw._naechte_je_tag(GETEILT)["2026-11-10"]
    assert nacht["schlaf_min"] == 180 + 150
    assert nacht["einschlafen"] == "22:00" and nacht["aufwachen"] == "08:00"


def test_luecke_ist_eine_wachphase():
    nacht = aw._naechte_je_tag(GETEILT)["2026-11-10"]
    einzeln = [aw._naechte_je_tag([s])["2026-11-10"] for s in GETEILT]
    assert nacht["wach_phasen"] == sum(n["wach_phasen"] for n in einzeln) + 1
    assert nacht["wach_min"] == sum(n["wach_min"] for n in einzeln) + 270
    # Hermes-Hinweis: Listen beider Teile, nicht nur des zweiten.
    for feld in ("abschnitte", "wachphasen", "phasen"):
        assert nacht[feld] == einzeln[0][feld] + einzeln[1][feld], feld
    assert len(nacht["abschnitte"]) == 2


def test_abendschlaf_ersetzt_die_nacht_nicht():
    naechte = [_schlaf("n", "2026-11-09T23:00", "2026-11-10T07:00"),
               _schlaf("abend", "2026-11-10T20:00", "2026-11-10T23:30")]
    nacht = aw._naechte_je_tag(naechte)["2026-11-10"]
    assert nacht["schlaf_min"] == 480 and nacht["einschlafen"] == "23:00" and nacht["aufwachen"] == "07:00"


def test_nur_abendschlaf_ist_keine_nacht_zum_selben_tag():
    naechte = [_schlaf("abend", "2026-11-10T20:00", "2026-11-10T23:30")]
    assert "2026-11-10" not in aw._naechte_je_tag(naechte)


def test_abendschlaf_ist_der_anfang_der_naechsten_nacht():
    # Hermes R2: erster Teil endet vor Mitternacht, Lücke 4 Std. – trotzdem eine Nacht zum 10.11.
    naechte = [_schlaf("a", "2026-11-09T22:00", "2026-11-09T23:30"),
               _schlaf("b", "2026-11-10T03:30", "2026-11-10T07:30")]
    je_tag = aw._naechte_je_tag(naechte)
    assert set(je_tag) == {"2026-11-10"}
    nacht = je_tag["2026-11-10"]
    assert nacht["schlaf_min"] == 90 + 240 and nacht["einschlafen"] == "22:00" and nacht["aufwachen"] == "07:30"
    assert nacht["wach_min"] == 240 and nacht["nacht_zum"] == "2026-11-10"


def test_abendschlaf_allein_ist_keine_nacht():
    # Ohne Morgenteil hätte die "Nacht zum 11.11." ein Aufwachen am Vorabend – das verfälscht Aufwach-Auswertungen.
    naechte = [_schlaf("abend", "2026-11-10T20:00", "2026-11-10T23:30")]
    assert aw._naechte_je_tag(naechte) == {}


def test_spaeter_nachmittag_ist_kein_nachtanfang():
    # Beginn 17 Uhr (vor 18 Uhr), über 3 Std.: gehört nicht zur folgenden Nacht.
    naechte = [_schlaf("tag", "2026-11-09T17:00", "2026-11-09T20:30"),
               _schlaf("n", "2026-11-10T02:00", "2026-11-10T07:00")]
    assert aw._naechte_je_tag(naechte)["2026-11-10"]["schlaf_min"] == 300


def test_langer_tagschlaf_ist_keine_nacht():
    # Beginn zwischen 12 und 18 Uhr, über 3 Std.: weder Nickerchen noch Nacht.
    naechte = [_schlaf("tag", "2026-11-10T13:00", "2026-11-10T17:00")]
    assert aw._naechte_je_tag(naechte) == {}


def test_einfache_nacht_unveraendert():
    naechte = [_schlaf("n", "2026-11-09T23:00", "2026-11-10T07:00")]
    nacht = aw._naechte_je_tag(naechte)["2026-11-10"]
    block = [b for b in aw.schlafbloecke(naechte) if not b["nickerchen"]][0]
    assert nacht == block


def test_spaeter_morgenschlaf_zaehlt_zur_nacht():
    # Nach Schichtende: Schlaf 08:00–15:00 beginnt vor 12 Uhr und ist die Nacht zum Tag.
    naechte = [_schlaf("schicht", "2026-11-10T08:00", "2026-11-10T15:00")]
    assert aw._naechte_je_tag(naechte)["2026-11-10"]["schlaf_min"] == 420


def test_nickerchen_bleibt_draussen():
    naechte = [_schlaf("n", "2026-11-09T23:00", "2026-11-10T07:00"),
               _schlaf("nick", "2026-11-10T14:00", "2026-11-10T14:30")]
    assert aw._naechte_je_tag(naechte)["2026-11-10"]["schlaf_min"] == 480


def test_auswertung_sieht_die_ganze_nacht():
    # Vier Tage mit Stimmung; die geteilte Nacht muss mit 5,5 Std. in die Kurz-/Lang-Teilung.
    naechte = list(GETEILT) + [_schlaf(f"n{t}", f"2026-11-{t - 1:02d}T23:00", f"2026-11-{t:02d}T07:00")
                               for t in (11, 12, 13)]
    stunden = [_stunde(f"2026-11-{t:02d}", s) for t, s in ((10, 2), (11, 4), (12, 4), (13, 4))]
    schlaf = sorted(n["schlaf_min"] for n, _ in aw._nacht_und_tag(naechte, stunden))
    assert schlaf == [330, 480, 480, 480]
    # Ohne Reparatur ginge nur der zweite Teil (150 Min.) in die Auswertung.
    assert "(bis 8 Std.) lag die Stimmung im Schnitt bei 3,0" in aw.verknuepfung_text(naechte, stunden)
