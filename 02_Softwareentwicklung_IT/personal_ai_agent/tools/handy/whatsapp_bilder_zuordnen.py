"""Ordnet hochgeladene WhatsApp-Bilder ihrer Nachricht zu (Issue #635, Schritt 1). Am Handy, ohne Netz.

Liest das Hochlade-Manifest und die Sicherung im Speicher. Je Bild entstehen die genaue Zeit, die Richtung und die
Zeilennummern von Nachricht, Chat und Absender aus der WhatsApp-Datenbank: keine Namen, Rufnummern, Texte oder Dateinamen.
Zugeordnet wird ueber den Dateipfad; nennt die Sicherung eine Pruefsumme, muss sie zum hochgeladenen Bild passen.
Ein weitergeleitetes Bild kann zu mehreren Nachrichten gehoeren, dann stehen alle da.

Ohne ``--schreiben`` ein Probelauf. Ausgabe nur Zahlen.

Exit: 0 = fertig, 1 = Datei nicht lesbar, 2 = Aufruf- oder Schutzfehler, 3 = Voraussetzung fehlt.

Aufruf (am Handy, im Projektordner ``personal_ai_agent``):
    python -B tools/handy/whatsapp_bilder_zuordnen.py
    python -B tools/handy/whatsapp_bilder_zuordnen.py --schreiben
"""
import sys
sys.dont_write_bytecode = True

import base64
import binascii
import json
import os
import sqlite3
from typing import Any, Dict, List, Optional, Tuple

HIER = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.join(os.path.dirname(os.path.dirname(HIER)), "backend")
for ordner in (BACKEND, HIER):
    if ordner not in sys.path:
        sys.path.insert(0, ordner)

import whatsapp_bilder_gemeinsam as gemeinsam  # noqa: E402
import whatsapp_bilder_hochladen as hochladen  # noqa: E402
import whatsapp_sicherung_lesen as lesen  # noqa: E402

sicherung = lesen.sicherung
Abbruch = lesen.Abbruch

STANDARD_ZIEL = "~/foto_sortierung/whatsapp_bilder_zuordnung.json"
BILDORDNER = "whatsapp images/"
M_MANIFEST = "Hochlade-Manifest fehlt, ist leer oder nicht lesbar"
M_REPO = "Zieldatei liegt im Projektordner - nichts geschrieben"
M_SCHEMA = "Sicherung hat einen unbekannten Aufbau"
M_ABLAGE = "Zuordnung konnte nicht gespeichert werden"


def hochgeladene(zeilen: List[Dict[str, Any]]) -> List[Tuple[str, str, int]]:
    """``(empfangen|gesendet/Name, sha256, fileid)`` aller sicher hochgeladenen Bilder."""
    return [(pfad, sha.lower(), v.fileid)
            for (pfad, sha), versuche in hochladen.versuche_aufbauen(zeilen).items() for v in versuche
            if v.zustand == hochladen.ZUSTAND_HOCHGELADEN and v.notiz is None and v.fileid is not None]


def _pruefsumme(wert: Any) -> Optional[str]:
    """Die Sicherung fuehrt sha256 als Base64; Unbekanntes zaehlt als fehlend."""
    try:
        roh = base64.b64decode(wert, validate=True)
    except (TypeError, ValueError, binascii.Error):
        return None
    return roh.hex() if len(roh) == 32 else None


def nachrichten_je_bild(con: sqlite3.Connection) -> Dict[str, List[Dict[str, Any]]]:
    """Je Bild, benannt wie im Manifest (``empfangen/Name`` oder ``gesendet/Name``), die Nachrichten damit."""
    spalten = {z[1] for z in con.execute("PRAGMA table_info(message_media)")}
    summe = "mm.file_hash" if "file_hash" in spalten else "NULL"
    je_bild: Dict[str, List[Dict[str, Any]]] = {}
    for pfad, pruefsumme, mid, chat, von_mir, ts, absender in con.execute(
            f"SELECT mm.file_path, {summe}, m._id, m.chat_row_id, m.from_me, m.timestamp, m.sender_jid_row_id "
            "FROM message_media mm JOIN message m ON m._id = mm.message_row_id "
            "WHERE mm.file_path IS NOT NULL ORDER BY m._id"):
        pfad = str(pfad).replace("\\", "/")
        stelle = pfad.casefold().rfind(BILDORDNER)
        if stelle < 0 or not ts:
            continue
        unterordner, _, name = pfad[stelle + len(BILDORDNER):].rpartition("/")
        art = {"": "empfangen", gemeinsam.GESENDET_ORDNER: "gesendet"}.get(unterordner)
        if art is None or not name:              # andere Unterordner laedt das Hochladen nicht hoch
            continue
        je_bild.setdefault(f"{art}/{name}", []).append({
            "sha256": _pruefsumme(pruefsumme), "nachricht": mid, "chat": chat, "zeit_ms": ts, "gesendet": bool(von_mir),
            "absender": absender if absender and absender > 0 and not von_mir else None})
    return je_bild


