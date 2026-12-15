"""Musik und Schlaf verknüpfen (24.11.2026, Plan `.hermes/plans/musik-und-schlaf.md`).

Frage: Höre ich abends Musik, und wie schlafe ich danach? Grundlage sind einzelne stats.fm-Streams
(Endzeit, gespielte Minuten) und die Schlafnächte der Uhr. Die Nacht-Zuordnung kommt unverändert aus
``alltag_auswertung`` (eine Nacht je Tag des Aufwachens, geteilte Nächte verbunden).

Reines Rechnen, kein Netz: Der Abruf liegt in ``statsfm_service.streams_im_zeitraum``.
Keine Songtitel im Ergebnis (Plan E9), keine medizinischen Bewertungen.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, Iterable, List, Optional, Tuple

from app.services import alltag_auswertung as aw
from app.services.alltag_rechnen import dauer_text
from app.services.statsfm_service import _endzeit_lesen  # gleiche Lesart wie der Abruf

ABEND_STD = 3              # so weit vor dem Einschlafen zählt Musik zum Abend
KURZ_VORHER_MIN = 60       # Musik bis so kurz vorher: Nacht „mit Musik“
BEIM_EINSCHLAFEN_MIN = 30  # endet ein Stream bis so lange nach dem Einschlafen: Musik beim Einschlafen
MIN_JE_GRUPPE = 3          # Vergleich erst ab so vielen Nächten je Gruppe (Plan E6)


def streams_lokal(roh: Iterable[Any]) -> List[Dict[str, Any]]:
    """stats.fm-Streams (roh oder aus ``streams_im_zeitraum``) → ``{ende: naive Ortszeit, minuten}``.

    Die Nächte rechnet ``alltag_auswertung`` in naiver Ortszeit; die Streams kommen in UTC.
    Regel: ``ende`` mit Zone wird in Ortszeit umgerechnet, ``ende`` ohne Zone gilt schon als Ortszeit
    (so ist die Funktion idempotent). Rohe ``endTime``-Werte sind immer UTC.
    """
    ergebnis: List[Dict[str, Any]] = []
    for s in roh or []:
        if not isinstance(s, dict):
            continue
        ende = s.get("ende")
        minuten = s.get("minuten")
        if not isinstance(ende, datetime):
            ende = _endzeit_lesen(s.get("endTime"))
            ms = s.get("playedMs") or s.get("durationMs") or 0
            try:
                minuten = max(0.0, float(ms) / 60000.0)
            except (TypeError, ValueError):
                minuten = 0.0
        if ende is None:
            continue
        if ende.tzinfo is not None:
            ende = ende.astimezone().replace(tzinfo=None)
        ergebnis.append({"ende": ende, "minuten": float(minuten or 0.0)})
    ergebnis.sort(key=lambda s: s["ende"])
    return ergebnis


def abend_kennzahlen(einschlafen: datetime, streams: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Musik am Abend einer Nacht (``einschlafen`` und Stream-Enden in naiver Ortszeit).

    - ``abend_min``: gespielte Minuten der Streams, die in den ``ABEND_STD`` Stunden vor dem
      Einschlafen enden.
    - ``letzte_vor_min``: Minuten vom letzten Stream-Ende davor bis zum Einschlafen (None: keine Musik).
    - ``beim_einschlafen``: ein Stream endet bis ``BEIM_EINSCHLAFEN_MIN`` nach dem Einschlafen.
    - ``mit_musik``: Musik bis ``KURZ_VORHER_MIN`` vorher oder beim Einschlafen.
    """
    abend_beginn = einschlafen - timedelta(hours=ABEND_STD)
    danach_ende = einschlafen + timedelta(minutes=BEIM_EINSCHLAFEN_MIN)
    abend_min = 0.0
    letzte: Optional[datetime] = None
    beim = False
    for s in streams:
        ende = s["ende"]
        if abend_beginn <= ende <= einschlafen:
            abend_min += s["minuten"]
            if letzte is None or ende > letzte:
                letzte = ende
        elif einschlafen < ende <= danach_ende:
            beim = True
    letzte_vor = None if letzte is None else int(round((einschlafen - letzte).total_seconds() / 60))
    mit = beim or (letzte_vor is not None and letzte_vor <= KURZ_VORHER_MIN)
    return {"abend_min": round(abend_min, 1), "letzte_vor_min": letzte_vor, "beim_einschlafen": beim,
            "mit_musik": mit}


def naechte_mit_beginn(naechte: List[Dict[str, Any]]) -> List[Tuple[str, Dict[str, Any], datetime]]:
    """(Tag des Aufwachens, Nacht, Einschlafbeginn in naiver Ortszeit), nach Tag sortiert."""
    return [(tag, n, aw._beginn(n)) for tag, n in sorted(aw._naechte_je_tag(naechte).items())]


