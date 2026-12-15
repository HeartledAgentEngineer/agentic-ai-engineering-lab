"""Alltagsprotokoll-Export S1/EXPORT (neu gebaut 11.11.2026): nur erfundene Daten, kein IO.

Vertrag: `.hermes/pruefkreis/alltag-export-s1-ergebnis-894d256ea3.md` (Prüfbericht) und
`.hermes/plans/alltag-pdf-phone-s1.md` (S1-Vertrag). Reine Funktionen, kein Netz, kein Speicher.
"""
from __future__ import annotations

import copy

import pytest

from app.services import alltag_export as ex


def _stunde(von="2026-11-03T14:40:00+01:00", bis="2026-11-03T15:40:00+01:00", **felder):
    return {"art": "stunde", "von": von, "bis": bis, **felder}


def _nacht(**felder):
    basis = {"nacht_zum": "2026-11-03", "einschlafen": "23:10", "aufwachen": "06:40",
             "schlaf_min": 450, "nickerchen": False, "phasen_bekannt": False}
    basis.update(felder)
    return basis


def _tag(datum, eintraege=None, naechte=None, **rest):
    return {"ok": True, "datum": datum, "eintraege": eintraege or [], "naechte_uhr": naechte or [], **rest}


def _drei():
    return [_tag("2026-11-03"), _tag("2026-11-04"), _tag("2026-11-05")]


def test_drei_tage_ergeben_bericht():
    html_text = ex.bericht_html(_drei())
    assert html_text.startswith("<!DOCTYPE html>")
    for tag in ("03.11.2026", "04.11.2026", "05.11.2026"):
        assert tag in html_text
    assert "Alltagsprotokoll" in html_text
    assert "nicht erfasst" in html_text


def test_sieben_tage_mit_inhalten():
    tage = [_tag(f"2026-11-0{d}") for d in range(1, 8)]
    tage[0]["eintraege"] = [_stunde(von="2026-11-01T12:00:00+01:00", bis="2026-11-01T12:30:00+01:00",
                                    aktivitaet="Mittagspause", essen="Nudeln mit Tomatensoße",
                                    stimmung=4, anspannung=30, gefuehle=["Freude"])]
    tage[0]["naechte_uhr"] = [_nacht()]
    html_text = ex.bericht_html(tage)
    assert "🍽 Nudeln mit Tomatensoße" in html_text
    assert "23:10 (Quellzeit; Datum und Zeitzone nicht angegeben)" in html_text
    assert "7 Std. 30 Min." in html_text and "<th>Dauer</th>" in html_text
    assert "×" not in html_text.replace("1×", "")  # keine erfundene Multiplikation (Anhang entfiel 12.11.)


def test_luecken_doppel_und_vertragsbruch_werfen():
    with pytest.raises(ex.BerichtFehler):
        ex.bericht_html([_tag("2026-11-03"), _tag("2026-11-05"), _tag("2026-11-06")])  # Lücke
    with pytest.raises(ex.BerichtFehler):
        ex.bericht_html([_tag("2026-11-03"), _tag("2026-11-03"), _tag("2026-11-04")])  # Doppel
    with pytest.raises(ex.BerichtFehler):
        ex.bericht_html([_tag("2026-11-03"), {"ok": False, "datum": "2026-11-04"}, _tag("2026-11-05")])
    with pytest.raises(ex.BerichtFehler):
        ex.bericht_html([_tag("2026-11-03")])  # zu wenige
    with pytest.raises(ex.BerichtFehler):
        ex.bericht_html("kein list")
    with pytest.raises(ex.BerichtFehler):
        ex.bericht_html([_tag("2026-11-3"), _tag("2026-11-04"), _tag("2026-11-05")])  # nicht kanonisch
    with pytest.raises(ex.BerichtFehler):
        ex.bericht_html([_tag("2026-11-03", eintraege="kaputt"), _tag("2026-11-04"), _tag("2026-11-05")])


def test_eingabe_wird_nicht_veraendert():
    tage = _drei()
    tage[0]["eintraege"] = [_stunde(aktivitaet="A", gefuehle=["Freude"])]
    tage[0]["naechte_uhr"] = [_nacht()]
    vorher = copy.deepcopy(tage)
    ex.bericht_html(tage)
    assert tage == vorher


def test_alle_dynamischen_texte_sind_escaped():
    tage = _drei()
    tage[0]["eintraege"] = [_stunde(aktivitaet="<script>alert(1)</script>", essen="<b>Fisch</b>",
                                    originalworte='<img src=x onerror="a">',
                                    gefuehle=["<i>A</i>", "Freude"])]
    tage[1]["eintraege"] = [_stunde(von="kaputt&zeit", bis="2026-11-04T15:00:00+01:00")]
    html_text = ex.bericht_html(tage)
    assert "<script>" not in html_text and "<img" not in html_text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_text
    assert "&lt;b&gt;Fisch&lt;/b&gt;" in html_text
    assert "unbekannt; gespeicherter Rohwert:" in html_text and "kaputt&amp;zeit" in html_text
    assert "&lt;i&gt;A&lt;/i&gt;" in html_text


