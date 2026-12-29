"""Anlass-Vorschlaege aus WhatsApp-Bildern und Chat-Nachrichten (#635 Schritt 3).

Buendelt WhatsApp-Bilder und -Nachrichten aus demselben Chat und Zeitraum zu
rein lesenden **Anlass-Vorschlaegen** mit Zeitraum (`von`/`bis`), erkannten
Personen, Bildbeschreibungen und lokalen Vorschau-URLs.

Schutzgrenzen (Issue #635):
- **Rein lesend:** oeffnet sowohl den Archiv-Index als auch `life_archive.db`
  ausschliesslich im Lesemodus (`mode=ro`). Bestehende Anlaesse und Tabellen
  werden nie geaendert.
- **Nur Vorschlag:** jeder Eintrag traegt `status="vorschlag"` und
  `bestaetigung_erforderlich=True`; ohne ausdrueckliche Bestaetigung wird
  nichts angelegt.
- **Keine externen Dienste:** kein Netz, kein LLM, keine Bild-Uploads.
"""

from __future__ import annotations

import os
import sqlite3
from datetime import date
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import quote

from app.services.whatsapp_bildindex import (
    _gueltige_fileid,
    bild_meta_aus_archiv,
    bild_quelle_objekt,
)


def _ro_connect(pfad: str | Path) -> sqlite3.Connection:
    """Oeffnet eine lokale SQLite-Datei strikt nur lesend (mode=ro)."""
    uri = "file:" + quote(str(Path(pfad).resolve()), safe="/:\\") + "?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=10.0)
    con.row_factory = sqlite3.Row
    return con


def _tag_aus_zeit(zeit_str: Any) -> Optional[date]:
    """Parst YYYY-MM-DD aus einem Zeitstempel; ungueltiges ergibt None."""
    roh = str(zeit_str or "").strip()[:10]
    if len(roh) != 10:
        return None
    try:
        return date.fromisoformat(roh)
    except ValueError:
        return None


def _titel_vorschlag(chat_titel: str, von: str, bis: str) -> str:
    """Deterministischer Titelvorschlag ohne Sprachmodell."""
    basis = (chat_titel or "WhatsApp-Chat").strip() or "WhatsApp-Chat"
    if von == bis:
        return f"{basis} ({von})"
    return f"{basis} ({von} bis {bis})"


