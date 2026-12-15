"""Alltagsprotokoll-Export (11.11.2026): druckbarer Bericht aus Tagesantworten.

Neu gebaut nach dem geprüften S1-Vertrag (Prüfbericht ``alltag-export-s1-ergebnis`` im
Prüfkreis; der isolierte Originalstand vom 06.11.2026 wurde beim Scratch-Aufräumen
entfernt). Reine Funktion: nur Standardbibliothek, keine Datei-, Netzwerk- oder
Modellzugriffe, keine Mutation der Eingabe.

* Eingabe: genau drei oder sieben vollständige Tagantworten (``ok is True``) mit
  ``eintraege`` (art ``stunde``/``schlaf``) und ``naechte_uhr``; kanonische ISO-Daten,
  eindeutig, lückenlos aufeinanderfolgend.
* Ausgabe: eigenständiges, druckbares HTML (Tabellen + zwei Verlaufsgrafiken als
  Inline-SVG); alle dynamischen Texte mit ``html.escape(..., quote=True)``; keine
  externen Assets.
* Fehlende Werte werden „nicht erfasst"; reine ``HH:MM``-Uhrzeiten tragen den Hinweis
  (Quellzeit; Datum und Zeitzone nicht angegeben) — es wird kein Datum erfunden.
"""
from __future__ import annotations

import html
import math
import re
from datetime import date, datetime
from typing import Callable

MAX_TAGE = 7
_UHR_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_WOCHENTAGE_KURZ = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
_EREIGNIS_TEXT = {"schlafen": "Schlafen gegangen", "aufwachen": "Aufgewacht",
                  "wach_liegen": "Wach gelegen", "wieder_schlafen": "Wieder eingeschlafen"}
_STIMMUNG_WORT = {1: "sehr schlecht", 2: "schlecht", 3: "mittel", 4: "gut", 5: "sehr gut"}


class BerichtFehler(ValueError):
    """Die Tagesliste passt nicht zum Vertrag (deutsche Meldung für den Route-Fehlerweg)."""


# ── Werte ────────────────────────────────────────────────────────────────────

def _text(wert: object) -> str:
    """Jeder Wert als escapter Text; ``None``/Leeres wird leer."""
    if wert is None:
        return ""
    return html.escape(str(wert), quote=True)


def _zahl(wert: object, unten: float, oben: float | None = None) -> float | None:
    """Gültige Messzahl oder ``None``: kein bool, endlich, im Bereich (``unten``-Grenze inkl.)."""
    if isinstance(wert, bool) or not isinstance(wert, (int, float)):
        return None
    if not math.isfinite(wert):
        return None
    if wert < unten:
        return None
    if oben is not None and wert > oben:
        return None
    return float(wert)


def _datum_de(iso: str) -> str:
    jahr, monat, tag = iso.split("-")
    return f"{tag}.{monat}.{jahr}"


def _wochentag(iso: str) -> str:
    return _WOCHENTAGE_KURZ[date.fromisoformat(iso).weekday()]


def _dauer_text(minuten: float) -> str:
    std, rest = divmod(int(round(minuten)), 60)
    if std and rest:
        return f"{std} Std. {rest} Min."
    return f"{std} Std." if std else f"{rest} Min."


def _zeit_text(wert: object) -> str | None:
    """Vollständiger ISO-Zeitstempel → ``TT.MM.JJJJ HH:MM (UTC±HH:MM)``.

    Ohne Zeitzone: ``(Quellzeit, Zeitzone nicht angegeben)``. Reine Uhrzeiten/Unlesbares: ``None``.
    """
    if not isinstance(wert, str) or not wert.strip():
        return None
    roh = wert.strip()
    if "T" not in roh and " " not in roh:
        return None
    try:
        zeitpunkt = datetime.fromisoformat(roh)
    except ValueError:
        return None
    grund = f"{zeitpunkt:%d.%m.%Y %H:%M}"
    if zeitpunkt.tzinfo is None:
        return f"{grund} (Quellzeit, Zeitzone nicht angegeben)"
    offset = zeitpunkt.utcoffset()
    if offset is None:
        return f"{grund} (Quellzeit, Zeitzone nicht angegeben)"
    gesamt = int(offset.total_seconds())
    vorzeichen = "+" if gesamt >= 0 else "-"
    gesamt = abs(gesamt)
    return f"{grund} (UTC{vorzeichen}{gesamt // 3600:02d}:{gesamt % 3600 // 60:02d})"


