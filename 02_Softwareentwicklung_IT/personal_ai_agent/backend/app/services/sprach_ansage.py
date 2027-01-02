"""Ansage vor dem Nachschlagen im Sprachgespräch (#875).

Sagt aus den Angaben des Werkzeugaufrufs, wonach Orbi wo sucht. Daran hört Sebastian, ob die Frage richtig
verstanden ist. Feste Texte statt eines zweiten Modellaufrufs: keine Wartezeit, keine Kosten.
"""
from __future__ import annotations

import json
import re
from datetime import date
from typing import Any, Dict, List, Tuple

# Werkzeug -> (Satzteil, Felder mit dem Gesuchten). Der Satzteil folgt auf „Ich“.
_TEILE: Dict[str, Tuple[str, Tuple[str, ...]]] = {
    "web_suche": ("suche im Internet", ("anfrage",)),
    "archiv_suchen": ("suche in deinen Chats", ("frage",)),
    "archiv_weiterlesen": ("lese im Chat weiter", ()),
    "whatsapp_neu": ("schaue in deine neuen WhatsApp-Nachrichten", ()),
    "whatsapp_gruppen": ("schaue in deine WhatsApp-Gruppen", ()),
    "whatsapp_anlass_vorschlaege": ("schaue nach Anlass-Vorschlägen aus deinen WhatsApp-Bildern", ()),
    "beziehungen_graph_suchen": ("suche im Beziehungs-Graph", ("frage",)),
    "archiv_erkenntnisse_suchen": ("suche in deinen bestätigten Archiv-Erkenntnissen", ("frage",)),
    "spotify_playlist_aendern": ("prüfe deine Spotify-Playlist-Änderung", ("playlist", "suchtext")),
    "android_steuern": ("prüfe die Handy-Steuerung", ()),
    "erinnerungen_suchen": ("suche in deinen Erinnerungen", ("frage",)),
    "notizen_suchen": ("suche in deinen Notizen", ("frage", "person")),
    "dateien_suchen": ("suche in deinen Dateien", ("stichwort",)),
    "datei_ansehen": ("öffne die Datei", ()),
    "fotos_uebersicht": ("suche in deinen Fotos", ("suche",)),
    "fotos_mit_person": ("suche in deinen Fotos", ("person",)),
    "personen_liste": ("schaue in deine Personenliste", ()),
    "person_auskunft": ("schaue bei deinen Personen", ("person",)),
    "wer_war_wann": ("schaue in deine Tagesbelege", ("datum",)),
    "kalender_termine": ("schaue in deinen Kalender", ()),
    "mails_ungelesen": ("schaue in deine Mails", ()),
    "mails_pruefen": ("schaue in deine Mails", ()),
    "mails_zusammenfassen": ("fasse deine Mails zusammen", ()),
    "mail_lesen": ("öffne die Mail", ()),
    "schlaf_abfragen": ("schaue in deine Schlafdaten", ()),
    "schlafbilanz_abfragen": ("schaue in deine Schlafdaten", ()),
    "alltag_abfragen": ("schaue in deine Alltagsdaten", ()),
    "anlaesse_befinden": ("vergleiche Anlässe mit deinem Befinden", ()),
    "meine_konzerte": ("schaue in deine Konzerte", ()),
    "setlist_kuenstler": ("suche die Setlist", ()),
    "youtube_verlauf": ("schaue in deinen YouTube-Verlauf", ()),
    "youtube_video": ("schaue mir das Video an", ()),
    "spotify_playlists": ("schaue in deine Playlists", ()),
    "sonos_status": ("schaue nach deinen Sonos-Boxen", ()),
    "sonos_steuern": ("steuere Sonos", ()),
    "dispatch_background_job": ("starte den Hintergrundauftrag", ()),
}
_ANFANG = (("orbitdesk_", "frage bei OrbitDesk nach"), ("pc_", "schaue auf deinen PC"), ("musik", "schaue bei deiner Musik nach"),
           ("erinnerung", "ändere deine Erinnerungen"), ("notiz", "speichere die Notiz"), ("person_", "ändere das Personenprofil"))
_MONATE = "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split()
MAX_GESUCHT = 70


def _tag(m: "re.Match[str]") -> str:
    try:
        d = date.fromisoformat(m.group())
    except ValueError:
        return m.group()
    return f"{d.day}. {_MONATE[d.month - 1]} {d.year}"


def _sprechbar(wert: Any) -> str:
    text = re.sub(r"[*_`#<>|„“\"\\]", " ", str(wert or ""))
    text = re.sub(r"\b\d{4}-\d\d-\d\d\b", _tag, " ".join(text.split())).strip(" .!?:;,")
    return text if len(text) <= MAX_GESUCHT else text[:MAX_GESUCHT].rsplit(" ", 1)[0]


def _teil(name: str, argumente: Any) -> str:
    try:
        args = json.loads(argumente) if isinstance(argumente, str) else argumente
    except ValueError:
        args = {}
    args = args if isinstance(args, dict) else {}
    if name not in _TEILE:
        return next((text for anfang, text in _ANFANG if name.startswith(anfang)), "")
    text, felder = _TEILE[name]
    if name == "archiv_suchen":
        kontakt, quelle = _sprechbar(args.get("kontakt")), str(args.get("quelle") or "").lower()
        if kontakt:
            text = f"suche in deinen Chats mit {kontakt}"
        elif quelle in ("agenten", "codex", "antigravity", "hermes"):
            text = "suche in deinen Gesprächen mit den Agenten"
        elif quelle == "whatsapp":
            text = "suche in deinem WhatsApp-Archiv"
    gesucht = next((g for g in (_sprechbar(args.get(f)) for f in felder) if g), "")
    return f"{text} nach „{gesucht}“" if gesucht else text


def ansage(aufrufe: List[Dict[str, Any]], gesagt: "set[str] | None" = None) -> str:
    """Ein Satz zu höchstens zwei neuen Schritten; leer, wenn alles schon gesagt ist.

    ``gesagt`` merkt sich Wo-Angaben des laufenden Zugs, damit dieselbe Suche mit anderen Worten nicht erneut angesagt wird.
    """
    gesagt = set() if gesagt is None else gesagt
    weiter, teile = bool(gesagt), []
    for a in aufrufe or []:
        f = a.get("function") or {}
        teil = _teil(str(f.get("name") or "").strip().lower(), f.get("arguments"))
        ort = teil.split(" nach „")[0]
        if ort and ort not in gesagt:
            gesagt.add(ort)
            teile.append(teil)
    if not teile:
        if weiter:
            return ""
        gesagt.add("-")
        return "Moment, ich prüfe das kurz."
    satz = " und ".join(teile[:2])
    return f"Ich {satz}." if not weiter else f"Ich {satz.replace(' ', ' noch ', 1)}."