def zuordnen(bilder: List[Tuple[str, str, int]], je_bild: Dict[str, List[Dict[str, Any]]]) -> Tuple[Dict[str, Any], Dict[str, int]]:
    """Zuordnung je fileid und die Zahlen dazu."""
    ergebnis: Dict[str, Any] = {}
    zahlen = {"belegt": 0, "nur_pfad": 0, "mehrfach": 0, "ohne_nachricht": 0, "widerspruch": 0}
    for pfad, sha, fileid in bilder:
        treffer = je_bild.get(pfad, [])
        passend = [t for t in treffer if t["sha256"] in (None, sha)]
        if not passend:
            zahlen["widerspruch" if treffer else "ohne_nachricht"] += 1
            continue
        belegt = [t for t in passend if t["sha256"]]
        passend = belegt or passend              # belegte Treffer verdraengen blosse Namensgleichheit
        zahlen["belegt" if belegt else "nur_pfad"] += 1
        zahlen["mehrfach"] += len(passend) > 1
        ergebnis[str(fileid)] = {"belegt": bool(belegt), "nachrichten": [
            {k: w for k, w in t.items() if k != "sha256"} for t in passend]}
    return ergebnis, zahlen


def _ablegen(ziel: str, zuordnung: Dict[str, Any]) -> None:
    neu = ziel + ".neu"
    try:
        with open(os.open(neu, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump({"version": 1, "bilder": zuordnung}, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(neu, ziel)
    except OSError:
        raise Abbruch(sicherung.EXIT_FEHLER, M_ABLAGE) from None


def _lauf(args: Any) -> int:
    from scripts import archiv_nachpflege as pflege

    ziel = os.path.realpath(os.path.expanduser(args.ziel))
    if pflege.ist_im_repo(ziel):
        raise Abbruch(sicherung.EXIT_AUFRUF, M_REPO)
    try:
        bilder = hochgeladene(hochladen.manifest_streng_lesen(os.path.expanduser(args.manifest)).zeilen)
    except gemeinsam.Voraussetzung:
        bilder = []
    if not bilder:
        raise Abbruch(sicherung.EXIT_VORAUSSETZUNG, M_MANIFEST)
    roh, st, *_ = lesen.hauptsicherung(args)
    with lesen.datenbank(roh) as con:
        del roh
        try:
            je_bild = nachrichten_je_bild(con)
        except sqlite3.Error:
            raise Abbruch(sicherung.EXIT_FEHLER, M_SCHEMA) from None
    zuordnung, z = zuordnen(bilder, je_bild)
    if args.schreiben and zuordnung:
        _ablegen(ziel, zuordnung)
    print(f"Sicherung: vor {lesen._stunden(st.st_mtime)}")
    print(f"Hochgeladene Bilder: {len(bilder)}, zugeordnet: {len(zuordnung)}")
    print(f"davon mit Pruefsumme belegt: {z['belegt']}, nur ueber den Dateipfad: {z['nur_pfad']}")
    print(f"in mehreren Nachrichten: {z['mehrfach']}")
    print(f"ohne Nachricht in der Sicherung: {z['ohne_nachricht']}, Pruefsumme passt nicht: {z['widerspruch']}")
    print("gespeichert" if args.schreiben and zuordnung else "nichts gespeichert" if args.schreiben else
          "Probelauf, nichts gespeichert. Speichern mit --schreiben")
    return sicherung.EXIT_OK


def _argumente(argv: Optional[List[str]]) -> Any:
    p = sicherung.LeiserParser(description="Hochgeladene WhatsApp-Bilder ihrer Nachricht zuordnen.")
    p.add_argument("--schreiben", action="store_true", help="Zuordnung speichern (sonst Probelauf)")
    p.add_argument("--manifest", default=hochladen.STANDARD_MANIFEST, help="Hochlade-Manifest")
    p.add_argument("--ziel", default=STANDARD_ZIEL, help="Zieldatei der Zuordnung")
    return lesen.gemeinsame_argumente(p).parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    return lesen.geschuetzt(_argumente, _lauf, argv)


if __name__ == "__main__":
    raise SystemExit(main())
