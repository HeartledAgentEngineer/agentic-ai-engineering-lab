"""Alltagsprotokoll S2: Rechenteil (rein, ohne Modell, 03.11.2026).

Eine Nacht zählt zu dem Tag, an dem man aufwacht („Nacht zum 03.11."). Uhrzeiten
bleiben in der Ortszeit, die die Uhr mitgeliefert hat. Eine Sitzung, die tagsüber
(9–19 Uhr) beginnt und kürzer als 3 Stunden ist, gilt als Nickerchen.

Dazu (S2-Rest): Stundenbereiche auf Stunden verteilen, Nächte aus den Schlaf-Knöpfen,
letzter Stand und offene Stunden fürs Pop-up, fehlende Felder je Stunden-Eintrag.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone, tzinfo
from typing import Any, Dict, List, Optional

from app.services.alltag_speicher import (
    MAX_NACHT,
    NICKERCHEN_MAX_MIN,
    NICKERCHEN_STUNDEN,
    ist_nickerchen,
    zeit_lesen,
)

WACH_STUFEN = ("wach", "aus_dem_bett")
BLOCK_LUECKE_MIN = 180
WACH_MIN_MIN = 5


def anschluss_vor(eintraege: List[Dict[str, Any]], zeitpunkt: Any,
                  ohne_id: Optional[str] = None) -> Optional[datetime]:
    """Spätester Zeitpunkt <= zeitpunkt und >= zeitpunkt - 24h für Startzeit-Anschluss.

    Berücksichtigt:
    - `bis` jedes `stunde`-Eintrags (außer `ohne_id`), oder `von`, falls `bis` fehlt
    - `ende` jeder **Nacht**-Uhr-Sitzung (`schlafnacht`, über Mitternacht) —
      **Nickerchen bewusst NICHT** (Sebastian, 12.11.2026: „der letzte Eintrag
      soll ab 11:01, nicht ab 15:36" — ein Nickerchen unterbricht den Tag,
      verschiebt aber nicht den Start des nächsten Eintrags)
    - `zeit` eines Schlaf-Ereignisses bei `aufwachen` oder `wach_liegen`
      (schlafen/wieder_schlafen bewusst ausgeschlossen).
    Kein Kalendertagsfilter. Rückgabe None, wenn nichts in den 24h liegt.
    """
    zp = zeit_lesen(zeitpunkt) if isinstance(zeitpunkt, str) else zeitpunkt
    if zp is None or not isinstance(zp, datetime):
        return None
    zp_lokal = zp.astimezone() if zp.tzinfo is not None else zp.astimezone()
    untere_grenze = zp_lokal - MAX_NACHT

    kandidaten: List[datetime] = []
    for e in eintraege or []:
        if not isinstance(e, dict):
            continue
        eid = e.get("id")
        if ohne_id is not None and eid is not None and str(eid) == str(ohne_id):
            continue
        art = e.get("art")
        if art == "stunde":
            roh = e.get("bis") or e.get("von")
        elif art == "schlafnacht":
            beginn_dt = zeit_lesen(e.get("beginn"))
            ende_dt = zeit_lesen(e.get("ende"))
            if beginn_dt and ende_dt and ist_nickerchen(beginn_dt, ende_dt):
                continue          # Nickerchen verschiebt die Startzeit nicht
            roh = e.get("ende")
        elif art == "schlaf":
            if e.get("ereignis") in ("aufwachen", "wach_liegen"):
                roh = e.get("zeit")
            else:
                continue
        else:
            continue
        z = zeit_lesen(roh)
        if not z:
            continue
        z_lokal = z.astimezone() if z.tzinfo is not None else z.astimezone()
        if ohne_id is not None and art == "stunde" and z_lokal >= zp_lokal:
            continue
        if untere_grenze <= z_lokal <= zp_lokal:
            kandidaten.append(z_lokal)

    if not kandidaten:
        return None
    return max(kandidaten)




def _minuten(beginn: Any, ende: Any) -> int:
    a, b = zeit_lesen(beginn), zeit_lesen(ende)
    if not a or not b or b <= a:
        return 0
    return int(round((b - a).total_seconds() / 60))


def nacht_auswerten(nacht: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Kennzahlen einer Schlafsitzung — ``None`` bei unlesbaren Zeiten."""
    beginn, ende = zeit_lesen(nacht.get("beginn")), zeit_lesen(nacht.get("ende"))
    if not beginn or not ende or ende <= beginn:
        return None
    dauer = _minuten(nacht["beginn"], nacht["ende"])
    phasen = [p for p in nacht.get("phasen") or [] if isinstance(p, dict)]
    summe = {"wach": 0, "leicht": 0, "tief": 0, "rem": 0}
    wach_phasen = 0
    for i, p in enumerate(phasen):
        minuten = _minuten(p.get("beginn"), p.get("ende"))
        stufe = p.get("stufe")
        if stufe in WACH_STUFEN:
            summe["wach"] += minuten
            # Wach am Anfang (Einschlafen) oder am Ende (Aufstehen) ist keine Wachphase.
            if 0 < i < len(phasen) - 1:
                wach_phasen += 1
        elif stufe in summe:
            summe[stufe] += minuten
    return {
        "id": nacht.get("id"),
        "quelle_kennung": nacht.get("quelle_kennung"),
        "quelle": nacht.get("quelle") or "uhr",
        "beginn_iso": beginn.isoformat(timespec="seconds"),
        "ende_iso": ende.isoformat(timespec="seconds"),
        "nacht_zum": ende.date().isoformat(),
        "einschlafen": beginn.strftime("%H:%M"),
        "aufwachen": ende.strftime("%H:%M"),
        "dauer_min": dauer,
        "schlaf_min": dauer - summe["wach"],
        "wach_min": summe["wach"],
        "leicht_min": summe["leicht"],
        "tief_min": summe["tief"],
        "rem_min": summe["rem"],
        "wach_phasen": wach_phasen,
        "phasen_bekannt": bool(phasen),
        "nickerchen": ist_nickerchen(beginn, ende),
    }


