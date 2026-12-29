#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Importiert WhatsApp-Nachrichten aus der entschluesselten Sicherung ins Archiv.

Quelle ist die bereits entschluesselte ``msgstore.db`` (nur LESEND geoeffnet,
``file:...?mode=ro``). Ziel ist ``normalized/messages.jsonl`` im Archivordner -
es wird **angehaengt**, nie neu gebaut, nie neu sortiert: die Zeilennummer in
dieser Datei ist der Rueckweg vom Index zur Originalnachricht.

Was importiert wird
===================

Eine Zeile je Nachricht mit darstellbarem Inhalt:

* **Text** - alles mit ``text_data``.
* **Anhang** - Nachrichten ohne Text mit Medienbezug; als Platzhalter
  ``<Dateiname> (Datei angehaengt)`` - dieselbe Form, die der WhatsApp-Export
  benutzt und die der Adapter ``src/adapters/whatsapp.py`` bereits kennt.
* **geloescht** - geloeschte Nachrichten bekommen den Wortlaut aus dem Export
  (``Diese Nachricht wurde geloescht.`` bzw. ``Du hast diese Nachricht
  geloescht.``).
* **Anruf** - ``Verpasster Sprachanruf`` / ``Verpasster Videoanruf``
  (Dauer 0) bzw. ``Sprachanruf`` / ``Videoanruf``.
* **Standort** - ``Standort: <url>``, wenn eine URL vorliegt.

Nicht importiert werden Nachrichten ohne Text und ohne jeden dieser Bezuege:
Systemereignisse (Gruppenbeitritte, Einstellungen), Kontaktkarten, Umfragen
und aehnliches. Sie werden im Bericht gezaehlt - nichts wird still verschluckt.

Doppelte vermeiden
==================

Die beiden bereits per Chatexport importierten Gespraeche stecken auch in der
Datenbank. Der Abgleich laeuft ueber Inhalt statt Namen: je bestehendem
WhatsApp-Gespraech wird der Datenbank-Chat mit der groessten Uebereinstimmung
aus ``(Text, Minute)`` gesucht. Das Ergebnis steht danach dauerhaft in
``whatsapp_kennungen.json`` neben dem Archiv, so aendert ein neuer Name nichts
mehr. Reicht der Beleg nicht, bleibt der Chat offen: Er wird gezaehlt, aber
nicht importiert. Fuer verknuepfte Chats (und, bei einem zweiten
Lauf, fuer alle bereits importierten) werden Nachrichten uebersprungen, die in
dieser Form schon im Archiv stehen. Der Lauf ist damit **wiederholbar**: ein
zweiter Aufruf findet 0 Neues.

Rollen
======

``user`` = eigene Nachrichten (``from_me``), ``kontakt`` = fremde,
``system`` = Systemnachrichten mit Text. In Gruppen steht der Absender vor dem
Text (``[Name] Text``), soweit er bekannt ist. Fremde Beitraege bekommen bewusst
nicht ``user`` - der Filter ``src/filter.py`` kann so spaeter entscheiden, was
den Rechner verlassen darf.

Geheimnis-Regel
===============

stdout/stderr nennen **nur Zahlen** - keine Namen, Nummern, Chatnamen oder
Nachrichteninhalte. Der Bericht zaehlt, er zitiert nicht.

Aufruf
======

    cd backend
    .venv/Scripts/python -m scripts.whatsapp_db_import --trocken
    .venv/Scripts/python -m scripts.whatsapp_db_import --schreiben