def _zeit_oder_roh(wert: object) -> str:
    """Zeitstempel hübsch; sonst ehrlicher Rohwert-Hinweis (escaped); sonst ``nicht erfasst``."""
    schoen = _zeit_text(wert)
    if schoen:
        return _text(schoen)
    if wert is None or (isinstance(wert, str) and not wert.strip()):
        return "nicht erfasst"
    return "unbekannt; gespeicherter Rohwert: " + _text(wert)


def _nur_uhr(wert: object) -> str:
    """Nur ``HH:MM`` — für kompakte Tabellen, deren Spalten den Tag schon nennen."""
    if isinstance(wert, str) and len(wert) >= 16 and wert[10] == "T":
        return wert[11:16]
    schoen = _zeit_text(wert)
    if schoen:
        treffer = re.search(r"(\d{1,2}:\d{2})", schoen)
        if treffer:
            return treffer.group(1)
    return "—"


def _uhr_text(wert: object) -> str | None:
    """Reine ``HH:MM``-Uhrzeit (ausgewertete Uhrnacht) mit Hinweis; sonst ``None``."""
    if isinstance(wert, str) and _UHR_RE.match(wert.strip()):
        return f"{wert.strip()} (Quellzeit; Datum und Zeitzone nicht angegeben)"
    return None


def _uhr_oder_roh(wert: object) -> str:
    schoen = _uhr_text(wert)
    if schoen:
        return _text(schoen)
    if wert is None or (isinstance(wert, str) and not wert.strip()):
        return "nicht erfasst"
    return "unbekannt; gespeicherter Rohwert: " + _text(wert)


def _gefuehle_text(eintrag: dict) -> str:
    roh = eintrag.get("gefuehle")
    if isinstance(roh, list):
        worte = [_text(g) for g in roh if isinstance(g, str) and g.strip()]
        return ", ".join(worte) if worte else "nicht erfasst"
    return "nicht erfasst"


# ── Eingabe prüfen ───────────────────────────────────────────────────────────

def tage_pruefen(tage: object) -> list[tuple[date, str, list, list]]:
    """Validiert die Tagesliste streng (S1-Vertrag) und gibt eine neue, sortierte Liste zurück."""
    if not isinstance(tage, list) or len(tage) not in (3, MAX_TAGE):
        raise BerichtFehler(f"Der Bericht braucht genau drei oder {MAX_TAGE} Tage.")
    sauber: list[tuple[date, str, list, list]] = []
    for eintrag in tage:
        if not isinstance(eintrag, dict) or eintrag.get("ok") is not True:
            raise BerichtFehler("Eine Tagesantwort ist unvollständig (ok fehlt).")
        roh_datum = eintrag.get("datum")
        if not isinstance(roh_datum, str):
            raise BerichtFehler("Eine Tagesantwort hat kein Datum.")
        try:
            tag = date.fromisoformat(roh_datum)
        except ValueError as fehler:
            raise BerichtFehler("Ein Tagesdatum ist kein gültiges ISO-Datum.") from fehler
        if tag.isoformat() != roh_datum:
            raise BerichtFehler("Ein Tagesdatum ist nicht kanonisch (JJJJ-MM-TT).")
        eintraege = eintrag.get("eintraege")
        naechte = eintrag.get("naechte_uhr")
        if not isinstance(eintraege, list) or not isinstance(naechte, list):
            raise BerichtFehler("Einträge und Uhrnächte müssen Listen sein.")
        sauber.append((tag, roh_datum, eintraege, naechte))
    sauber.sort(key=lambda t: t[0])
    if len({t[1] for t in sauber}) != len(sauber):
        raise BerichtFehler("Die Tage dürfen sich nicht doppeln.")
    for vorher, naechster in zip(sauber, sauber[1:]):
        if (naechster[0] - vorher[0]).days != 1:
            raise BerichtFehler("Die Tage müssen lückenlos aufeinanderfolgen.")
    return sauber


# ── Grafiken (Inline-SVG, keine externen Assets) ────────────────────────────

