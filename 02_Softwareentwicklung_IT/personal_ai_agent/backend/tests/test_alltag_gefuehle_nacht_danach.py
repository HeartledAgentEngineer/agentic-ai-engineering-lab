"""Gefühle am Tag und die Nacht danach (16.11.2026). Nur erfundene Daten.

Gegenstück zu ``gefuehle_nach_schlaf_text`` (Nacht → Gefühle am Tag): hier Grundgefühl am Tag D →
Schlafdauer der Nacht zum D+1, je Gefühl Tage mit gegen Tage ohne dieses Gefühl.
"""
from __future__ import annotations

from datetime import date, timedelta

from app.services import alltag_auswertung as aw

START = date(2026, 11, 1)


def _tag(i: int) -> str:
    return (START + timedelta(days=i)).isoformat()


def _nacht(i: int, stunden_schlaf: float):
    """Nacht zum Tag i: Aufwachen 07:00, Beginn entsprechend früher."""
    minuten = int(stunden_schlaf * 60)
    beginn_h, beginn_m = divmod(7 * 60 - minuten, 60)
    tag_beginn = _tag(i - 1) if beginn_h < 0 else _tag(i)
    beginn = f"{tag_beginn}T{beginn_h % 24:02d}:{beginn_m:02d}"
    return {"quelle_kennung": f"n{i}", "beginn": f"{beginn}:00+01:00", "ende": f"{_tag(i)}T07:00:00+01:00", "phasen": []}


def _stunde(i: int, gefuehle, stimmung: int = 3):
    return {"art": "stunde", "von": f"{_tag(i)}T18:00:00+01:00", "bis": f"{_tag(i)}T19:00:00+01:00",
            "stimmung": stimmung, "gefuehle": list(gefuehle), "explizite_zeit": True}


# Tage 0–11. Angst an 0, 3, 6, 9 → Nacht danach 5 Std.; sonst 8 Std.
# Freude an 1, 2, 4, 5; Gleichmut an 7, 8, 10, 11.
ANGST, FREUDE, GLEICHMUT = (0, 3, 6, 9), (1, 2, 4, 5), (7, 8, 10, 11)


def _gefuehl(i: int) -> str:
    return "Angst" if i in ANGST else "Freude" if i in FREUDE else "Gleichmut"


STUNDEN = [_stunde(i, [_gefuehl(i)]) for i in range(12)]
NAECHTE = [_nacht(i + 1, 5 if i in ANGST else 8) for i in range(12)]


def test_vergleich_je_gefuehl_nach_unterschied():
    assert aw.gefuehle_nacht_danach_text(NAECHTE, STUNDEN) == (
        "Gefühle am Tag und die Nacht danach (12 Tage mit Gefühlen): Nach Tagen mit Angst schliefst du "
        "im Schnitt 5 Std. (4 Tage), an den übrigen 8 Std. (8 Tage); nach Tagen mit Freude 8 Std. (4 Tage), "
        "an den übrigen 6 Std. 30 Min. (8 Tage); nach Tagen mit Gleichmut 8 Std. (4 Tage), an den übrigen "
        "6 Std. 30 Min. (8 Tage). Nur ein Zusammenhang, kein Beweis.")


def test_hoechstens_drei_gefuehle():
    # Ärger zusätzlich an 3 Tagen: vier Gefühle erfüllen die Mindestzahl, gezeigt werden drei.
    stunden = [_stunde(i, [_gefuehl(i)] + (["Ärger"] if i in (0, 3, 6) else [])) for i in range(12)]
    text = aw.gefuehle_nacht_danach_text(NAECHTE, stunden)
    assert text.count("nach Tagen mit") + text.count("Nach Tagen mit") == 3
    # Größter Unterschied zuerst: Angst 5 Std. gegen 8 Std. (-3 Std.), Ärger 5 Std. gegen
    # 7 Std. 40 Min. (-2 Std. 40 Min.), Freude/Gleichmut +1 Std. 30 Min. -> Angst, Ärger, Freude.
    assert text.index("mit Angst") < text.index("mit Ärger")


def test_gefuehl_unter_drei_tagen_fehlt():
    stunden = [_stunde(i, [_gefuehl(i)] + (["Trauer"] if i in (1, 2) else [])) for i in range(12)]
    assert "Trauer" not in aw.gefuehle_nacht_danach_text(NAECHTE, stunden)


def test_ohne_nacht_danach_zaehlt_der_tag_nicht():
    # Nacht zum Tag 12 fehlt -> Tag 11 fällt heraus: 11 Tage, Gleichmut nur noch 3 Tage.
    naechte = [n for n in NAECHTE if n["quelle_kennung"] != "n12"]
    text = aw.gefuehle_nacht_danach_text(naechte, STUNDEN)
    assert "(11 Tage mit Gefühlen)" in text and "Gleichmut 8 Std. (3 Tage)" in text


def test_tag_ohne_gefuehle_zaehlt_in_keiner_gruppe():
    stunden = STUNDEN + [_stunde(i, []) for i in range(12, 15)]
    naechte = NAECHTE + [_nacht(i + 1, 4) for i in range(12, 15)]
    # Die drei Tage ohne Gefühle (Nacht danach 4 Std.) dürfen "an den übrigen" nicht senken.
    assert aw.gefuehle_nacht_danach_text(naechte, stunden) == aw.gefuehle_nacht_danach_text(NAECHTE, STUNDEN)


def test_zu_wenige_tage():
    assert aw.gefuehle_nacht_danach_text(NAECHTE[:3], STUNDEN[:3]) is None


def test_kein_gefuehl_mit_genug_tagen_in_beiden_gruppen():
    # Jeden Tag dasselbe Gefühl: keine Tage "ohne" -> kein Vergleich.
    stunden = [_stunde(i, ["Freude"]) for i in range(12)]
    assert aw.gefuehle_nacht_danach_text(NAECHTE, stunden) is None


def test_im_chat_protokoll():
    text = aw.protokoll_text(STUNDEN, NAECHTE, schwaerzen=lambda t: t, einzeln=False)
    assert "Gefühle am Tag und die Nacht danach (12 Tage mit Gefühlen)" in text


def test_in_der_wochenuebersicht():
    # Woche bis Tag 11: Tage 5–11. Angst an 6, 9 + zusätzlich 5 -> 3 Tage mit, 4 ohne.
    stunden = [_stunde(i, ["Angst" if i in (5, 6, 9) else "Freude"]) for i in range(5, 12)]
    naechte = [_nacht(i + 1, 5 if i in (5, 6, 9) else 8) for i in range(5, 12)]
    w = aw.woche(stunden, naechte, _tag(11))
    treffer = [t for t in w["erkenntnisse"] if t.startswith("Gefühle am Tag und die Nacht danach")]
    # Freude (+3 Std.) und Angst (-3 Std.) gleichauf: Reihenfolge der Grundgefühle, Freude zuerst.
    assert len(treffer) == 1
    assert "(7 Tage mit Gefühlen): Nach Tagen mit Freude schliefst du im Schnitt 8 Std. (4 Tage)" in treffer[0]
    assert "nach Tagen mit Angst 5 Std. (3 Tage), an den übrigen 8 Std. (4 Tage)" in treffer[0]
