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