def _schnitt_zahl(eintraege: list, feld: str, unten: float, oben: float) -> float | None:
    werte = []
    for eintrag in eintraege:
        if not isinstance(eintrag, dict):
            continue
        wert = _zahl(eintrag.get(feld), unten, oben)
        if wert is not None:
            werte.append(wert)
    return sum(werte) / len(werte) if werte else None


def _verlauf_svg(werte_stimmung: list, werte_anspannung: list, labels: list) -> str:
    """Zwei Linien über die Tage: Stimmung (1–5) und Anspannung (0–100)."""
    links, rechts, oben, unten = 34, 640 - 36, 12, 158 - 22
    breite = rechts - links
    hoehe = unten - oben
    anzahl = len(labels)
    xs = [links + (breite * i / (anzahl - 1) if anzahl > 1 else breite / 2) for i in range(anzahl)]

    def y_stimmung(wert: float) -> float:
        return unten - (wert - 1) / 4 * hoehe

    def y_anspannung(wert: float) -> float:
        return unten - wert / 100 * hoehe

    teile = [f'<svg viewBox="0 0 640 158" role="img" aria-label="Verlauf von Stimmung und Anspannung" '
             f'xmlns="http://www.w3.org/2000/svg">']
    teile.append(f'<rect x="{links}" y="{oben}" width="{breite}" height="{hoehe}" fill="none" stroke="#bbb"/>')
    for stufe in (1, 3, 5):
        y = y_stimmung(stufe)
        teile.append(f'<line x1="{links}" y1="{y:.1f}" x2="{rechts}" y2="{y:.1f}" stroke="#eee"/>')
        teile.append(f'<text x="{links - 6}" y="{y + 3:.1f}" text-anchor="end" font-size="10" fill="#666">{stufe}</text>')
    for grenze in (0, 50, 100):
        y = y_anspannung(grenze)
        teile.append(f'<text x="{rechts + 6}" y="{y + 3:.1f}" text-anchor="start" font-size="10" fill="#8a7">{grenze}</text>')
    for i, label in enumerate(labels):
        teile.append(f'<text x="{xs[i]:.1f}" y="{unten + 14}" text-anchor="middle" font-size="10" fill="#666">{_text(label)}</text>')

    def punkte(werte: list, y_fun, farbe: str) -> None:
        da = [(xs[i], y_fun(wert)) for i, wert in enumerate(werte) if wert is not None]
        if len(da) >= 2:
            pfad = " ".join(f"{x:.1f},{y:.1f}" for x, y in da)
            teile.append(f'<polyline points="{pfad}" fill="none" stroke="{farbe}" stroke-width="2"/>')
        for x, y in da:
            teile.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{farbe}"/>')

    punkte(werte_stimmung, y_stimmung, "#2b6cb0")
    punkte(werte_anspannung, y_anspannung, "#b05f2b")
    teile.append('</svg>')
    return "".join(teile)


def _schlaf_svg(sitzungen: list, labels: list) -> str:
    """Balken je Uhr-Sitzung: Dauer in Minuten (Nickerchen schraffiert angedeutet über Farbe)."""
    links, rechts, oben, unten = 34, 640 - 36, 12, 158 - 22
    breite = rechts - links
    hoehe = unten - oben
    if not sitzungen:
        return ('<svg viewBox="0 0 640 158" role="img" aria-label="Schlaf je Uhr-Sitzung" '
                'xmlns="http://www.w3.org/2000/svg">'
                f'<text x="{(links + rechts) / 2}" y="{(oben + unten) / 2}" text-anchor="middle" '
                'font-size="13" fill="#666">Keine Uhr-Sitzungen im Zeitraum</text></svg>')
    maximum = max(int(sitzung["minuten"]) for sitzung in sitzungen) or 1
    breite_balken = breite / max(len(sitzungen), 1)
    teile = [f'<svg viewBox="0 0 640 158" role="img" aria-label="Schlaf je Uhr-Sitzung" '
             f'xmlns="http://www.w3.org/2000/svg">']
    teile.append(f'<rect x="{links}" y="{oben}" width="{breite}" height="{hoehe}" fill="none" stroke="#bbb"/>')
    schritt = max(60, int(maximum / 3))
    for grenze in range(0, maximum + 1, schritt):
        y = unten - grenze / maximum * hoehe
        teile.append(f'<line x1="{links}" y1="{y:.1f}" x2="{rechts}" y2="{y:.1f}" stroke="#eee"/>')
        teile.append(f'<text x="{links - 6}" y="{y + 3:.1f}" text-anchor="end" font-size="10" fill="#666">{grenze}</text>')
    for i, sitzung in enumerate(sitzungen):
        x = links + i * breite_balken + breite_balken * 0.15
        balken_breite = breite_balken * 0.7
        h = int(sitzung["minuten"]) / maximum * hoehe
        farbe = "#8a9a5b" if sitzung["nickerchen"] else "#4a6fa5"
        teile.append(f'<rect x="{x:.1f}" y="{unten - h:.1f}" width="{balken_breite:.1f}" height="{h:.1f}" fill="{farbe}">'
                     f'<title>{_text(sitzung["titel"])}: {_dauer_text(sitzung["minuten"])}</title></rect>')
        teile.append(f'<text x="{x + balken_breite / 2:.1f}" y="{unten + 14}" text-anchor="middle" '
                     f'font-size="10" fill="#666">{_text(sitzung["label"])}</text>')
    teile.append('</svg>')
    return "".join(teile)