def fenster_ms(naechte: List[Dict[str, Any]]) -> Optional[Tuple[int, int]]:
    """Abruffenster für stats.fm (Plan E10): frühester Einschlafbeginn − 3 Std. bis spätester + 30 Min."""
    beginne = [b for _, _, b in naechte_mit_beginn(naechte)]
    if not beginne:
        return None
    von = min(beginne) - timedelta(hours=ABEND_STD)
    bis = max(beginne) + timedelta(minutes=BEIM_EINSCHLAFEN_MIN)
    # naive Ortszeit → Epoch-ms (astimezone() hängt die lokale Zone an)
    return int(von.astimezone().timestamp() * 1000), int(bis.astimezone().timestamp() * 1000)


def _schnitt(werte: List[float]) -> Optional[float]:
    return sum(werte) / len(werte) if werte else None


def _gruppe_text(gruppe: List[Tuple[Dict[str, Any], Dict[str, Any]]]) -> Tuple[str, str]:
    """(Schlafdauer, Einschlafuhrzeit) im Schnitt einer Gruppe."""
    schlaf = _schnitt([float(n.get("schlaf_min") or 0) for n, _ in gruppe]) or 0.0
    uhr = _schnitt([float(aw._abend_minuten(n["einschlafen"])) for n, _ in gruppe]) or 0.0
    return dauer_text(int(round(schlaf))), aw._uhrzeit_aus_abend_minuten(uhr)


def musik_und_schlaf_text(naechte: List[Dict[str, Any]], stunden: List[Dict[str, Any]],
                          musik: Dict[str, Any]) -> str:
    """Abendmusik neben Schlaf und Stimmung am Tag danach (Plan E4–E7)."""
    liste = naechte_mit_beginn(naechte)
    if not liste:
        return "Im Zeitraum gibt es keine Schlafnächte der Uhr."
    if not musik.get("ok"):
        return ("Der Musikverlauf war gerade nicht abrufbar (stats.fm). Schlafnächte im Zeitraum: "
                f"{len(liste)}.")
    if not musik.get("eingerichtet", True):
        return ("stats.fm ist noch nicht eingerichtet, deshalb fehlt der Musikverlauf. "
                f"Schlafnächte im Zeitraum: {len(liste)}.")

    streams = streams_lokal(musik.get("streams") or [])
    tag_k = aw.tag_kennzahlen(stunden)
    paare = [(n, abend_kennzahlen(beginn, streams)) for _, n, beginn in liste]
    mit = [(n, k) for n, k in paare if k["mit_musik"]]
    ohne = [(n, k) for n, k in paare if not k["mit_musik"]]
    beim = sum(1 for _, k in paare if k["beim_einschlafen"])
    abend_schnitt = _schnitt([k["abend_min"] for _, k in paare]) or 0.0

    kopf = (f"Musik und Schlaf ({len(paare)} Nächte, davon {len(mit)} mit Musik in der letzten Stunde "
            f"vor dem Einschlafen")
    if beim:
        kopf += f", {beim} mit Musik beim Einschlafen"
    teile = [kopf + "):",
             f"Abends ({ABEND_STD} Std. vor dem Einschlafen) im Schnitt {int(round(abend_schnitt))} Min. Musik."]

    if len(mit) < MIN_JE_GRUPPE or len(ohne) < MIN_JE_GRUPPE:
        teile.append(f"Für einen Vergleich fehlen noch Nächte (je Gruppe mindestens {MIN_JE_GRUPPE}).")
        return " ".join(teile)

    dauer_mit, uhr_mit = _gruppe_text(mit)
    dauer_ohne, uhr_ohne = _gruppe_text(ohne)
    teile.append(f"Mit Musik kurz vor dem Schlafen: im Schnitt {dauer_mit} Schlaf, eingeschlafen gegen "
                 f"{uhr_mit}; ohne: {dauer_ohne}, gegen {uhr_ohne}.")

    tief_mit = [float(n.get("tief_min") or 0) for n, _ in mit if n.get("phasen_bekannt")]
    tief_ohne = [float(n.get("tief_min") or 0) for n, _ in ohne if n.get("phasen_bekannt")]
    if len(tief_mit) >= MIN_JE_GRUPPE and len(tief_ohne) >= MIN_JE_GRUPPE:
        satz = (f"Tiefschlaf im Schnitt {dauer_text(int(round(_schnitt(tief_mit) or 0)))} gegenüber "
                f"{dauer_text(int(round(_schnitt(tief_ohne) or 0)))}")
        teile.append(satz if satz.endswith(".") else satz + ".")   # dauer_text endet oft auf „Min.“

    def stimmungen(gruppe: List[Tuple[Dict[str, Any], Dict[str, Any]]]) -> List[float]:
        werte = []
        for n, _ in gruppe:
            k = tag_k.get(str(n.get("nacht_zum") or ""))
            if k and k.get("stimmung") is not None:
                werte.append(float(k["stimmung"]))
        return werte

    st_mit, st_ohne = stimmungen(mit), stimmungen(ohne)
    if len(st_mit) >= MIN_JE_GRUPPE and len(st_ohne) >= MIN_JE_GRUPPE:
        teile.append(f"Stimmung am Tag danach {aw._komma(_schnitt(st_mit) or 0)} gegenüber "
                     f"{aw._komma(_schnitt(st_ohne) or 0)}.")
    teile.append("Nur ein Zusammenhang, kein Beweis.")
    return " ".join(teile)