def anlass_vorschlaege_aus_chat(
    db_pfad: Optional[str | Path],
    *,
    life_archive_pfad: Optional[str | Path] = None,
    abstand_tage: int = 1,
    min_bilder: int = 1,
    max_vorschlaege: int = 20,
    chat_filter: Optional[str] = None,
    meta_fn: Optional[Callable[[List[str]], Dict[str, Dict[str, Any]]]] = None,
) -> Dict[str, Any]:
    """Buendelt WhatsApp-Bilder und Chat-Nachrichten zu Anlass-Vorschlaegen.

    Bilder desselben Chats (`conversation_id`), deren Tagesabstand hoechstens
    `abstand_tage` betraegt, bilden ein gemeinsames Buendel. Fuer jedes Buendel
    werden Zeitraum (`von`/`bis`), Nachrichten im selben Zeitraum, erkannte
    Personen (`photo_faces` + `persons`) und Bildbeschreibungen (`photos`)
    zusammengefasst.
    """
    abstand = max(0, min(int(abstand_tage), 14))
    min_b = max(1, min(int(min_bilder), 50))
    limit = max(1, min(int(max_vorschlaege), 100))
    filter_klein = str(chat_filter or "").strip().lower()

    if not db_pfad or not os.path.isfile(str(db_pfad)):
        return {"status": "ohne_daten", "nur_vorschlag": True, "anzahl": 0, "vorschlaege": []}

    try:
        con = _ro_connect(db_pfad)
    except sqlite3.Error:
        return {"status": "fehler", "nur_vorschlag": True, "anzahl": 0, "vorschlaege": []}

    try:
        spalten = {
            row["name"]
            for row in con.execute("PRAGMA table_info(nachrichten)").fetchall()
        }
        if "bild_fileid" not in spalten:
            return {"status": "ohne_daten", "nur_vorschlag": True, "anzahl": 0, "vorschlaege": []}

        bild_zeilen = con.execute(
            """
            SELECT n.id, n.conversation_id, n.timestamp, n.role, n.text,
                   n.bild_fileid, COALESCE(g.title, n.title, n.conversation_id) AS chat_titel
            FROM nachrichten n
            LEFT JOIN gespraeche g ON g.conversation_id = n.conversation_id
            WHERE n.source = 'whatsapp'
              AND n.bild_fileid IS NOT NULL
              AND TRIM(n.bild_fileid) != ''
            ORDER BY n.conversation_id ASC, n.timestamp ASC, n.id ASC
            """
        ).fetchall()

        if not bild_zeilen:
            return {"status": "ohne_daten", "nur_vorschlag": True, "anzahl": 0, "vorschlaege": []}

        # 1) Gueltige Bild-Nachrichten je Chat in Zeitbuendel gruppieren
        buendel: List[Dict[str, Any]] = []
        aktuell: Optional[Dict[str, Any]] = None
        for z in bild_zeilen:
            fid = _gueltige_fileid(z["bild_fileid"])
            tag = _tag_aus_zeit(z["timestamp"])
            if not fid or tag is None:
                continue
            chat_titel = str(z["chat_titel"] or "").strip() or str(z["conversation_id"])
            if filter_klein and filter_klein not in chat_titel.lower() and filter_klein not in str(z["conversation_id"]).lower():
                continue

            if (
                aktuell is not None
                and aktuell["conversation_id"] == z["conversation_id"]
                and (tag - aktuell["bis_date"]).days <= abstand
            ):
                aktuell["bis_date"] = max(aktuell["bis_date"], tag)
                aktuell["bilder_roh"].append((fid, tag.isoformat(), str(z["text"] or "").strip()))
            else:
                if aktuell is not None:
                    buendel.append(aktuell)
                aktuell = {
                    "conversation_id": str(z["conversation_id"]),
                    "chat_titel": chat_titel,
                    "von_date": tag,
                    "bis_date": tag,
                    "bilder_roh": [(fid, tag.isoformat(), str(z["text"] or "").strip())],
                }
        if aktuell is not None:
            buendel.append(aktuell)

        # Nach min_bilder filtern (eindeutige fileids je Buendel)
        gefiltert: List[Dict[str, Any]] = []
        alle_fids: List[str] = []
        for b in buendel:
            gesehen_fids: List[str] = []
            eindeutig = []
            for fid, tag_iso, txt in b["bilder_roh"]:
                if fid not in gesehen_fids:
                    gesehen_fids.append(fid)
                    eindeutig.append((fid, tag_iso, txt))
            if len(eindeutig) < min_b:
                continue
            b["bilder_eindeutig"] = eindeutig
            alle_fids.extend(gesehen_fids)
            gefiltert.append(b)

        if not gefiltert:
            return {"status": "ohne_daten", "nur_vorschlag": True, "anzahl": 0, "vorschlaege": []}

        # 2) Vorhandene Bildbeschreibungen & bestaetigte Personen einmalig lesen
        if meta_fn is not None:
            meta = meta_fn(alle_fids) or {}
        else:
            meta = bild_meta_aus_archiv(alle_fids, db_pfad=life_archive_pfad)

        # 3) Je Buendel Nachrichten im selben Chat & Zeitraum zaehlen (rein lesend)
        vorschlaege: List[Dict[str, Any]] = []
        for b in gefiltert:
            von = b["von_date"].isoformat()
            bis = b["bis_date"].isoformat()
            nachrichten = con.execute(
                """
                SELECT timestamp, role, text
                FROM nachrichten
                WHERE source = 'whatsapp'
                  AND conversation_id = ?
                  AND substr(timestamp, 1, 10) >= ?
                  AND substr(timestamp, 1, 10) <= ?
                ORDER BY timestamp ASC, id ASC
                """,
                (b["conversation_id"], von, bis),
            ).fetchall()

            beispiele: List[str] = []
            for n in nachrichten:
                t = " ".join(str(n["text"] or "").split())
                if t and len(beispiele) < 3:
                    beispiele.append(t[:140])

            bilder_liste: List[Dict[str, Any]] = []
            personen_set: set[str] = set()
            for fid, tag_iso, _txt in b["bilder_eindeutig"]:
                info = meta.get(fid) or {}
                personen = [str(p).strip() for p in (info.get("personen") or []) if str(p).strip()]
                personen_set.update(personen)
                eintrag: Dict[str, Any] = {
                    "bild_fileid": fid,
                    "bild_datum": str(info.get("datum") or tag_iso)[:10],
                    "bild_vorschau_url": f"/api/cloud/thumb?fileid={fid}&groesse=480x480",
                }
                if info.get("beschreibung"):
                    eintrag["bild_beschreibung"] = str(info["beschreibung"]).strip()[:300]
                if personen:
                    eintrag["bild_personen"] = personen
                bilder_liste.append(eintrag)

            vorschlaege.append({
                "vorschlag_id": f"wa-{b['conversation_id']}-{von}-{bis}",
                "status": "vorschlag",
                "bestaetigung_erforderlich": True,
                "titel_vorschlag": _titel_vorschlag(b["chat_titel"], von, bis),
                "chat_kennung": b["conversation_id"],
                "chat_titel": b["chat_titel"],
                "von": von,
                "bis": bis,
                "personen": sorted(personen_set),
                "bilder_anzahl": len(bilder_liste),
                "nachrichten_anzahl": len(nachrichten),
                "beispiel_nachrichten": beispiele,
                "bilder": bilder_liste,
            })

        vorschlaege.sort(
            key=lambda v: (v["bis"], v["bilder_anzahl"], v["chat_kennung"]),
            reverse=True,
        )
        vorschlaege = vorschlaege[:limit]
        return {
            "status": "ok",
            "nur_vorschlag": True,
            "anzahl": len(vorschlaege),
            "vorschlaege": vorschlaege,
        }
    except sqlite3.Error:
        return {"status": "fehler", "nur_vorschlag": True, "anzahl": 0, "vorschlaege": []}
    finally:
        con.close()


def vorschlaege_bild_quellen(vorschlaege: List[Dict[str, Any]], *, max_bilder: int = 6) -> List[Dict[str, Any]]:
    """Extrahiert bis zu `max_bilder` lokale Source-Objekte fuer Chat-Antworten."""
    quellen: List[Dict[str, Any]] = []
    gesehen: set[str] = set()
    for v in vorschlaege or []:
        for b in v.get("bilder") or []:
            q = bild_quelle_objekt(b)
            if q and q["url"] not in gesehen:
                gesehen.add(q["url"])
                quellen.append(q)
                if len(quellen) >= max_bilder:
                    return quellen
    return quellen