Ohne ``--schreiben`` aendert der Lauf nichts (Trockenlauf).
"""
from __future__ import annotations

import argparse
import collections
import datetime
import io
import json
import os
import re
import shutil
import sqlite3
import sys
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND not in sys.path:
    sys.path.insert(0, BACKEND)

from scripts.whatsapp_gruppen import mitglieder_je_gruppe  # noqa: E402
from scripts.whatsapp_kennungen import Kennungsbuch, KennungenKaputt, standard_pfad  # noqa: E402

# ── Standardpfade (persoenliche Daten, bewusst AUSSERHALB des Repos) ─────────

_PRIVAT = os.path.join(
    os.path.expanduser("~"), "Desktop", "workspace agentic engineering",
    "Chats von GPT, GEMINI, Claude",
)
STANDARD_DB = os.path.join(_PRIVAT, "whatsapp_uebertragung", "backup-decrypted", "Databases", "msgstore.db")
STANDARD_ZIEL = os.path.join(_PRIVAT, "normalized", "messages.jsonl")
STANDARD_ZUORDNUNG = os.path.join(os.path.expanduser("~"), "foto_sortierung", "whatsapp_zuordnung.json")

QUELLE = "whatsapp"

# Wortlaut wie im WhatsApp-Export bzw. in der App (nicht erfunden: die
# Formate stehen genau so in den bereits importierten Exportzeilen).
ZITAT_ANHANG = " (Datei angehängt)"
TEXT_GELOESCHT_FREMD = "Diese Nachricht wurde gelöscht."
TEXT_GELOESCHT_EIGEN = "Du hast diese Nachricht gelöscht."

# Verknuepfung bestehender Gespraeche: mindestens so viele (Text, Minute)-
# Treffer und mindestens dieser Anteil der bestehenden Zeilen.
MIN_TREFFER = 3
MIN_ANTEIL = 0.15

# Kostenschaetzung fuer den Index (archiv_index_bauen: 3,6 Zeichen/Token).
ZEICHEN_JE_TOKEN = 3.6
PREIS_JE_MIO_TOKEN = 0.02

UNSICHTBAR = re.compile("[\u200e\u200f\u202a\u202b\u202c\u202d\u202e\ufeff]")

TITEL_EINZEL = "WhatsApp mit {name}"
TITEL_GRUPPE = "WhatsApp-Gruppe: {name}"
TITEL_GRUPPE_OHNE = "WhatsApp-Gruppe"
TITEL_KANAL = "WhatsApp-Kanal: {name}"
TITEL_SONSTIGES = "WhatsApp"


def _normtext(text: Optional[str]) -> str:
    """Unsichtbare Steuerzeichen entfernen, aussen trimmen (wie der Adapter)."""
    return UNSICHTBAR.sub("", text or "").strip()


_ABSENDER = re.compile(r"^(?:\[[^\[\]\n]{1,80}\] )+")


def _vergleichstext(text: Optional[str]) -> str:
    """Text ohne vorangestellten Absender: Der kann fehlen oder spaeter anders heissen.

    Alle fuehrenden Klammern fallen weg, auch eigene der Nachricht. Sonst ergaeben
    ``[Name] [Info] Text`` im Archiv und ``[Info] Text`` in WhatsApp Verschiedenes.
    """
    return _ABSENDER.sub("", _normtext(text))


def zu_iso_ms(ms: Optional[int]) -> Optional[str]:
    """Epoch-Millisekunden nach ISO-8601 in UTC."""
    if ms is None:
        return None
    try:
        return datetime.datetime.fromtimestamp(
            ms / 1000, tz=datetime.timezone.utc
        ).isoformat()
    except (OSError, OverflowError, ValueError, TypeError):
        return None


def _minute_aus_iso(iso: Optional[str]) -> Optional[int]:
    if not iso:
        return None
    try:
        dt = datetime.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return int(dt.timestamp()) // 60


# ── Quelle lesen (nur lesend) ────────────────────────────────────────────────

def oeffne_ro(pfad: str) -> sqlite3.Connection:
    """Oeffnet die Datenbank strikt lesend."""
    if not os.path.isfile(pfad):
        raise FileNotFoundError(f"Datenbank nicht gefunden: {pfad}")
    con = sqlite3.connect(f"file:{pfad.replace(chr(92), '/')}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def _hat_tabelle(con: sqlite3.Connection, name: str) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)).fetchone() is not None


def lade_jids(con: sqlite3.Connection) -> Dict[int, List[str]]:
    """Je ``jid``-Zeile alle belegten Formen derselben Person (Nummer und LID), eigene zuerst."""
    eigen = {
        z[0]: f"{z[1]}@{z[2]}" for z in con.execute("SELECT _id, user, server FROM jid") if z[1] and z[2]
    }
    formen = {k: [v] for k, v in eigen.items()}
    if _hat_tabelle(con, "jid_map"):
        for lid, jid in con.execute("SELECT lid_row_id, jid_row_id FROM jid_map").fetchall():
            if lid in eigen and jid in eigen:
                formen[lid].append(eigen[jid])
                formen[jid].append(eigen[lid])
    return formen


def lade_absender(con: sqlite3.Connection, chats: Dict[int, Dict[str, Any]],
                  zuordnung: Dict[int, Dict[str, Any]]) -> Dict[int, str]:
    """Name je ``jid``-Zeile: Telefonbuch aus dem Einzelchat, sonst WhatsApp-Anzeigename."""
    formen = lade_jids(con)
    namen: Dict[str, str] = {}
    if _hat_tabelle(con, "lid_display_name"):
        for lid, name in con.execute("SELECT lid_row_id, display_name FROM lid_display_name").fetchall():
            for form in formen.get(lid, []) if name else []:
                namen[form] = name
    for eintrag in zuordnung.values():      # Telefonbuch auch fuer Gruppenmitglieder ohne Einzelchat
        for t in eintrag.get("teilnehmer") or []:
            if isinstance(t, dict) and t.get("im_telefonbuch") and t.get("name"):
                for form in formen.get(t.get("jid_row_id"), []):
                    namen[form] = str(t["name"])
    for chat_id, chat in chats.items():
        name = _name_aus_zuordnung(zuordnung.get(chat_id))
        if name and chat["server"] in ("s.whatsapp.net", "lid"):
            for form in chat.get("jids") or []:
                namen[form] = name
    ergebnis: Dict[int, str] = {}
    for zeile, eigene in formen.items():
        roh = next((namen[f] for f in eigene if f in namen), "")
        sauber = " ".join(re.sub(r"[\[\]]", "", _normtext(roh)).split())[:80].strip()
        if sauber:
            ergebnis[zeile] = sauber
    return ergebnis


def lade_chats(con: sqlite3.Connection) -> Dict[int, Dict[str, Any]]:
    """Alle Chats: Art (server), Gruppenname (subject), Kanalname (newsletter)."""
    con.row_factory = sqlite3.Row
    formen = lade_jids(con)
    chats: Dict[int, Dict[str, Any]] = {}
    for z in con.execute(
        "SELECT c._id AS id, c.jid_row_id AS jid, j.server AS server, c.subject AS subject, "
        "       n.name AS kanal "
        "FROM chat c JOIN jid j ON j._id = c.jid_row_id "
        "LEFT JOIN newsletter n ON n.chat_row_id = c._id"
    ):
        chats[z["id"]] = {
            "server": z["server"] or "",
            "jids": formen.get(z["jid"], []),
            "subject": (z["subject"] or "").strip() or None,
            "kanal": (z["kanal"] or "").strip() or None,
        }
    return chats


def lade_zusatz(con: sqlite3.Connection) -> Dict[str, Any]:
    """Medien, geloeschte, Anrufe, Standorte, Systemzeilen - je als Nachschlagewerk."""
    con.row_factory = sqlite3.Row
    medien: Dict[int, str] = {}
    for z in con.execute(
        "SELECT message_row_id AS mid, file_path AS pfad, media_name AS name "
        "FROM message_media"
    ):
        pfad = (z["pfad"] or "").replace("\\", "/").rstrip("/")
        dateiname = pfad.rsplit("/", 1)[-1] if pfad else ""
        medien[z["mid"]] = dateiname or (z["name"] or "").strip()

    geloescht: Set[int] = {
        z["message_row_id"] for z in con.execute("SELECT message_row_id FROM message_revoked")
    }
    system: Set[int] = {
        z["message_row_id"] for z in con.execute("SELECT message_row_id FROM message_system")
    }
    anrufe: Dict[int, Tuple[bool, int]] = {}
    for z in con.execute(
        "SELECT mc.message_row_id AS mid, cl.video_call AS video, cl.duration AS dauer "
        "FROM message_call_log mc JOIN call_log cl ON cl._id = mc.call_log_row_id"
    ):
        anrufe[z["mid"]] = (bool(z["video"]), int(z["dauer"] or 0))
    standorte: Dict[int, str] = {}
    for z in con.execute(
        "SELECT message_row_id AS mid, url FROM message_location "
        "WHERE url IS NOT NULL AND url != ''"
    ):
        standorte[z["mid"]] = z["url"]
    return {"medien": medien, "geloescht": geloescht, "system": system,
            "anrufe": anrufe, "standorte": standorte}


def lade_zuordnung(pfad: Optional[str]) -> Dict[int, Dict[str, Any]]:
    """Die private Zuordnung Chat <-> Telefonbuch (falls vorhanden).

    Fehlt die Datei, arbeitet der Import weiter - Chats ohne Namen bekommen
    dann die Ersatzkennung ``unbekannt-<chat_row_id>``.
    """
    if not pfad or not os.path.isfile(pfad):
        return {}
    with io.open(pfad, encoding="utf-8") as f:
        daten = json.load(f)
    karte: Dict[int, Dict[str, Any]] = {}
    for eintrag in daten.get("chats") or []:
        try:
            karte[int(eintrag["chat_row_id"])] = eintrag
        except (KeyError, TypeError, ValueError):
            continue
    return karte


def lade_db_nachrichten(con: sqlite3.Connection) -> Iterable[sqlite3.Row]:
    return con.execute(
        "SELECT _id AS mid, chat_row_id AS chat, from_me AS von_mir, "
        "       timestamp AS ts, text_data AS text, sender_jid_row_id AS absender "
        "FROM message ORDER BY _id"
    ).fetchall()


# ── Archiv lesen (fuer Abgleich und Wiederholbarkeit) ────────────────────────

def lade_bestehende(ziel: str) -> Dict[str, Any]:
    """Bestehende WhatsApp-Zeilen: je Gespraech die (Text, Minute)-Schluessel.

    Ausserdem: Titel je Gespraech (fuer verknuepfte Gespraeche) und die Menge
    aller Gespraechskennungen (fuer stabile Ersatzkennungen).
    """
    with io.open(ziel, encoding="utf-8") as f:
        return bestand_aus_zeilen(json.loads(z) for z in f if z.strip())


def bestand_aus_zeilen(saetze: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    """Wie :func:`lade_bestehende`, aus beliebiger Quelle (Archivdatei oder Suchindex)."""
    pro_gespraech: Dict[str, Set[Tuple[str, int]]] = collections.defaultdict(set)
    zeilen_je_gespraech: collections.Counter = collections.Counter()
    titel: Dict[str, str] = {}
    alle_kennungen: Set[str] = set()
    zeilen_gesamt = 0
    for rec in saetze:
        zeilen_gesamt += 1
        kennung = rec.get("conversation_id") or ""
        alle_kennungen.add(kennung)
        if rec.get("source") != QUELLE:
            continue
        zeilen_je_gespraech[kennung] += 1
        minute = _minute_aus_iso(rec.get("timestamp"))
        if minute is None:
            continue
        schluessel = (_vergleichstext(rec.get("text")), minute)
        pro_gespraech[kennung].add(schluessel)
        if kennung not in titel and rec.get("title"):
            titel[kennung] = rec["title"]
    return {"pro_gespraech": pro_gespraech, "zeilen_je_gespraech": zeilen_je_gespraech,
            "titel": titel, "alle_kennungen": alle_kennungen, "zeilen_gesamt": zeilen_gesamt}


def finde_verknuepfungen(bestehende: Dict[str, Any],
                         db_schluessel: Dict[Tuple[str, int], List[int]]) -> Dict[str, Any]:
    """Je bestehendem WhatsApp-Gespraech den passenden Datenbank-Chat finden.

    Gemessen wird die Schnittmenge der (Text, Minute)-Schluessel. Ein Gespraech
    gilt als verknuepft, wenn der beste Chat mindestens ``MIN_TREFFER`` Treffer
    und mindestens ``MIN_ANTEIL`` der bestehenden Zeilen deckt. Es wird nichts
    geraten: ohne Schwellwert bliebe die Zuordnung lieber offen.
    """
    verknuepft: Dict[str, int] = {}
    bericht: List[Dict[str, Any]] = []
    hinweise: Dict[int, List[Dict[str, Any]]] = collections.defaultdict(list)
    for kennung, schluessel in bestehende["pro_gespraech"].items():
        zaehler: collections.Counter = collections.Counter()
        for s in schluessel:
            for chat in set(db_schluessel.get(s, ())):
                zaehler[chat] += 1
        if not zaehler:
            continue
        (bester, treffer), *rest = zaehler.most_common(2)
        zweiter = rest[0][1] if rest else 0
        grenze = max(MIN_TREFFER, int(len(schluessel) * MIN_ANTEIL))
        if treffer >= grenze and treffer > zweiter:
            verknuepft[kennung] = bester
            bericht.append({"kennung": kennung, "chat": bester, "treffer": treffer,
                            "zweiter": zweiter,
                            "zeilen": bestehende["zeilen_je_gespraech"].get(kennung, len(schluessel))})
        else:
            # Kein sicherer Beleg, aber zu viel fuer Zufall: fuer baue_zeilen vormerken
            for chat, zahl in zaehler.items():
                if zahl >= max(1, int(len(schluessel) * MIN_ANTEIL)):
                    hinweise[chat].append({"kennung": kennung, "allein": len(zaehler) == 1,
                                           "vollstaendig": zahl == len(schluessel)})
    return {"verknuepft": verknuepft, "bericht": bericht, "hinweise": hinweise}


# ── Einordnung und Text je Nachricht ─────────────────────────────────────────

def klassifiziere(zeile: sqlite3.Row, zusatz: Dict[str, Any]) -> Tuple[str, Optional[str]]:
    """Kategorie und Text einer Datenbankzeile (ohne Rollenlogik)."""
    mid = zeile["mid"]
    text = _normtext(zeile["text"])
    if text:
        return ("system_text" if mid in zusatz["system"] else "text"), text
    if mid in zusatz["medien"]:
        dateiname = zusatz["medien"][mid]
        return "anhang", (dateiname + ZITAT_ANHANG) if dateiname else ZITAT_ANHANG.strip()
    if mid in zusatz["geloescht"]:
        return "geloescht", (
            TEXT_GELOESCHT_EIGEN if zeile["von_mir"] else TEXT_GELOESCHT_FREMD
        )
    if mid in zusatz["anrufe"]:
        video, dauer = zusatz["anrufe"][mid]
        art = "Videoanruf" if video else "Sprachanruf"
        return "anruf", (art if dauer > 0 else f"Verpasster {art}")
    if mid in zusatz["standorte"]:
        return "standort", f"Standort: {zusatz['standorte'][mid]}"
    return ("uebersprungen_system" if mid in zusatz["system"] else "uebersprungen_sonstiges"), None


def rolle(zeile: sqlite3.Row, zusatz: Dict[str, Any]) -> str:
    if zeile["mid"] in zusatz["system"]:
        return "system"
    return "user" if zeile["von_mir"] else "kontakt"


# ── Kennungen und Titel ──────────────────────────────────────────────────────

def _name_aus_zuordnung(eintrag: Optional[Dict[str, Any]]) -> Optional[str]:
    if not eintrag:
        return None
    namen = [
        n.strip() for n in (eintrag.get("telefonbuch_namen") or [])
        if n and n.strip() and n.strip().lower() != "unbekannt"
    ]
    if namen:
        return " / ".join(namen)
    wa = (eintrag.get("whatsapp_name") or "").strip()
    if wa and wa.lower() != "unbekannt":
        return wa
    return None


def _maske_aus_zuordnung(eintrag: Optional[Dict[str, Any]]) -> Optional[str]:
    maske = ((eintrag or {}).get("nummer_maske") or "").strip()
    return maske or None


def basis_kennung(chat_id: int, chat: Dict[str, Any],
                  eintrag: Optional[Dict[str, Any]]) -> Tuple[str, str]:
    """(Grundkennung, Titel) eines Chats - ohne Kollisionsbehandlung.

    Namen kommen aus der privaten Zuordnung (Telefonbuch, sonst
    WhatsApp-Anzeigename). Fehlt beides, steht statt einer vollen Nummer nur
    die Maske (``***1234``) in der Kennung - dieselbe Regel wie in
    ``zuordnung_bauen.py``.
    """
    server = chat.get("server") or ""
    if server == "g.us":
        name = chat.get("subject")
        if name:
            return f"whatsapp-gruppe-{name}", TITEL_GRUPPE.format(name=name)
        return f"whatsapp-gruppe-unbekannt-{chat_id}", TITEL_GRUPPE_OHNE
    if server == "newsletter":
        name = chat.get("kanal")
        if name:
            return f"whatsapp-kanal-{name}", TITEL_KANAL.format(name=name)
        return f"whatsapp-kanal-unbekannt-{chat_id}", TITEL_SONSTIGES

    name = _name_aus_zuordnung(eintrag)
    if name:
        return f"whatsapp-{name}", TITEL_EINZEL.format(name=name)
    maske = _maske_aus_zuordnung(eintrag)
    if maske:
        return f"whatsapp-unbekannt-{maske}", TITEL_EINZEL.format(name="unbekannt")
    if server in ("broadcast", "bot", "status_me", "temp"):
        return f"whatsapp-sonstiges-{chat_id}", TITEL_SONSTIGES
    return f"whatsapp-unbekannt-{chat_id}", TITEL_EINZEL.format(name="unbekannt")


# ── Zusammenbau ──────────────────────────────────────────────────────────────

FELDER = ("conversation_id", "source", "timestamp", "role", "text", "title", "project")


def kennungen_zuordnen(chats: Dict[int, Dict[str, Any]], zuordnung: Dict[int, Dict[str, Any]],
                       bestehende: Dict[str, Any], verknuepfung: Dict[str, Any],
                       buch: Kennungsbuch) -> Tuple[Dict[int, Tuple[str, str]], Set[int]]:
    """({Chat: (Kennung, Titel)}, offene Chats). Reihenfolge der Belege:

    1. gemerkte WhatsApp-Kennung, 2. deutliche Inhaltsuebereinstimmung,
    3. kurzer Bestand, der vollstaendig nur hier vorkommt und gleich heisst.
    Passt etwas ohne sicheren Beleg, bleibt der Chat offen. Sonst ist er neu und
    bekommt eine unbenutzte Kennung, auch wenn der Name schon vergeben ist.
    """
    ergebnis: Dict[int, Tuple[str, str]] = {}
    offen: Set[int] = set()
    belegt = set(bestehende["alle_kennungen"]) | buch.alle_kennungen()

    def festlegen(cid: int, kennung: str, titel: str) -> None:
        ergebnis[cid] = (kennung, titel)
        belegt.add(kennung)
        buch.merken(chats[cid].get("jids") or [], kennung, titel)

    def titel_von(kennung: str) -> str:
        return bestehende["titel"].get(kennung) or TITEL_EINZEL.format(name="")

    for cid in sorted(chats):
        gemerkt = buch.holen(chats[cid].get("jids") or [])
        if gemerkt:
            festlegen(cid, *gemerkt)
    vergeben = {k for k, _ in ergebnis.values()}
    for b in sorted(verknuepfung["bericht"], key=lambda b: -b["treffer"]):
        if (b["chat"] in chats and b["chat"] not in ergebnis and b["kennung"] not in vergeben
                and not buch.holen(chats[b["chat"]].get("jids") or [])):     # sonst unten, wie gemerkt
            festlegen(b["chat"], b["kennung"], titel_von(b["kennung"]))
            vergeben.add(b["kennung"])
    for cid in sorted(set(chats) - set(ergebnis)):
        if cid in ergebnis or cid in offen:
            continue
        jids = set(chats[cid].get("jids") or [])
        gemerkt = buch.holen(chats[cid].get("jids") or [])     # andere Form derselben Person
        if gemerkt:
            festlegen(cid, *gemerkt)
            continue
        # Nummer- und LID-Chat derselben Person werden nur gemeinsam entschieden
        person = [cid] + [x for x in sorted(chats) if x != cid and x not in ergebnis
                          and jids & set(chats[x].get("jids") or [])]
        basis, titel = basis_kennung(cid, chats[cid], zuordnung.get(cid))
        hinweise = [h for x in person for h in verknuepfung["hinweise"].get(x, [])
                    if h["kennung"] not in vergeben]
        if hinweise:
            h = hinweise[0]
            gleich = re.fullmatch(re.escape(basis) + r"(-\d+)?", h["kennung"]) is not None
            if not (len(hinweise) == 1 and h["allein"] and h["vollstaendig"] and gleich):
                offen.update(person)
                continue
            kennung, titel = h["kennung"], titel_von(h["kennung"])
            vergeben.add(kennung)
        else:
            kennung, nummer = basis, 2
            while kennung in belegt:
                kennung = f"{basis}-{nummer}"
                nummer += 1
        for x in person:
            festlegen(x, kennung, titel)
    # Heutige Namen fuer die Suche. Telefonbuch zuletzt: Es geht dem Anzeigenamen vor.
    for cid in sorted(ergebnis, key=lambda x: (bool((zuordnung.get(x) or {}).get("telefonbuch_namen")), x)):
        chat = chats[cid]
        if chat["server"] in ("s.whatsapp.net", "lid"):
            bekannt = _name_aus_zuordnung(zuordnung.get(cid))
        else:
            bekannt = chat["server"] == "g.us" and chat.get("subject")
        if bekannt:
            buch.heutiger_titel(chat.get("jids") or [], basis_kennung(cid, chat, zuordnung.get(cid))[1])
    return ergebnis, offen


def baue_zeilen(db: sqlite3.Connection, bestehende: Dict[str, Any],
                chats: Dict[int, Dict[str, Any]], zuordnung: Dict[int, Dict[str, Any]],
                zusatz: Dict[str, Any], buch: Optional[Kennungsbuch] = None, bildabgleich=None) -> Dict[str, Any]:
    """Erzeugt die neuen Zeilen und den Zaehlbericht (keine Inhalte)."""
    nachrichten = [
        {"mid": z["mid"], "chat": z["chat"], "von_mir": z["von_mir"],
         "ts": z["ts"], "text": z["text"], "absender": z["absender"]}
        for z in lade_db_nachrichten(db)
    ]
    zahlen: Dict[str, Any] = collections.Counter()
    zahlen["nachrichten_gesamt"] = len(nachrichten)

    # Schluesselindex fuer den Verknuepfungsabgleich
    db_schluessel: Dict[Tuple[str, int], List[int]] = collections.defaultdict(list)
    for n in nachrichten:
        minute = int(n["ts"]) // 60000 if n["ts"] is not None else None
        text = klassifiziere(n, zusatz)[1]      # auch Anhaenge und Anrufe sind Belege
        if minute is not None and text is not None:
            db_schluessel[(_vergleichstext(text), minute)].append(n["chat"])

    verknuepfung = finde_verknuepfungen(bestehende, db_schluessel)

    # Nur Chats mit darstellbaren Nachrichten brauchen eine Kennung
    benutzt = {cid for ids in db_schluessel.values() for cid in ids}
    buch = buch or Kennungsbuch()
    kennungen, offen = kennungen_zuordnen(
        {cid: c for cid, c in chats.items() if cid in benutzt},
        zuordnung, bestehende, verknuepfung, buch,
    )
    zahlen["offene_chats"] = len(offen)
    # Schon doppelt angelegte Gespraeche desselben Chats zaehlen beim Abgleich mit
    vorhanden: Dict[int, Set[Tuple[str, int]]] = {
        cid: set(bestehende["pro_gespraech"].get(k, ())) for cid, (k, _) in kennungen.items()
    }
    for kennung, cid in verknuepfung["verknuepft"].items():
        if cid in vorhanden:
            vorhanden[cid] |= bestehende["pro_gespraech"][kennung]
    ohne_name = ZITAT_ANHANG.strip()
    anhang_minuten = {cid: {m for t, m in paare if t.endswith(ohne_name)} for cid, paare in vorhanden.items()}
    absender = lade_absender(db, chats, zuordnung)
    gruppen = mitglieder_je_gruppe(db, chats, kennungen, lade_jids(db), absender)
    buch.gruppen.update(gruppen)
    zahlen["gruppen"] = len(gruppen)
    zahlen["gruppen_mitglieder"] = sum(len(g["personen"]) for g in gruppen.values())
    zahlen["gruppen_unbekannte"] = sum(g["unbekannt"] for g in gruppen.values())

    # Nachrichten ohne Chat-Eintrag (verwaist) aussortieren
    mit_chat = [n for n in nachrichten if n["chat"] in chats]
    ohne_chat = [n for n in nachrichten if n["chat"] not in chats]
    zahlen["ohne_chat"] = len(ohne_chat)
    zahlen["ohne_chat_chats"] = len({n["chat"] for n in ohne_chat})
    zahlen["chats_mit_nachrichten"] = len({n["chat"] for n in mit_chat})

    neue: List[Dict[str, Any]] = []
    for n in mit_chat:
        kategorie, text = klassifiziere(n, zusatz)
        zahlen[kategorie] += 1
        if text is None:
            continue
        iso = zu_iso_ms(n["ts"])
        if iso is None:
            zahlen["ohne_zeit"] += 1
            continue
        if n["chat"] in offen:
            zahlen["offen"] += 1
            continue
        kennung, titel = kennungen[n["chat"]]
        if bildabgleich is not None:
            bildabgleich.merke(n, kennung, iso, rolle(n, zusatz))
        minute = int(n["ts"]) // 60000
        # Der Dateiname eines Anhangs kommt erst mit dem Laden und geht mit dem Loeschen wieder.
        if ((_vergleichstext(text), minute) in vorhanden[n["chat"]] or kategorie == "anhang" and (
                (ohne_name, minute) in vorhanden[n["chat"]]
                or text == ohne_name and minute in anhang_minuten[n["chat"]])):
            zahlen["duplikat"] += 1
            continue
        wer = rolle(n, zusatz)
        if wer == "kontakt" and chats[n["chat"]]["server"] == "g.us" and n["absender"] in absender:
            text = f"[{absender[n['absender']]}] {text}"
        neue.append({
            "conversation_id": kennung,
            "source": QUELLE,
            "timestamp": iso,
            "role": wer,
            "text": text,
            "title": titel,
            "project": None,
        })

    neue.sort(key=lambda r: (r["timestamp"], r["conversation_id"]))
    zeichen = sum(len(r["text"]) for r in neue)
    zahlen["neue_zeilen"] = len(neue)
    zahlen["neue_zeichen"] = zeichen
    zahlen["tokens_geschaetzt"] = int(zeichen / ZEICHEN_JE_TOKEN)
    zahlen["kosten_index_usd"] = round(zeichen / ZEICHEN_JE_TOKEN / 1e6 * PREIS_JE_MIO_TOKEN, 4)
    return {"zeilen": neue, "zahlen": zahlen, "verknuepfung": verknuepfung,
            "kennungen": kennungen}


# ── Schreiben (anhaengen, mit Sicherung) ─────────────────────────────────────

def schreibe_anhaengen(ziel: str, zeilen: Sequence[Dict[str, Any]],
                       bericht: Dict[str, Any], jetzt: Optional[str] = None) -> str:
    """Sichert die Datei und haengt die neuen Zeilen an (CRLF wie der Vorbestand)."""
    jetzt = jetzt or datetime.datetime.now().strftime("%Y%m%d-%H%M")
    stamm, endung = os.path.splitext(ziel)
    sicherung = f"{stamm}_vor_import_{jetzt}{endung}"
    if not os.path.exists(sicherung):
        shutil.copy2(ziel, sicherung)
    bericht["sicherung"] = sicherung

    vorher = os.path.getsize(ziel)
    with io.open(ziel, "ab") as f:
        for r in zeilen:
            f.write((json.dumps(r, ensure_ascii=False) + "\r\n").encode("utf-8"))
    bericht["datei_mb_vorher"] = round(vorher / 1e6, 1)
    bericht["datei_mb_nachher"] = round(os.path.getsize(ziel) / 1e6, 1)

    # Gegenprobe: Zeilen zaehlen (nicht schaetzen)
    neu_gezaehlt = 0
    gesamt = 0
    with io.open(ziel, encoding="utf-8") as f:
        for line in f:
            gesamt += 1
            if line.strip():
                neu_gezaehlt += 1
    bericht["zeilen_nachher"] = gesamt
    return sicherung


# ── Bericht ──────────────────────────────────────────────────────────────────

def _z(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def bericht_text(ergebnis: Dict[str, Any], bestehende: Dict[str, Any],
                 modus: str, chats: Dict[int, Dict[str, Any]]) -> str:
    z = ergebnis["zahlen"]
    v = ergebnis["verknuepfung"]
    kennungen = ergebnis["kennungen"]
    zeilen: List[str] = []
    zeilen.append(f"=== WhatsApp-Datenbank -> Archiv ({modus}) ===")
    zeilen.append(f"  Chats                     {_z(len(chats))}")
    zeilen.append(f"  davon mit Nachrichten     {_z(z['chats_mit_nachrichten'])}")
    zeilen.append(f"  Nachrichten gesamt        {_z(z['nachrichten_gesamt'])}")
    zeilen.append(f"  ohne Chat-Eintrag         {_z(z['ohne_chat'])} in {_z(z['ohne_chat_chats'])} "
                  f"verwaisten chat_row_ids  (nicht importiert)")
    zeilen.append("")
    zeilen.append("Kategorien:")
    for name, schluessel in (("Text", "text"), ("System mit Text", "system_text"),
                             ("Anhang (Platzhalter)", "anhang"),
                             ("geloescht", "geloescht"), ("Anruf", "anruf"),
                             ("Standort", "standort")):
        zeilen.append(f"  {name:<22} {_z(z[schluessel])}")
    zeilen.append(f"  {'System ohne Text':<22} {_z(z['uebersprungen_system'])}  (uebersprungen)")
    zeilen.append(f"  {'sonstiges ohne Text':<22} {_z(z['uebersprungen_sonstiges'])}  (uebersprungen)")
    zeilen.append("")
    zeilen.append("Abgleich mit dem Archiv:")
    zeilen.append(f"  Archivdatei               {_z(bestehende['zeilen_gesamt'])} Zeilen gesamt")
    zeilen.append(f"  bestehende WhatsApp-Zeilen {_z(sum(len(s) for s in bestehende['pro_gespraech'].values()))}"
                  f" in {_z(len(bestehende['pro_gespraech']))} Gespraechen")
    for b in sorted(v["bericht"], key=lambda b: -b["treffer"]):
        zeilen.append(f"  - chat_row_id {b['chat']}: {_z(b['treffer'])} von {_z(b['zeilen'])} Zeilen "
                      f"(zweitbester {_z(b['zweiter'])})")
    zeilen.append(f"  Duplikate uebersprungen   {_z(z['duplikat'])}")
    zeilen.append(f"  offen (Beleg unsicher)    {_z(z['offen'])} Nachrichten in "
                  f"{_z(z['offene_chats'])} Chats  (nicht importiert)")
    zeilen.append(f"  Gruppen                   {_z(z['gruppen'])} mit {_z(z['gruppen_mitglieder'])} "
                  f"benannten Personen, {_z(z['gruppen_unbekannte'])} Mitglieder ohne Namen")
    zeilen.append("")
    zeilen.append("Neue Zeilen:")
    zeilen.append(f"  Zeilen                    {_z(z['neue_zeilen'])}")
    zeilen.append(f"  Zeichen                   {_z(z['neue_zeichen'])}")
    zeilen.append(f"  Tokens (Schaetzung)       {_z(z['tokens_geschaetzt'])}")
    zeilen.append(f"  Kosten Index (Schaetzung) {z['kosten_index_usd']:.2f} $ "
                  f"({PREIS_JE_MIO_TOKEN} $/1M Token, {ZEICHEN_JE_TOKEN} Zeichen/Token) "
                  f"- nur die neuen Zeilen; ein voller Indexbau rechnet den ganzen Bestand")
    if "sicherung" in z:
        zeilen.append("")
        zeilen.append(f"  Sicherung                 {os.path.basename(z['sicherung'])}")
        zeilen.append(f"  Datei                     {z['datei_mb_vorher']} MB -> {z['datei_mb_nachher']} MB, "
                      f"{_z(z['zeilen_nachher'])} Zeilen")
    return "\n".join(zeilen)


def main(argv: Optional[Sequence[str]] = None) -> int:
    wahl = argparse.ArgumentParser(
        description="Importiert WhatsApp-Nachrichten aus msgstore.db (nur lesend) "
                    "ins Archiv - anhaengend, mit Sicherung.",
    )
    wahl.add_argument("--db", default=STANDARD_DB)
    wahl.add_argument("--ziel", default=STANDARD_ZIEL)
    wahl.add_argument("--zuordnung", default=STANDARD_ZUORDNUNG)
    wahl.add_argument("--schreiben", action="store_true",
                      help="Zeilen wirklich anhaengen (sonst Trockenlauf)")
    wahl.add_argument("--trocken", action="store_true",
                      help="nur rechnen und berichten (Standard ohne --schreiben)")
    args = wahl.parse_args(argv)
    if args.trocken and args.schreiben:
        print("Bitte nur eines von --trocken und --schreiben angeben.")
        return 2

    if not os.path.isfile(args.ziel):
        print(f"Zieldatei nicht gefunden: {args.ziel}")
        return 2

    bestehende = lade_bestehende(args.ziel)
    try:
        con = oeffne_ro(args.db)
    except FileNotFoundError as e:
        print(str(e))
        return 2
    try:
        chats = lade_chats(con)
        zuordnung = lade_zuordnung(args.zuordnung)
        zusatz = lade_zusatz(con)
        buch = Kennungsbuch.laden(standard_pfad(args.ziel))
        ergebnis = baue_zeilen(con, bestehende, chats, zuordnung, zusatz, buch)
    except KennungenKaputt as e:
        print(f"{e}. Nichts geschrieben, sonst wuerden Gespraeche doppelt angelegt.")
        return 2
    finally:
        con.close()

    print(bericht_text(ergebnis, bestehende, "Trockenlauf", chats))

    if not args.schreiben:
        print("\nTrockenlauf - nichts geschrieben. Mit --schreiben anhaengen.")
        return 0

    bericht: Dict[str, Any] = {k: v for k, v in ergebnis["zahlen"].items()}
    buch.speichern()       # vor den Zeilen: Ein Abbruch danach verdoppelt nichts
    schreibe_anhaengen(args.ziel, ergebnis["zeilen"], bericht)
    print()
    print(f"Angehaengt: {_z(bericht['neue_zeilen'])} Zeilen, "
          f"Sicherung {os.path.basename(bericht['sicherung'])}, "
          f"Datei jetzt {_z(bericht['zeilen_nachher'])} Zeilen ({bericht['datei_mb_nachher']} MB).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