def auswerten(naechte: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Alle lesbaren Sitzungen ausgewertet, nach Aufwachzeit sortiert."""
    erg = [a for a in (nacht_auswerten(n) for n in naechte or []) if a]
    return sorted(erg, key=lambda a: (a["nacht_zum"], a["aufwachen"]))


def zusammenfassung(naechte: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Durchschnitt und Extreme über die Nächte (Nickerchen getrennt gezählt)."""
    alle = schlafbloecke(naechte)
    nur_naechte = [a for a in alle if not a["nickerchen"]]
    if not nur_naechte:
        return {"naechte": 0, "nickerchen": len(alle)}
    schlaf = [a["schlaf_min"] for a in nur_naechte]
    return {
        "naechte": len(nur_naechte),
        "nickerchen": len(alle) - len(nur_naechte),
        "schnitt_schlaf_min": round(sum(schlaf) / len(schlaf)),
        "schnitt_tief_min": round(sum(a["tief_min"] for a in nur_naechte) / len(nur_naechte)),
        "kuerzeste": min(nur_naechte, key=lambda a: a["schlaf_min"]),
        "laengste": max(nur_naechte, key=lambda a: a["schlaf_min"]),
    }


def dauer_text(minuten: int) -> str:
    std, rest = divmod(max(0, int(minuten)), 60)
    if std and rest:
        return f"{std} Std. {rest} Min."
    return f"{std} Std." if std else f"{rest} Min."


def _datum_de(iso: str) -> str:
    j, m, t = iso.split("-")
    return f"{t}.{m}.{j}"


def nacht_zeile(a: Dict[str, Any]) -> str:
    art = "Nickerchen am" if a["nickerchen"] else "Nacht zum"
    teile = [f"{art} {_datum_de(a['nacht_zum'])}: {a['einschlafen']}–{a['aufwachen']}, "
             f"Schlaf {dauer_text(a['schlaf_min'])}"]
    if a["phasen_bekannt"]:
        teile.append(f" (Tiefschlaf {dauer_text(a['tief_min'])}, REM {dauer_text(a['rem_min'])}, "
                     f"leicht {dauer_text(a['leicht_min'])})")
        teile.append(f", {a['wach_phasen']}× wach, {dauer_text(a['wach_min'])} wach gesamt")
    return "".join(teile)


def _abschnitt_zeile(abschnitte: List[Dict[str, Any]], b: Dict[str, Any]) -> str:
    if abschnitte:
        intervalle = ", ".join(f"{a['von_uhr']}–{a['bis_uhr']}" for a in abschnitte)
        return f"geschlafen {intervalle}"
    return f"geschlafen {b['einschlafen']}–{b['aufwachen']}"


def schlafeffizienz(b: Dict[str, Any]) -> Optional[int]:
    """Schlaf in Prozent der Zeit vom Einschlafen bis zum Aufwachen (16.11.2026).

    ``None`` bei Nickerchen und ohne Wachdaten der Uhr (keine Phasen, keine Wachzeit): Dann
    zählt die ganze Zeit als Schlaf, und 100 % wären eine Scheingenauigkeit.
    """
    dauer = b.get("dauer_min") or 0
    if b.get("nickerchen") or dauer <= 0 or not (b.get("phasen_bekannt") or (b.get("wach_min") or 0) > 0):
        return None
    return max(0, min(100, round(100 * (b.get("schlaf_min") or 0) / dauer)))


def block_zeile(b: Dict[str, Any]) -> str:
    """Klartextzeile für einen Schlafblock im Stil von B2."""
    art = "Nickerchen am" if b.get("nickerchen") else "Nacht zum"
    datum_str = _datum_de(b["nacht_zum"])
    geschlafen = _abschnitt_zeile(b.get("abschnitte") or [], b)
    dauer_str = dauer_text(b.get("schlaf_min", 0))
    teile = [f"{art} {datum_str}: {geschlafen} · insgesamt {dauer_str} Schlaf"]

    if b.get("phasen_bekannt"):
        rem_str = dauer_text(b.get("rem_min", 0))
        tief_str = dauer_text(b.get("tief_min", 0))
        leicht_str = dauer_text(b.get("leicht_min", 0))
        teile.append(f" (REM {rem_str}, Tief {tief_str}, Leicht {leicht_str})")

    wach_min = b.get("wach_min", 0)
    wach_anzahl = b.get("wach_phasen", 0)
    if wach_anzahl > 0 or wach_min > 0:
        wp_wort = "1 Wachphase" if wach_anzahl == 1 else f"{wach_anzahl} Wachphasen"
        teile.append(f" · {wp_wort}, {dauer_text(wach_min)} wach")

    effizienz = schlafeffizienz(b)
    if effizienz is not None:
        teile.append(f" · Schlafeffizienz {effizienz} %")

    return "".join(teile)


def schlafbloecke(naechte: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Schlafsitzungen zu zusammenhängenden Blöcken zusammenfassen.

    1. Doppelte entfernen: Überlappende Sitzungen -> die mit mehr Phasen-Minuten, bei Gleichstand die längere.
    2. Zu Blöcken gruppieren: nach Beginn sortiert; Lücke <= 180 Min. gehört zum selben Block.
    3. Je Block:
       - abschnitte: [{von, bis, schlaf_min, von_uhr, bis_uhr, von_iso, bis_iso}]
       - wachphasen: [{von, bis, minuten, art, quelle_wechselt, von_uhr, bis_uhr}]
       - Summen: schlaf_min, rem_min, tief_min, leicht_min, wach_min, wach_min_lueckenhaft,
                 ohne_phase_min, einschlafen, aufwachen, phasen_bekannt
       - nickerchen: Ganzer Block < 180 Min. und Beginn 9-19 Uhr.
    """
    gelesene: List[Tuple[datetime, datetime, Dict[str, Any]]] = []
    for n in naechte or []:
        if not isinstance(n, dict):
            continue
        b = zeit_lesen(n.get("beginn"))
        e = zeit_lesen(n.get("ende"))
        if b and e and e > b:
            b_lok = b.astimezone() if b.tzinfo is not None else b.astimezone()
            e_lok = e.astimezone() if e.tzinfo is not None else e.astimezone()
            gelesene.append((b_lok, e_lok, n))

    gelesene.sort(key=lambda item: (item[0], item[1]))

    def _score(item: Tuple[datetime, datetime, Dict[str, Any]]) -> Tuple[int, int]:
        b, e, n = item
        phasen = [p for p in n.get("phasen") or [] if isinstance(p, dict)]
        ph_min = sum(_minuten(p.get("beginn"), p.get("ende")) for p in phasen)
        dauer = int(round((e - b).total_seconds() / 60))
        return (ph_min, dauer)

    bereinigt: List[Tuple[datetime, datetime, Dict[str, Any]]] = []
    for item in gelesene:
        if not bereinigt:
            bereinigt.append(item)
            continue
        prev = bereinigt[-1]
        if item[0] < prev[1]:
            # Überlappung
            if _score(item) > _score(prev):
                bereinigt.pop()
                while bereinigt and item[0] < bereinigt[-1][1]:
                    if _score(item) > _score(bereinigt[-1]):
                        bereinigt.pop()
                    else:
                        break
                if not bereinigt or item[0] >= bereinigt[-1][1]:
                    bereinigt.append(item)
            else:
                # prev ist besser
                pass
        else:
            bereinigt.append(item)

    bloecke_sitzungen: List[List[Tuple[datetime, datetime, Dict[str, Any]]]] = []
    for item in bereinigt:
        b, e, n = item
        if not bloecke_sitzungen:
            bloecke_sitzungen.append([item])
            continue
        letztes_ende = bloecke_sitzungen[-1][-1][1]
        luecke_min = int(round((b - letztes_ende).total_seconds() / 60))
        if luecke_min <= BLOCK_LUECKE_MIN:
            bloecke_sitzungen[-1].append(item)
        else:
            bloecke_sitzungen.append([item])

    erg_bloecke: List[Dict[str, Any]] = []
    for sitzung_liste in bloecke_sitzungen:
        block_beginn = sitzung_liste[0][0]
        block_ende = sitzung_liste[-1][1]
        nacht_zum = block_ende.date().isoformat()

        schlaf_min = 0
        rem_min = 0
        tief_min = 0
        leicht_min = 0
        wach_min = 0
        wach_min_lueckenhaft = 0
        ohne_phase_min = 0
        phasen_bekannt = False
        abschnitte: List[Dict[str, Any]] = []
        wachphasen: List[Dict[str, Any]] = []
        phasen_liste: List[Dict[str, Any]] = []

        for idx, (b, e, n) in enumerate(sitzung_liste):
            # Lücke zur vorigen Sitzung
            if idx > 0:
                prev_e = sitzung_liste[idx - 1][1]
                prev_n = sitzung_liste[idx - 1][2]
                luecke_min = int(round((b - prev_e).total_seconds() / 60))
                if luecke_min > 0:
                    app1 = (prev_n.get("app") or "").strip()
                    app2 = (n.get("app") or "").strip()
                    quelle_wechselt = bool(app1 != app2)
                    if luecke_min >= WACH_MIN_MIN:
                        if quelle_wechselt:
                            wach_min_lueckenhaft += luecke_min
                        else:
                            wach_min += luecke_min
                        wachphasen.append({
                            "von": prev_e.isoformat(timespec="seconds"),
                            "bis": b.isoformat(timespec="seconds"),
                            "von_uhr": prev_e.strftime("%H:%M"),
                            "bis_uhr": b.strftime("%H:%M"),
                            "minuten": luecke_min,
                            "art": "luecke",
                            "quelle_wechselt": quelle_wechselt,
                        })
                        phasen_liste.append({
                            "von": prev_e.isoformat(timespec="seconds"),
                            "bis": b.isoformat(timespec="seconds"),
                            "von_iso": prev_e.isoformat(timespec="seconds"),
                            "bis_iso": b.isoformat(timespec="seconds"),
                            "von_uhr": prev_e.strftime("%H:%M"),
                            "bis_uhr": b.strftime("%H:%M"),
                            "stufe": "wach",
                            "art": "luecke",
                            "minuten": luecke_min,
                            "quelle_wechselt": quelle_wechselt,
                        })
                    else:
                        phasen_liste.append({
                            "von": prev_e.isoformat(timespec="seconds"),
                            "bis": b.isoformat(timespec="seconds"),
                            "von_iso": prev_e.isoformat(timespec="seconds"),
                            "bis_iso": b.isoformat(timespec="seconds"),
                            "von_uhr": prev_e.strftime("%H:%M"),
                            "bis_uhr": b.strftime("%H:%M"),
                            "stufe": "luecke",
                            "art": "kleinstluecke",
                            "minuten": luecke_min,
                            "quelle_wechselt": False,
                        })

            dauer = int(round((e - b).total_seconds() / 60))
            phasen = [p for p in n.get("phasen") or [] if isinstance(p, dict)]
            if phasen:
                phasen_bekannt = True
                sess_wach = 0
                for i, p in enumerate(phasen):
                    pb = zeit_lesen(p.get("beginn"))
                    pe = zeit_lesen(p.get("ende"))
                    if not pb or not pe or pe <= pb:
                        continue
                    pb_lok = pb.astimezone() if pb.tzinfo is not None else pb.astimezone()
                    pe_lok = pe.astimezone() if pe.tzinfo is not None else pe.astimezone()
                    p_min = int(round((pe_lok - pb_lok).total_seconds() / 60))
                    stufe = p.get("stufe")
                    if stufe in WACH_STUFEN:
                        sess_wach += p_min
                        am_anfang = (pb_lok == block_beginn)
                        am_ende = (pe_lok == block_ende)
                        if p_min >= WACH_MIN_MIN and not am_anfang and not am_ende:
                            wachphasen.append({
                                "von": pb_lok.isoformat(timespec="seconds"),
                                "bis": pe_lok.isoformat(timespec="seconds"),
                                "von_uhr": pb_lok.strftime("%H:%M"),
                                "bis_uhr": pe_lok.strftime("%H:%M"),
                                "minuten": p_min,
                                "art": "in_sitzung",
                                "quelle_wechselt": False,
                            })
                    elif stufe == "rem":
                        rem_min += p_min
                    elif stufe == "tief":
                        tief_min += p_min
                    elif stufe == "leicht":
                        leicht_min += p_min
                    elif stufe in ("schlafend", "unbekannt"):
                        ohne_phase_min += p_min

                    norm_stufe = stufe
                    if stufe in WACH_STUFEN:
                        norm_stufe = "wach"
                    elif stufe in ("schlafend", "unbekannt"):
                        norm_stufe = "schlafend"
                    elif stufe not in ("tief", "rem", "leicht", "wach"):
                        norm_stufe = "schlafend"

                    phasen_liste.append({
                        "von": pb_lok.isoformat(timespec="seconds"),
                        "bis": pe_lok.isoformat(timespec="seconds"),
                        "von_iso": pb_lok.isoformat(timespec="seconds"),
                        "bis_iso": pe_lok.isoformat(timespec="seconds"),
                        "von_uhr": pb_lok.strftime("%H:%M"),
                        "bis_uhr": pe_lok.strftime("%H:%M"),
                        "stufe": norm_stufe,
                        "art": p.get("art", "phase"),
                        "minuten": p_min,
                    })

                wach_min += sess_wach
                abschnitt_schlaf = max(0, dauer - sess_wach)
                schlaf_min += abschnitt_schlaf
            else:
                schlaf_min += dauer
                ohne_phase_min += dauer
                abschnitt_schlaf = dauer
                phasen_liste.append({
                    "von": b.isoformat(timespec="seconds"),
                    "bis": e.isoformat(timespec="seconds"),
                    "von_iso": b.isoformat(timespec="seconds"),
                    "bis_iso": e.isoformat(timespec="seconds"),
                    "von_uhr": b.strftime("%H:%M"),
                    "bis_uhr": e.strftime("%H:%M"),
                    "stufe": "schlafend",
                    "art": "abschnitt",
                    "minuten": dauer,
                })

            abschnitte.append({
                "id": n.get("id"),
                "quelle": n.get("quelle") or "uhr",
                "quelle_kennung": n.get("quelle_kennung"),
                "notiz": n.get("notiz"),
                "von": b.strftime("%H:%M"),
                "bis": e.strftime("%H:%M"),
                "von_iso": b.isoformat(timespec="seconds"),
                "bis_iso": e.isoformat(timespec="seconds"),
                "von_uhr": b.strftime("%H:%M"),
                "bis_uhr": e.strftime("%H:%M"),
                "schlaf_min": abschnitt_schlaf,
            })

        nickerchen = ist_nickerchen(block_beginn, block_ende)
        sitzung_ids = [n.get("id") for _, _, n in sitzung_liste if isinstance(n.get("id"), str)]
        quellen = {(n.get("quelle") or "uhr") for _, _, n in sitzung_liste}
        block_dict: Dict[str, Any] = {
            "key": f"{nacht_zum}_{block_beginn.strftime('%H%M')}_{block_ende.strftime('%H%M')}",
            "id": sitzung_ids[0] if len(sitzung_ids) == 1 else None,
            "ids": sitzung_ids,
            "quelle": next(iter(quellen)) if len(quellen) == 1 else "gemischt",
            "beginn_iso": block_beginn.isoformat(timespec="seconds"),
            "ende_iso": block_ende.isoformat(timespec="seconds"),
            "notiz": next((n.get("notiz") for _, _, n in sitzung_liste if isinstance(n.get("notiz"), str) and n["notiz"].strip()), None),
            "nacht_zum": nacht_zum,
            "einschlafen": block_beginn.strftime("%H:%M"),
            "aufwachen": block_ende.strftime("%H:%M"),
            "dauer_min": int(round((block_ende - block_beginn).total_seconds() / 60)),
            "schlaf_min": schlaf_min,
            "rem_min": rem_min,
            "tief_min": tief_min,
            "leicht_min": leicht_min,
            "phasen_summe": tief_min + rem_min + leicht_min,
            "wach_min": wach_min,
            "wach_min_lueckenhaft": wach_min_lueckenhaft,
            "ohne_phase_min": ohne_phase_min,
            "wach_phasen": len(wachphasen),
            "phasen_bekannt": phasen_bekannt,
            "nickerchen": nickerchen,
            "abschnitte": abschnitte,
            "wachphasen": wachphasen,
            "phasen": phasen_liste,
        }
        block_dict["text"] = block_zeile(block_dict)
        erg_bloecke.append(block_dict)

    return sorted(erg_bloecke, key=lambda b: (b["nacht_zum"], b["aufwachen"]))


def schlaf_text(naechte: List[Dict[str, Any]]) -> str:
    """Klartext für Chat und Oberfläche auf Basis von Schlafblöcken."""
    bloecke = schlafbloecke(naechte)
    if not bloecke:
        return ("Keine Schlafdaten im Zeitraum. Die Uhr liefert sie über Health Connect an Hey Agent; "
                "die App überträgt sie beim Öffnen.")
    zeilen = [block_zeile(b) for b in bloecke]
    nur_naechte = [b for b in bloecke if not b.get("nickerchen")]
    if len(nur_naechte) > 1:
        schlaf = [b["schlaf_min"] for b in nur_naechte]
        schnitt_schlaf = round(sum(schlaf) / len(schlaf))
        schnitt_tief = round(sum(b["tief_min"] for b in nur_naechte) / len(nur_naechte))
        kuerzeste = min(nur_naechte, key=lambda b: b["schlaf_min"])
        laengste = max(nur_naechte, key=lambda b: b["schlaf_min"])
        zeilen.append(f"Schnitt über {len(nur_naechte)} Nächte: {dauer_text(schnitt_schlaf)} Schlaf, "
                      f"davon {dauer_text(schnitt_tief)} Tiefschlaf; kürzeste Nacht zum "
                      f"{_datum_de(kuerzeste['nacht_zum'])} ({dauer_text(kuerzeste['schlaf_min'])}), "
                      f"längste zum {_datum_de(laengste['nacht_zum'])} "
                      f"({dauer_text(laengste['schlaf_min'])}).")
        effizienzen = [e for e in (schlafeffizienz(b) for b in nur_naechte) if e is not None]
        if effizienzen:
            wort = "Nacht" if len(effizienzen) == 1 else "Nächte"
            zeilen[-1] += (f" Schlafeffizienz im Schnitt {round(sum(effizienzen) / len(effizienzen))} % "
                           f"({len(effizienzen)} {wort} mit Wachdaten).")
    return "\n".join(zeilen)


# ── Stunden verteilen ──────────────────────────────────────────────────────

def _lokal(zeit: datetime, zone: Optional[tzinfo]) -> datetime:
    """In ``zone`` umrechnen; ohne Zone gilt die Systemzeit (kennt die Zeitumstellung)."""
    return zeit.astimezone(zone) if zone is not None else zeit.astimezone()


def stunden_verteilen(von: Any, bis: Any, zone: Optional[tzinfo] = None) -> List[str]:
    """Jede angebrochene Stunde in ``[von, bis)`` als Ortszeit ``JJJJ-MM-TTTHH:00±HH:MM``.

    Gezählt wird in echten Stunden: Bei der Rückstellung erscheint 02:00 zweimal
    (einmal mit +02:00, einmal mit +01:00) — beide Stunden wurden erlebt.
    """
    a, b = zeit_lesen(von), zeit_lesen(bis)
    if not a or not b or b <= a:
        return []
    schritt = _lokal(a, zone).replace(minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    ende = b.astimezone(timezone.utc)
    stunden: List[str] = []
    while schritt < ende:
        stunden.append(_lokal(schritt, zone).isoformat(timespec="minutes"))
        schritt += timedelta(hours=1)
    return stunden


# ── Schlaf aus den Knöpfen ─────────────────────────────────────────────────

def _nacht_abschliessen(beginn: datetime, ende: Optional[datetime], wach_min: int,
                        wach_phasen: int) -> Dict[str, Any]:
    dauer = int(round((ende - beginn).total_seconds() / 60)) if ende else 0
    return {
        "beginn": beginn.isoformat(timespec="seconds"),
        "ende": ende.isoformat(timespec="seconds") if ende else None,
        "nacht_zum": ende.date().isoformat() if ende else None,
        "dauer_min": dauer,
        "wach_min": wach_min if ende else 0,
        "schlaf_min": max(0, dauer - wach_min) if ende else 0,
        "wach_phasen": wach_phasen if ende else 0,
        "offen": ende is None,
    }


def schlaf_aus_ereignissen(ereignisse: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Nächte aus „Ich gehe schlafen / Kann nicht schlafen / Gehe wieder schlafen / Ich wache auf".

    Reihenfolge der Eingabe egal (nach Zeit sortiert). Verirrte Knöpfe (aufwachen ohne
    Schlaf, wieder_schlafen ohne Wachliegen, doppeltes schlafen) werden ignoriert. Liegt ein
    neues „schlafen" mehr als 24 Stunden nach dem Beginn, bleibt die alte Nacht offen
    (Aufwachen vergessen) und eine neue beginnt. Wachliegen bis zum Aufstehen zählt als wach.
    """
    zeitlich = []
    for e in ereignisse or []:
        if not isinstance(e, dict):
            continue
        zeit = zeit_lesen(e.get("zeit"))
        if zeit:
            zeitlich.append((zeit, e.get("ereignis")))
    zeitlich.sort(key=lambda z: z[0])

    naechte: List[Dict[str, Any]] = []
    beginn: Optional[datetime] = None
    wach_seit: Optional[datetime] = None
    wach_min = wach_phasen = 0

    def wach_beenden(bis: datetime) -> None:
        nonlocal wach_seit, wach_min
        if wach_seit is not None:
            wach_min += int(round((bis - wach_seit).total_seconds() / 60))
            wach_seit = None

    for zeit, ereignis in zeitlich:
        if ereignis == "schlafen":
            if beginn is None:
                beginn, wach_min, wach_phasen = zeit, 0, 0
            elif zeit - beginn > MAX_NACHT:
                naechte.append(_nacht_abschliessen(beginn, None, 0, 0))
                beginn, wach_seit, wach_min, wach_phasen = zeit, None, 0, 0
            elif wach_seit is not None:
                wach_beenden(zeit)
        elif beginn is None:
            continue
        elif ereignis == "wach_liegen" and wach_seit is None:
            wach_seit = zeit
            wach_phasen += 1
        elif ereignis == "wieder_schlafen":
            wach_beenden(zeit)
        elif ereignis == "aufwachen":
            wach_beenden(zeit)
            naechte.append(_nacht_abschliessen(beginn, zeit, wach_min, wach_phasen))
            beginn = None
    if beginn is not None:
        naechte.append(_nacht_abschliessen(beginn, None, 0, 0))
    return naechte


# ── Letzter Stand und offene Stunden (für das Pop-up) ──────────────────────

SCHLAEFT_EREIGNISSE = ("schlafen", "wach_liegen", "wieder_schlafen")


def letzter_stand(eintraege: List[Dict[str, Any]], jetzt: Optional[datetime] = None) -> Dict[str, Any]:
    """``{"letzter_eintrag": ISO | None, "schlaeft": bool}`` aus Stunden-, Schlaf- und Uhr-Einträgen.

    Zeitpunkt eines Stunden-Eintrags ist ``bis`` (sonst ``von``), eines Schlaf-Ereignisses ``zeit``,
    einer Uhr-Nacht ``ende`` (S9: die Nacht deckt ihre Stunden; ein künftiges Ende zählt nicht).
    ``schlaeft`` gilt, wenn das letzte Ereignis ein Schlaf-Knopf der Nacht ist und höchstens
    24 Stunden zurückliegt — ein späterer Stunden-Eintrag beendet den Schlaf.
    """
    jetzt = jetzt or datetime.now(timezone.utc)
    letzter: Optional[tuple] = None
    for e in eintraege or []:
        if not isinstance(e, dict):
            continue
        if e.get("art") == "stunde":
            roh = e.get("bis") or e.get("von")
        elif e.get("art") == "schlaf":
            roh = e.get("zeit")
        elif e.get("art") == "schlafnacht":
            roh = e.get("ende")
        else:
            continue
        zeit = zeit_lesen(roh)
        if e.get("art") == "schlafnacht" and zeit and zeit > jetzt:
            continue
        # Gleiche Zeit (Schnellknöpfe in derselben Sekunde): der später erfasste gewinnt,
        # bei gleicher Erfassungssekunde der spätere in der Liste (Reihenfolge der Datei).
        rang = (zeit, str(e.get("erfasst_um") or ""))
        if zeit and (letzter is None or rang >= letzter[0]):
            letzter = (rang, roh, e)
    if letzter is None:
        return {"letzter_eintrag": None, "schlaeft": False}
    (zeit, _), roh, e = letzter
    schlaeft = (e.get("art") == "schlaf" and e.get("ereignis") in SCHLAEFT_EREIGNISSE
                and jetzt - zeit <= MAX_NACHT)
    return {"letzter_eintrag": roh, "schlaeft": bool(schlaeft)}


def offene_stunden(letzter_eintrag: Any, jetzt: datetime, schlaeft: bool) -> int:
    """Volle Stunden seit dem letzten Eintrag; im Schlaf 0; ohne jeden Eintrag 1."""
    if schlaeft:
        return 0
    zeit = zeit_lesen(letzter_eintrag)
    if zeit is None:
        return 1
    rest = jetzt - zeit
    if rest <= timedelta(0):
        return 0
    return int(rest // timedelta(hours=1))


# ── Fehlende Felder je Stunden-Eintrag ─────────────────────────────────────

def _zahl_im_bereich(wert: Any, unten: float, oben: float) -> bool:
    return (isinstance(wert, (int, float)) and not isinstance(wert, bool)
            and unten <= wert <= oben)


def fehlende_felder(eintrag: Dict[str, Any]) -> List[str]:
    """Felder, nach denen die Rückfrage-Einblendung fragt (Stimmung 1–5, Anspannung 0–100).

    Ungültige Werte zählen als fehlend. Schlaf-Ereignisse haben keine Rückfragen. Essen
    wird nie nachgefragt: es wird erfasst, wenn es im Satz vorkommt (11.11.2026), bleibt
    aber optional — kein Stress (Sebastians Wunsch).
    """
    if not isinstance(eintrag, dict) or eintrag.get("art") != "stunde":
        return []
    fehlt: List[str] = []
    if not _zahl_im_bereich(eintrag.get("stimmung"), 1, 5):
        fehlt.append("stimmung")
    if not _zahl_im_bereich(eintrag.get("anspannung"), 0, 100):
        fehlt.append("anspannung")
    gefuehle = eintrag.get("gefuehle")
    if not (isinstance(gefuehle, list)
            and any(isinstance(g, str) and g.strip() for g in gefuehle)):
        fehlt.append("gefuehle")
    aktivitaet = eintrag.get("aktivitaet")
    if not (isinstance(aktivitaet, str) and aktivitaet.strip()):
        fehlt.append("aktivitaet")
    return fehlt