# ── Seitenteile ──────────────────────────────────────────────────────────────

def _eintrag_zeile(eintrag: object) -> str:
    """Ein Eintrag als Tabellenzeile: Zeit | Tätigkeit | Stimmung | Anspannung | Gefühle | Mahlzeit."""
    if not isinstance(eintrag, dict):
        return '<tr><td colspan="6">Unlesbarer Eintrag (nicht erfasst).</td></tr>'
    art = eintrag.get("art")
    if art == "schlaf":
        ereignis = eintrag.get("ereignis")
        text = _EREIGNIS_TEXT.get(ereignis, _text(ereignis) or "unbekannt")
        return (f'<tr><td class="zeit">{_zeit_oder_roh(eintrag.get("zeit"))}</td>'
                f'<td colspan="5">{_text(text)}</td></tr>')
    von = _zeit_oder_roh(eintrag.get("von"))
    bis_roh = eintrag.get("bis")
    teile_zeit = [von]
    if bis_roh is not None and (not isinstance(bis_roh, str) or bis_roh.strip()):
        teile_zeit.append(_zeit_oder_roh(bis_roh))
    zeitraum = " – ".join(teile_zeit)
    zellen = [f'<td class="zeit">{zeitraum}</td>']
    aktivitaet = eintrag.get("aktivitaet")
    zellen.append("<td>" + (_text(aktivitaet) if isinstance(aktivitaet, str) and aktivitaet.strip()
                  else (_text(eintrag.get("originalworte")) if isinstance(eintrag.get("originalworte"), str)
                        and eintrag.get("originalworte", "").strip() else "nicht erfasst")) + "</td>")
    stimmung = _zahl(eintrag.get("stimmung"), 1, 5)
    if stimmung is not None:
        wort = _STIMMUNG_WORT.get(int(stimmung), "")
        zellen.append(f"<td>{int(stimmung)}/5 ({_text(wort)})</td>")
    else:
        zellen.append("<td>nicht erfasst</td>")
    anspannung = _zahl(eintrag.get("anspannung"), 0, 100)
    zellen.append("<td>" + (str(int(anspannung)) if anspannung is not None else "nicht erfasst") + "</td>")
    zellen.append("<td>" + _gefuehle_text(eintrag) + "</td>")
    essen = eintrag.get("essen")
    zellen.append("<td>" + ("🍽 " + _text(essen) if isinstance(essen, str) and essen.strip() else "–") + "</td>")
    return "<tr>" + "".join(zellen) + "</tr>"


