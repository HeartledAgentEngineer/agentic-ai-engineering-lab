"""Umkehrindex für die belegten Bildzuordnungen aus #635."""
from collections import defaultdict


def bildindex(zuordnung: dict, *, konflikte=False) -> dict:
    """Nur eindeutige Verweise. Ein Bild darf in mehreren Nachrichten stehen."""
    kandidaten = defaultdict(set)
    for datei, eintrag in zuordnung.items():
        if not isinstance(datei, str) or not datei.isascii() or not datei.isdecimal() or len(datei) > 19:
            continue
        if not int(datei) or not isinstance(eintrag, dict) or eintrag.get("belegt") is not True:
            continue
        nachrichten = eintrag.get("nachrichten")
        if not isinstance(nachrichten, list):
            continue
        for n in nachrichten:
            if not isinstance(n, dict):
                continue
            ids = (n.get("chat"), n.get("nachricht"), n.get("zeit_ms"))
            if not all(type(wert) is int and wert > 0 for wert in ids):
                continue
            if type(n.get("gesendet")) is bool:
                kandidaten[(*ids, n["gesendet"])].add(int(datei))
    return {key: next(iter(ids)) if len(ids) == 1 else None
            for key, ids in kandidaten.items() if konflikte or len(ids) == 1}

def laden(pfad):
    import json
    from pathlib import Path
    if not pfad:
        return {}
    try:
        daten = json.loads(Path(pfad).expanduser().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if isinstance(daten, dict) and daten.get("version") == 1 and isinstance(daten.get("bilder"), dict):
        return bildindex(daten["bilder"], konflikte=True)
    return {}


class Abgleich:
    """Nur beidseitig eindeutige Treffer im selben Gespräch und zur selben Millisekunde."""

    def __init__(self, bilder):
        self.bilder = bilder
        self.kandidaten = {}
        self.zeiten = {key[2] for key in bilder}

    def merke(self, n, kennung, iso, rolle):
        if n["ts"] not in self.zeiten:
            return
        ziel = kennung, iso, rolle
        quelle = n["chat"], n["mid"], n["ts"], bool(n["von_mir"])
        self.kandidaten[ziel] = None if ziel in self.kandidaten else self.bilder.get(quelle)

    def speichern(self, db):
        if not self.bilder:
            return
        db.execute("""CREATE TABLE IF NOT EXISTS whatsapp_bilder (
            ordinal INTEGER PRIMARY KEY, gespraech TEXT, zeit TEXT, rolle TEXT, fileid TEXT)""")
        db.execute("CREATE INDEX IF NOT EXISTS wa_bild_zeit ON whatsapp_bilder(gespraech, zeit, rolle)")
        # Nur neu abgeglichene Stellen anfassen, ältere Chatbestände bleiben erhalten.
        db.executemany("UPDATE whatsapp_bilder SET fileid=NULL WHERE gespraech=? AND zeit=? AND rolle=?",
                       self.kandidaten.keys())
        werte = {}
        for nr, cid, zeit, rolle in db.execute(
                "SELECT id, conversation_id, timestamp, role FROM nachrichten WHERE source='whatsapp'"):
            key = cid, zeit, rolle
            if key in self.kandidaten:
                werte[key] = None if key in werte else nr
        db.executemany("INSERT OR REPLACE INTO whatsapp_bilder VALUES (?,?,?,?,?)",
                       [(nr, *key, str(self.kandidaten[key])) for key, nr in werte.items()
                        if nr is not None and self.kandidaten[key] is not None])


def referenzen(db, zeilen):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='whatsapp_bilder'").fetchone():
        return {}
    ergebnis = {}
    for z in zeilen:
        if z["source"] != "whatsapp":
            continue
        treffer = db.execute(
            "SELECT fileid FROM whatsapp_bilder WHERE ordinal=? AND gespraech=? AND zeit=? AND rolle=?",
            (z["id"], z["conversation_id"], z["timestamp"], z["role"])).fetchone()
        if treffer and treffer[0]:
            ergebnis[z["id"]] = {"bild_fileid": treffer[0]}
    return ergebnis


def _gueltige_fileid(wert) -> str:
    text = str(wert or "").strip()
    if text.isascii() and text.isdecimal() and 1 <= len(text) <= 19 and int(text) > 0:
        return text
    return ""


def bild_meta_aus_archiv(fileids, *, db_pfad=None) -> dict:
    """Liest vorhandene Bildbeschreibung und erkannte Personen aus `life_archive.db` (rein lesend)."""
    import os
    import sqlite3
    from pathlib import Path

    sauber = sorted({fid for f in (fileids or []) if (fid := _gueltige_fileid(f))})
    if not sauber:
        return {}

    pfad_roh = db_pfad or os.environ.get("LIFE_ARCHIVE_DB_PFAD") or str(
        Path.home() / "foto_sortierung" / "life_archive.db"
    )
    pfad = Path(pfad_roh).expanduser()
    if not pfad.is_file():
        return {}

    platzhalter = ",".join("?" for _ in sauber)
    ids_int = [int(f) for f in sauber]
    ergebnis = {}
    try:
        con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        try:
            for r in con.execute(
                f"SELECT fileid, beschreibung_reich, beschreibung, aufnahme_zeit, jahr, monat, tag "
                f"FROM photos WHERE fileid IN ({platzhalter})",
                ids_int,
            ):
                fid = str(r["fileid"])
                beschr = str(r["beschreibung_reich"] or r["beschreibung"] or "").strip()
                datum = str(r["aufnahme_zeit"] or "")[:10]
                if not datum and r["jahr"]:
                    datum = f"{int(r['jahr']):04d}" + (
                        f"-{int(r['monat']):02d}" if r["monat"] else ""
                    ) + (f"-{int(r['tag']):02d}" if r["monat"] and r["tag"] else "")
                ergebnis[fid] = {"beschreibung": beschr[:300], "datum": datum, "personen": []}

            for r in con.execute(
                f"SELECT pf.photo_fileid AS fid, p.name AS name "
                f"FROM photo_faces pf JOIN persons p ON p.kennung = pf.person_kennung "
                f"WHERE pf.photo_fileid IN ({platzhalter}) AND p.name IS NOT NULL AND trim(p.name) != ''",
                ids_int,
            ):
                fid = str(r["fid"])
                eintrag = ergebnis.setdefault(fid, {"beschreibung": "", "datum": "", "personen": []})
                name = str(r["name"]).strip()
                if name and name not in eintrag["personen"]:
                    eintrag["personen"].append(name)
        finally:
            con.close()
    except (sqlite3.Error, OSError):
        return {}

    for eintrag in ergebnis.values():
        eintrag["personen"].sort()
    return ergebnis


def bild_anreichern(eintraege, *, meta_fn=None) -> list:
    """Ergaenzt Nachrichten mit `bild_fileid` um lokale Vorschau-URL, Beschreibung und Personen."""
    liste = [dict(e) for e in (eintraege or [])]
    fileids = [fid for e in liste if (fid := _gueltige_fileid(e.get("bild_fileid")))]
    if not fileids:
        return liste
    meta = (meta_fn or bild_meta_aus_archiv)(fileids) or {}
    for e in liste:
        fid = _gueltige_fileid(e.get("bild_fileid"))
        if not fid:
            continue
        e["bild_vorschau_url"] = f"/api/cloud/thumb?fileid={fid}&groesse=480x480"
        info = meta.get(fid) or {}
        if info.get("beschreibung"):
            e["bild_beschreibung"] = str(info["beschreibung"]).strip()[:300]
        if info.get("personen"):
            e["bild_personen"] = [str(p).strip() for p in info["personen"] if str(p).strip()]
        if info.get("datum") and not e.get("bild_datum"):
            e["bild_datum"] = str(info["datum"])[:10]
    return liste


def bild_hinweis_text(eintrag: dict) -> str:
    """Formatiert den lesbaren Bildhinweis fuer Archivsuche und Weiterlesen (#635 Schritt 2b)."""
    if not isinstance(eintrag, dict) or not _gueltige_fileid(eintrag.get("bild_fileid")):
        return ""
    tag = str(eintrag.get("bild_datum") or eintrag.get("tag") or str(eintrag.get("timestamp") or "")[:10]).strip()
    kopf = f"Bild vom {tag}" if tag else "Bild"
    beschr = str(eintrag.get("bild_beschreibung") or "").strip()
    personen = [str(p).strip() for p in (eintrag.get("bild_personen") or []) if str(p).strip()]
    teile = [kopf]
    if beschr:
        teile.append(beschr)
    text = " — ".join(teile)
    if personen:
        text += f" (Personen: {', '.join(personen)})"
    return text


def bild_quelle_objekt(eintrag: dict) -> dict | None:
    """Baut ein Source-kompatibles Quellen-Objekt fuer Chat-Antworten (#635 Schritt 2b)."""
    if not isinstance(eintrag, dict):
        return None
    fid = _gueltige_fileid(eintrag.get("bild_fileid"))
    if not fid:
        return None
    url = str(eintrag.get("bild_vorschau_url") or f"/api/cloud/thumb?fileid={fid}&groesse=480x480").strip()
    if not url.startswith("/api/cloud/thumb?fileid="):
        return None
    tag = str(eintrag.get("bild_datum") or eintrag.get("tag") or str(eintrag.get("timestamp") or "")[:10]).strip()
    quelle = {
        "url": url,
        "title": bild_hinweis_text(eintrag) or (f"Bild vom {tag}" if tag else "Bild aus Chat"),
        "bild_fileid": fid,
        "bild_vorschau_url": url,
    }
    if eintrag.get("bild_beschreibung"):
        quelle["bild_beschreibung"] = str(eintrag["bild_beschreibung"]).strip()[:300]
    if eintrag.get("bild_personen"):
        quelle["bild_personen"] = [str(p).strip() for p in eintrag["bild_personen"] if str(p).strip()]
    if tag:
        quelle["bild_datum"] = tag[:10]
    return quelle
