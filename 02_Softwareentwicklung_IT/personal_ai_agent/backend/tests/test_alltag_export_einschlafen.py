"""Bericht (16.11.2026): Spalte „Eingeschlafen“ in „Tage im Überblick“. Nur erfundene Daten.

Gezeigt wird der früheste Beginn der Nacht-Sitzungen eines Tages. Eine Sitzung, die vor
Mitternacht beginnt, liegt vor einer, die danach beginnt. Nickerchen zählen nicht.
"""
from __future__ import annotations

import re

from app.services import alltag_export as ex


def _nacht(**felder):
    basis = {"nacht_zum": "2026-11-03", "einschlafen": "23:10", "aufwachen": "06:40",
             "schlaf_min": 450, "nickerchen": False, "phasen_bekannt": False}
    basis.update(felder)
    return basis


def _tage(naechte):
    tage = [{"ok": True, "datum": d, "eintraege": [], "naechte_uhr": []}
            for d in ("2026-11-03", "2026-11-04", "2026-11-05")]
    tage[0]["naechte_uhr"] = naechte
    return tage


def _ueberblick(html_text: str) -> str:
    anfang = html_text.index("<h2>Auswertung: Tage im Überblick</h2>")
    return html_text[anfang:html_text.index("</table>", anfang)]


def _erste_zeile(html_text: str) -> list:
    zeile = _ueberblick(html_text).split("<tbody>")[1].split("</tr>")[0]
    return re.findall(r"<td[^>]*>(.*?)</td>", zeile)


def test_kopf_hat_eingeschlafen_vor_aufgewacht():
    kopf = _ueberblick(ex.bericht_html(_tage([_nacht()]))).split("</thead>")[0]
    assert "<th>Schlaf (Uhr)</th><th>Eingeschlafen</th><th>Aufgewacht</th>" in kopf


def test_einfache_nacht():
    assert _erste_zeile(ex.bericht_html(_tage([_nacht()])))[1:4] == ["7:30", "23:10", "06:40"]


def test_ueberlappende_sitzungen_nennen_den_fruehesten_beginn():
    naechte = [_nacht(einschlafen="00:00", aufwachen="06:09", schlaf_min=369),
               _nacht(einschlafen="23:13", aufwachen="06:09", schlaf_min=416),
               _nacht(einschlafen="02:02", aufwachen="06:09", schlaf_min=247)]
    assert _erste_zeile(ex.bericht_html(_tage(naechte)))[2] == "23:13"


def test_vor_mitternacht_kommt_vor_nach_mitternacht():
    # Geteilte Nacht: 23:50–00:40 und 01:30–06:00. 23:50 ist früher als 01:30, obwohl die Zahl größer ist.
    naechte = [_nacht(einschlafen="01:30", aufwachen="06:00", schlaf_min=270),
               _nacht(einschlafen="23:50", aufwachen="00:40", schlaf_min=50)]
    assert _erste_zeile(ex.bericht_html(_tage(naechte)))[2] == "23:50"


def test_aufgewacht_ist_das_spaeteste_ende_nicht_die_letzte_sitzung():
    # Fehler bis 16.11.: „Aufgewacht“ nahm die letzte Sitzung der Liste (hier 00:40) statt 06:00.
    naechte = [_nacht(einschlafen="01:30", aufwachen="06:00", schlaf_min=270),
               _nacht(einschlafen="23:50", aufwachen="00:40", schlaf_min=50)]
    assert _erste_zeile(ex.bericht_html(_tage(naechte)))[3] == "06:00"


def test_aufwachen_nach_mittag_liegt_nach_dem_morgen():
    # Lang geschlafen: zweiter Teil 06:00–12:30. 12:30 ist später als 05:00.
    naechte = [_nacht(einschlafen="23:00", aufwachen="05:00", schlaf_min=360),
               _nacht(einschlafen="06:00", aufwachen="12:30", schlaf_min=390)]
    assert _erste_zeile(ex.bericht_html(_tage(naechte)))[2:4] == ["23:00", "12:30"]


def test_abendteil_vor_mitternacht_ist_nicht_das_aufwachen():
    naechte = [_nacht(einschlafen="22:00", aufwachen="23:30", schlaf_min=90),
               _nacht(einschlafen="00:30", aufwachen="06:30", schlaf_min=360)]
    assert _erste_zeile(ex.bericht_html(_tage(naechte)))[2:4] == ["22:00", "06:30"]


def test_nickerchen_zaehlt_nicht():
    naechte = [_nacht(einschlafen="13:00", aufwachen="14:00", schlaf_min=60, nickerchen=True), _nacht()]
    assert _erste_zeile(ex.bericht_html(_tage(naechte)))[2] == "23:10"


def test_hinweistext_wird_abgeschnitten():
    naechte = [_nacht(einschlafen="23:10 (Quellzeit; Datum und Zeitzone nicht angegeben)")]
    assert _erste_zeile(ex.bericht_html(_tage(naechte)))[2] == "23:10"


def test_ohne_nacht_ein_strich_und_gleich_viele_spalten():
    ueberblick = _ueberblick(ex.bericht_html(_tage([])))
    kopf = ueberblick.count("<th>")
    for zeile in ueberblick.split("<tbody>")[1].split("</tr>")[:-1]:
        assert len(re.findall(r"<td[^>]*>", zeile)) == kopf
    assert _erste_zeile(ex.bericht_html(_tage([])))[2] == "–"