def _nacht_zeile(nacht: object) -> str:
    """Eine Uhr-Sitzung als Tabellenzeile: Zeit | Art | Dauer | Phasen."""
    if not isinstance(nacht, dict):
        return '<tr><td colspan="4">Unlesbare Uhrnacht (nicht erfasst).</td></tr>'
    art = "Nickerchen" if nacht.get("nickerchen") is True else "Schlafereignis"
    zeit = (f'{_uhr_oder_roh(nacht.get("einschlafen"))} – {_uhr_oder_roh(nacht.get("aufwachen"))}')
    schlaf = _zahl(nacht.get("schlaf_min"), 0)
    dauer = _dauer_text(schlaf) if schlaf is not None else "nicht erfasst"
    phasen = []
    if nacht.get("phasen_bekannt") is True:
        tief, rem, leicht = (_zahl(nacht.get("tief_min"), 0), _zahl(nacht.get("rem_min"), 0),
                             _zahl(nacht.get("leicht_min"), 0))
        if tief is not None:
            phasen.append(f"Tiefschlaf {_dauer_text(tief)}")
        if rem is not None:
            phasen.append(f"REM {_dauer_text(rem)}")
        if leicht is not None:
            phasen.append(f"leicht {_dauer_text(leicht)}")
    return (f'<tr><td class="zeit">{zeit}</td><td>{_text(art)}</td><td>{dauer}</td>'
            f'<td>{", ".join(phasen) if phasen else "–"}</td></tr>')


def _tag_html(datum_iso: str, eintraege: list, naechte: list) -> str:
    kopf = f'{_wochentag(datum_iso)}, {_datum_de(datum_iso)}'
    zeilen = "".join(_eintrag_zeile(e) for e in eintraege) or '<tr><td colspan="6">Keine Einträge (nicht erfasst).</td></tr>'
    naechte_zeilen = "".join(_nacht_zeile(n) for n in naechte) or '<tr><td colspan="4">Keine Uhr-Sitzungen (nicht erfasst).</td></tr>'
    return (f'<section class="tag">\n<h2 class="sprung" data-sprung="tag:{_text(datum_iso)}" '
            f'title="Antippen: diesen Tag im Alltag öffnen und ändern">{_text(kopf)}</h2>\n'
            f'<h3>Einträge</h3>\n<table class="daten"><thead><tr><th>Zeit</th><th>Tätigkeit</th>'
            f'<th>Stimmung</th><th>Anspannung</th><th>Gefühle</th><th>Mahlzeit</th></tr></thead>'
            f'<tbody>{zeilen}</tbody></table>\n'
            f'<h3 class="sprung" data-sprung="schlaf:{_text(datum_iso)}" '
            f'title="Antippen: die Nacht im Schlaf-Reiter des Tages öffnen">Uhr-Sitzungen der Nacht</h3>\n'
            f'<table class="daten"><thead><tr><th>Zeit</th><th>Art</th>'
            f'<th>Dauer</th><th>Phasen</th></tr></thead><tbody>{naechte_zeilen}</tbody></table>\n</section>')


def _schlaf_kurz(minuten: float) -> str:
    """Schlafdauer kurz: 6:56 (Stunden:Minuten)."""
    gesamt = int(round(minuten))
    return f"{gesamt // 60}:{gesamt % 60:02d}"


def _zahl_de(wert: float | None, nachkomma: int = 1) -> str:
    """Zahl deutsch formatiert; fehlend als Gedankenstrich."""
    if wert is None:
        return "–"
    if nachkomma <= 0:
        return str(int(round(wert)))
    return f"{wert:.{nachkomma}f}".replace(".", ",")


def _hm_minuten(wert: object) -> float | None:
    """„HH:MM" (auch mit Zusatz wie Quellzeit-Hinweis) als Minuten seit Mitternacht."""
    treffer = re.search(r"\b(\d{1,2}):(\d{2})\b", wert) if isinstance(wert, str) else None
    if not treffer:
        return None
    stunde, minute = int(treffer.group(1)), int(treffer.group(2))
    if stunde > 23 or minute > 59:
        return None
    return float(stunde * 60 + minute)


def _nacht_summe_minuten(naechte: list) -> float:
    """Schlafspanne der Nacht-Sitzungen — überlappende zählen EINMAL (12.11.2026).

    Die Uhr liefert oft mehrere sich überlappende Sitzungen (Handy- und
    Uhrquelle); stumpfes Addieren ergab „24 Std." für eine Nacht. Hier werden
    die Spannen verschmolzen und die Union summiert; Nickerchen zählen nicht.
    Läuft über Mitternacht (Einschlafen nach Aufwachen = Vortag).
    """
    intervalle = []
    for nacht in naechte:
        if not isinstance(nacht, dict) or nacht.get("nickerchen") is True:
            continue
        beginn = _hm_minuten(nacht.get("einschlafen"))
        ende = _hm_minuten(nacht.get("aufwachen"))
        if beginn is None or ende is None:
            continue
        if beginn > ende:      # über Mitternacht
            beginn -= 24 * 60
        intervalle.append((beginn, ende))
    if not intervalle:
        return 0.0
    intervalle.sort()
    summe = 0.0
    start, ende_aktuell = intervalle[0]
    for beginn, ende in intervalle[1:]:
        if beginn <= ende_aktuell:
            ende_aktuell = max(ende_aktuell, ende)
        else:
            summe += ende_aktuell - start
            start, ende_aktuell = beginn, ende
    summe += ende_aktuell - start
    return summe