def test_keine_externen_assets_und_kein_script():
    html_text = ex.bericht_html(_drei())
    ohne_ns = html_text.replace("http://www.w3.org/2000/svg", "")
    assert "http://" not in ohne_ns and "https://" not in ohne_ns
    assert "src=" not in html_text
    assert "<script" not in html_text.lower()


def test_ueberlappende_uhrsitzungen_zaehlen_einmal():
    """Die Uhr liefert mehrere überlappende Sitzungen — die Auswertung verschmilzt sie."""
    tage = _drei()
    tage[0]["naechte_uhr"] = [
        _nacht(einschlafen="23:13", aufwachen="06:09", schlaf_min=416),   # 6:56
        _nacht(einschlafen="00:00", aufwachen="06:09", schlaf_min=369),   # 6:09 (überlappt)
        _nacht(einschlafen="02:02", aufwachen="06:09", schlaf_min=247),   # 4:07 (überlappt)
    ]
    html_text = ex.bericht_html(tage)
    assert "6:56" in html_text
    assert "17:12" not in html_text       # stumpfes Addieren ist verboten
    assert "16:36" not in html_text


def test_aufwachzeit_kurz_ohne_hinweistext():
    tage = _drei()
    tage[0]["naechte_uhr"] = [_nacht(einschlafen="23:10", aufwachen="06:40 (Quellzeit; Datum und Zeitzone nicht angegeben)")]
    html_text = ex.bericht_html(tage)
    assert "<td>06:40</td>" in html_text


def test_messzahl_regeln():
    assert ex._zahl(True, 0, 100) is None  # bool ist keine Messzahl
    assert ex._zahl(0, 0, 100) == 0        # Anspannung 0 bleibt gültig
    assert ex._zahl(300, 0, 100) is None
    assert ex._zahl(float("nan"), 0, 100) is None
    assert ex._zahl(float("inf"), 0, 100) is None
    assert ex._zahl("4", 1, 5) is None
    assert ex._zahl(4, 1, 5) == 4

    tage = _drei()
    tage[0]["eintraege"] = [_stunde(aktivitaet="Pause", anspannung=0)]
    html_text = ex.bericht_html(tage)
    assert "<td>0</td>" in html_text  # Anspannung 0 steht als Zelle, nicht als Lücke


def test_zeitstempel_mit_und_ohne_offset():
    assert ex._zeit_text("2026-11-03T14:40:00+01:00") == "03.11.2026 14:40 (UTC+01:00)"
    assert ex._zeit_text("2026-11-03T14:40:00") == "03.11.2026 14:40 (Quellzeit, Zeitzone nicht angegeben)"
    assert ex._zeit_text("14:40") is None
    assert ex._zeit_text(None) is None
    assert ex._zeit_text("2026-11-03") is None  # reines Datum → Rohwert-Fallback beim Aufrufer


def test_uhrnacht_nur_hh_mm_mit_hinweis():
    assert ex._uhr_text("23:10") == "23:10 (Quellzeit; Datum und Zeitzone nicht angegeben)"
    assert ex._uhr_text("25:00") is None
    assert ex._uhr_text("23:10:00") is None  # streng HH:MM


def test_nickerchen_und_phasen_getrennt():
    tage = _drei()
    tage[0]["naechte_uhr"] = [_nacht(nickerchen=True, schlaf_min=60),
                              _nacht(phasen_bekannt=True, tief_min=90, rem_min=60, leicht_min=300)]
    html_text = ex.bericht_html(tage)
    assert "Nickerchen" in html_text and "Schlafereignis" in html_text
    assert "Tiefschlaf 1 Std. 30 Min." in html_text


# ── Sprung-Marker (15.11.2026): aus dem Bericht zum Datensatz ──────────────

def _bericht_3tage():
    tage = [_tag("2026-11-13"), _tag("2026-11-14"), _tag("2026-11-15")]
    tage[0]["eintraege"] = [_stunde(von="2026-11-13T12:00:00+01:00", bis="2026-11-13T12:30:00+01:00",
                                    aktivitaet="Mittagspause", essen="Brot", stimmung=4)]
    tage[1]["eintraege"] = [_stunde(von="2026-11-14T09:00:00+01:00", bis="2026-11-14T10:00:00+01:00",
                                    aktivitaet="Spaziergang")]
    return tage


def test_bericht_hat_sprung_marker():
    """Der Bericht traegt Klick-Ziele: Tag-, Essen- und Schlaf-Spruenge."""
    from app.services import alltag_export as ex
    h = ex.bericht_html(_bericht_3tage())
    assert 'data-sprung="tag:2026-11-14"' in h
    assert 'data-sprung="essen:2026-11-13"' in h
    assert "<script" not in h.lower()  # Projektregel: der Bericht bleibt ohne Skript
    assert ".sprung" in h


def test_bericht_sprung_nur_whitelist_formate():
    import re
    from app.services import alltag_export as ex
    h = ex.bericht_html(_bericht_3tage())
    werte = set(re.findall(r'data-sprung="([^"]+)"', h))
    assert werte
    assert all(re.match(r"^(tag|essen|schlaf):\d{4}-\d{2}-\d{2}$", w) for w in werte), werte