def _nacht_grenzen(naechte: list) -> tuple[str | None, str | None]:
    """(eingeschlafen, aufgewacht) der Nacht-Sitzungen eines Tages, Nickerchen zählen nicht (16.11.2026).

    Eingeschlafen ist der früheste Beginn, aufgewacht das späteste Ende. Beginne werden in Minuten
    ab 12 Uhr mittags verglichen, damit 23:50 vor 01:30 liegt (wie ``alltag_auswertung._abend_minuten``).
    Enden ab 18 Uhr: Ein Abendteil endet vor Mitternacht, ein Morgenteil auch nach 12 Uhr (12:30 nach 05:00).
    """
    def ab(stunde: int) -> Callable[[str], int]:
        return lambda uhr: int((_hm_minuten(uhr) or 0.0) - stunde * 60) % (24 * 60)

    def uhr(wert: object) -> str | None:
        treffer = re.search(r"\b(\d{1,2}:\d{2})\b", wert) if isinstance(wert, str) else None
        return treffer.group(1) if treffer and _hm_minuten(treffer.group(1)) is not None else None

    sitzungen = [n for n in naechte if isinstance(n, dict) and n.get("nickerchen") is not True]
    beginne = [u for u in (uhr(n.get("einschlafen")) for n in sitzungen) if u]
    enden = [u for u in (uhr(n.get("aufwachen")) for n in sitzungen) if u]
    return (min(beginne, key=ab(12)) if beginne else None,
            max(enden, key=ab(18)) if enden else None)


def _auswertung_html(sauber: list) -> str:
    """Tage im Überblick — die Auswertung als Tabelle (12.11.2026, Wunsch Sebastian:
    „mehr Auswertung tabellarisch statt Auflistung von allem")."""
    zeilen = []
    summe_stimmung, summe_anspannung, summe_schlaf = [], [], []
    summe_eintraege = summe_mahlzeiten = 0
    for _tag, datum, eintraege, naechte in sauber:
        nacht_min = _nacht_summe_minuten(naechte)
        einschlafen, aufwachen = _nacht_grenzen(naechte)
        stimmung = _schnitt_zahl(eintraege, "stimmung", 1, 5)
        anspannung = _schnitt_zahl(eintraege, "anspannung", 0, 100)
        anzahl = sum(1 for e in eintraege if isinstance(e, dict) and e.get("art") == "stunde")
        mahlzeiten = sum(1 for e in eintraege if isinstance(e, dict)
                         and isinstance(e.get("essen"), str) and e.get("essen").strip())
        summe_eintraege += anzahl
        summe_mahlzeiten += mahlzeiten
        if stimmung is not None:
            summe_stimmung.append(stimmung)
        if anspannung is not None:
            summe_anspannung.append(anspannung)
        if nacht_min > 0:
            summe_schlaf.append(nacht_min)
        zeilen.append(
            f'<tr class="sprung" data-sprung="tag:{_text(datum)}" title="Antippen: diesen Tag im Alltag öffnen und ändern">'
            f'<td class="zeit">{_text(_wochentag(datum))}, {_text(_datum_de(datum)[:5])}</td>'
            f'<td>{_schlaf_kurz(nacht_min) if nacht_min > 0 else "–"}</td>'
            f'<td>{_text(einschlafen or "–")}</td><td>{_text(aufwachen or "–")}</td>'
            f'<td>{_zahl_de(stimmung)}</td><td>{_zahl_de(anspannung, 0)}</td>'
            f'<td>{anzahl}</td><td>{mahlzeiten if mahlzeiten else "–"}</td></tr>')
    schnitt_stimmung = sum(summe_stimmung) / len(summe_stimmung) if summe_stimmung else None
    schnitt_anspannung = sum(summe_anspannung) / len(summe_anspannung) if summe_anspannung else None
    schnitt_schlaf = sum(summe_schlaf) / len(summe_schlaf) if summe_schlaf else 0.0
    schnitt = (f'<tr class="schnitt"><td>Schnitt</td><td>{_schlaf_kurz(schnitt_schlaf)}</td><td>–</td><td>–</td>'
               f'<td>{_zahl_de(schnitt_stimmung)}</td><td>{_zahl_de(schnitt_anspannung, 0)}</td>'
               f'<td>{summe_eintraege}</td><td>{summe_mahlzeiten if summe_mahlzeiten else "–"}</td></tr>')
    return ('<h2>Auswertung: Tage im Überblick</h2>\n'
            '<table class="daten"><thead><tr><th>Tag</th><th>Schlaf (Uhr)</th><th>Eingeschlafen</th><th>Aufgewacht</th>'
            '<th>Stimmung Ø</th><th>Anspannung Ø</th><th>Einträge</th><th>Mahlzeiten</th></tr></thead>'
            '<tbody>' + "".join(zeilen) + schnitt + '</tbody></table>\n')


def _zusammenhaenge_html(sauber: list) -> str:
    """Die Zusammenhangstexte der Wochenauswertung (nie als Beweis). Fällt still aus."""
    try:
        from app.services import alltag_auswertung
        stunden = [e for _t, _d, es, _n in sauber for e in es if isinstance(e, dict)]
        naechte = [n for _t, _d, _es, ns in sauber for n in ns if isinstance(n, dict)]
        ergebnis = alltag_auswertung.woche(stunden, naechte, bis=sauber[-1][1])
        texte = [t for t in (ergebnis.get("erkenntnisse") or []) if isinstance(t, str) and t.strip()]
    except Exception:  # noqa: BLE001 – der Bericht darf daran nie scheitern
        return ""
    if not texte:
        return ""
    punkte = "".join(f"<li>{_text(t)}</li>" for t in texte)
    return ('<h2>Zusammenhänge</h2>\n'
            '<p class="hinweis">Aus den Einträgen gerechnet, ohne KI-Interpretation — '
            'Zusammenhänge, keine Beweise.</p>\n'
            f'<ul class="liste">{punkte}</ul>\n')


def _mahlzeiten_html(sauber: list) -> str:
    """Alle erfassten Mahlzeiten — Tage NEBENEINANDER (Sebastian, 12.11.2026)."""
    kopf = "".join(f'<th>{_text(_wochentag(datum))} {_text(_datum_de(datum)[:5])}</th>'
                   for _t, datum, _e, _n in sauber)
    zellen = []
    anzahl = 0
    for _tag, datum, eintraege, _naechte in sauber:
        teile = []
        for eintrag in eintraege:
            if not isinstance(eintrag, dict):
                continue
            essen = eintrag.get("essen")
            if isinstance(essen, str) and essen.strip():
                teile.append(f'<div class="mahlzeit">{_text(_nur_uhr(eintrag.get("von")))} · '
                             f'{_text(essen)}</div>')
                anzahl += 1
        zellen.append(f'<td class="sprung" data-sprung="essen:{_text(datum)}" '
                      f'title="Antippen: die Mahlzeiten dieses Tages öffnen">'
                      + ("".join(teile) if teile else "–") + '</td>')
    if not anzahl:
        return ('<h2>Mahlzeiten</h2>\n'
                '<p class="hinweis">Noch keine Mahlzeiten erfasst — in der App unter '
                '„Mahlzeiten nachtragen" ergänzbar.</p>\n')
    return ('<h2>Mahlzeiten</h2>\n<table class="daten tage"><thead><tr>' + kopf +
            '</tr></thead><tbody><tr>' + "".join(zellen) + '</tr></tbody></table>\n')


_STIL = """
:root { color-scheme: light; }
* { box-sizing: border-box; }
body { font-family: "Segoe UI", system-ui, sans-serif; margin: 24px auto; max-width: 720px;
       padding: 0 14px; color: #1a1a1a; background: #fff; line-height: 1.45; }
h1 { font-size: 22px; margin: 0 0 4px; }
h2 { font-size: 17px; margin: 26px 0 6px; border-bottom: 1px solid #ccc; padding-bottom: 3px; }
h3 { font-size: 14px; margin: 14px 0 4px; color: #444; }
p.zeitraum { margin: 0 0 14px; color: #444; }
ul.liste { margin: 4px 0 10px; padding: 0 0 0 18px; }
ul.liste li { margin: 3px 0; font-size: 13.5px; }
table.daten { width: 100%; border-collapse: collapse; margin: 4px 0 12px; font-size: 12.5px; }
table.daten th, table.daten td { border: 1px solid #ccc; padding: 3px 5px; text-align: left; vertical-align: top; }
table.daten th { background: #f0f0f0; }
table.daten tr:nth-child(even) td { background: #fafafa; }
table.daten td.zeit { white-space: nowrap; }
table.daten tr.schnitt td { font-weight: 600; background: #f0f0f0; }
.grafik { margin: 14px 0 6px; }
.grafik figcaption { font-size: 12px; color: #666; margin-top: 2px; }
.anhang { border-top: 2px solid #999; margin-top: 30px; }
.hinweis, .fuss { font-size: 12px; color: #666; }
section.tag { break-inside: avoid; }
.sprung { cursor: pointer; }
.sprung:hover { text-decoration: underline; }
.zeit { color: #333; }
@media print { body { margin: 8mm auto; max-width: none; } }
"""


def bericht_html(tage: object) -> str:
    """Tagesliste → vollständiges, druckbares HTML. Wirft ``BerichtFehler`` bei Vertragsbruch."""
    sauber = tage_pruefen(tage)

    labels = [f"{_wochentag(datum)} {_datum_de(datum)[:5]}" for _tag, datum, _e, _n in sauber]
    werte_stimmung = [_schnitt_zahl(eintraege, "stimmung", 1, 5) for _t, _d, eintraege, _n in sauber]
    werte_anspannung = [_schnitt_zahl(eintraege, "anspannung", 0, 100) for _t, _d, eintraege, _n in sauber]

    sitzungen = []
    for _tag, datum, _eintraege, naechte in sauber:
        for nacht in naechte:
            if not isinstance(nacht, dict):
                continue
            minuten = _zahl(nacht.get("schlaf_min"), 0)
            if minuten is None:
                continue
            art = "Nickerchen" if nacht.get("nickerchen") is True else "Nacht"
            sitzungen.append({"minuten": minuten, "nickerchen": nacht.get("nickerchen") is True,
                              "label": _datum_de(datum)[:5], "titel": f"{art} zum {_datum_de(datum)}"})

    von_iso, bis_iso = sauber[0][1], sauber[-1][1]
    titel = f"Alltagsprotokoll {_datum_de(von_iso)} – {_datum_de(bis_iso)}"
    tage_html = "\n".join(_tag_html(datum, eintraege, naechte) for _t, datum, eintraege, naechte in sauber)
    return (
        '<!DOCTYPE html>\n<html lang="de">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f'<title>{_text(titel)}</title>\n<style>{_STIL}</style>\n</head>\n<body>\n'
        f'<h1>Alltagsprotokoll</h1>\n<p class="zeitraum">Zeitraum: {_text(_datum_de(von_iso))} – '
        f'{_text(_datum_de(bis_iso))} ({len(sauber)} Tage)</p>\n'
        '<figure class="grafik">'
        + _verlauf_svg(werte_stimmung, werte_anspannung, labels)
        + '<figcaption>Stimmung (blau, 1–5) und Anspannung (orange, rechts 0–100), '
          'Tagesmittel der Einträge.</figcaption></figure>\n'
        '<figure class="grafik">'
        + _schlaf_svg(sitzungen, labels)
        + '<figcaption>Schlafdauer je Uhr-Sitzung (blau: Nacht, grün: Nickerchen).</figcaption></figure>\n'
        + _auswertung_html(sauber) + "\n" + _zusammenhaenge_html(sauber) + "\n"
        + _mahlzeiten_html(sauber) + "\n"
        + tage_html + "\n"
        '<p class="fuss">Aus dem Alltagsprotokoll der App erzeugt; keine KI-Interpretation. '
        'Fehlende Angaben sind als „nicht erfasst" gekennzeichnet, Lücken werden nicht ergänzt.</p>\n'
        '</body>\n</html>\n'
    )
