"""WhatsApp-Sicherung am Handy entschluesseln und nur zaehlen (Issue #519, Stufe 6).

Liest ``msgstore.db.crypt15`` (Ende-zu-Ende-Sicherung mit 64-stelligem Schluessel) komplett im
Arbeitsspeicher und gibt nur Zahlen und Alter aus: kein Name, keine Nummer, kein Text, kein Pfad.
Importiert nichts, sendet nichts und schreibt nichts; einzige Ausnahme ist die Schluesseldatei
bei ``--schluessel-ablegen``.

Format (eigener Leser, kein Fremdcode; Quelle: Formatbeschreibung im Projekt wa-crypt-tools):
    Laenge des Kopfs (Varint oder Byte + 01) | Kopf (Protobuf, Feld 3.1 = 16 Byte IV) | AES-256-GCM-Daten |
    16 Byte Echtheitsmarke | 16 Byte MD5 (fehlt bei mehrteiligen Sicherungen)
Der Inhalt wird erst benutzt, wenn die Echtheitsmarke stimmt. Danach zlib-Strom mit einer
SQLite-Datenbank; ein ZIP (mehrteilige Sicherung) wird erkannt, aber nicht gezaehlt.

Exit: 0 = gezaehlt, 1 = Datei nicht lesbar, 2 = Aufruf- oder Schutzfehler, 3 = Voraussetzung fehlt.

Aufruf (am Handy, im Projektordner ``personal_ai_agent``):
    python -B tools/handy/whatsapp_sicherung_lesen.py --schluessel-ablegen   # einmalig
    python -B tools/handy/whatsapp_sicherung_lesen.py
"""
import sys
sys.dont_write_bytecode = True

import datetime
import getpass
import hashlib
import io
import os
import re
import sqlite3
import time
import warnings
import zipfile
import zlib
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

HIER = os.path.dirname(os.path.abspath(__file__))
if HIER not in sys.path:
    sys.path.insert(0, HIER)

import whatsapp_schluessel_eingabe as eingabe_hilfe  # noqa: E402
import whatsapp_sicherung_pruefen as sicherung  # noqa: E402

Abbruch = sicherung.Abbruch
MIB = sicherung.MIB
MAX_KLARTEXT_MIB = 2048
MAX_KOPF = 64 * 1024
MAX_SEKUNDEN = 300
KENNUNG_SQLITE = b"SQLite format 3\x00"
KENNUNG_ZIP = b"PK\x03\x04"

M_BIBLIOTHEK = "Bibliothek cryptography fehlt - in Termux: pkg install python-cryptography"
M_FORMAT = "Aufbau der Sicherung unbekannt - nichts gelesen"
M_ECHTHEIT = "Schluessel passt nicht oder die Sicherung ist beschaedigt - nichts gelesen"
M_INHALT = "Inhalt der Sicherung unbekannt oder unvollstaendig"
M_ZU_GROSS = "Inhalt ist entpackt groesser als die Grenze (--max-klartext-mib)"
M_SCHEMA = "Datenbank in der Sicherung ist nicht lesbar"
M_MEHRTEILIG = "Sicherung ist mehrteilig (ZIP) - Zaehlen wird noch nicht unterstuetzt"
M_GEAENDERT = "WhatsApp hat die Sicherung gerade geaendert - spaeter erneut versuchen"
M_SPEICHER = "Arbeitsspeicher reicht nicht"
M_EINGABE = "Eingabe hat nicht die Form 64 Zeichen aus 0-9 und a-f - nichts gespeichert"
M_SCHL_SCHON_DA = "Schluesseldatei ist schon vorhanden - nichts geaendert"
M_ABLAGE = "Schluesseldatei konnte nicht angelegt werden"


# ── Lesen mit Schutz ────────────────────────────────────────────────────────

def _fstat_schluessel(fd: int) -> Any:
    return os.fstat(fd)


def _marke(st: Any) -> Tuple[int, int]:
    return st.st_size, st.st_mtime_ns


def _oeffnen(pfad: str) -> int:
    return os.open(pfad, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0))


def _wurzelschluessel(pfad: str) -> bytes:
    """Schluessel aus der geschuetzten Datei; Schutz am geoeffneten Zugriff noch einmal geprueft."""
    stand = sicherung._schluessel_pruefen(pfad)
    for schlecht, meldung in ((not stand["vorhanden"], sicherung.M_SCHL_FEHLT),
                              (not stand["schutz"], sicherung.M_SCHL_SCHUTZ),
                              (stand["lesefehler"], sicherung.M_SCHL_LESEN),
                              (not stand["form"], sicherung.M_SCHL_FORM)):
        if schlecht:
            raise Abbruch(sicherung.EXIT_VORAUSSETZUNG, meldung)
    try:
        with os.fdopen(_oeffnen(pfad), "rb") as datei:
            st = _fstat_schluessel(datei.fileno())
            daten = datei.read(70)
    except OSError:
        raise Abbruch(sicherung.EXIT_VORAUSSETZUNG, sicherung.M_SCHL_LESEN) from None
    if not (sicherung.stat_modul.S_ISREG(st.st_mode) and st.st_nlink == 1
            and st.st_uid == sicherung._aktueller_nutzer()
            and sicherung.stat_modul.S_IMODE(st.st_mode) == 0o600):
        raise Abbruch(sicherung.EXIT_VORAUSSETZUNG, sicherung.M_SCHL_SCHUTZ)
    if not sicherung._FORM.fullmatch(daten):
        raise Abbruch(sicherung.EXIT_VORAUSSETZUNG, sicherung.M_SCHL_FORM)
    return bytes.fromhex(daten.decode("ascii").strip())


def _datei_lesen(pfad: str, max_mib: int) -> bytes:
    try:
        with os.fdopen(_oeffnen(pfad), "rb") as datei:
            vorher = os.fstat(datei.fileno())
            if not sicherung.stat_modul.S_ISREG(vorher.st_mode):
                raise Abbruch(sicherung.EXIT_VORAUSSETZUNG, sicherung.M_KEINE)
            if vorher.st_size > max_mib * MIB:
                raise Abbruch(sicherung.EXIT_VORAUSSETZUNG, sicherung.M_GROESSE)
            daten = datei.read(vorher.st_size + 1)
            nachher = os.fstat(datei.fileno())
    except OSError:
        raise Abbruch(sicherung.EXIT_VORAUSSETZUNG, sicherung.M_KEIN_ZUGRIFF) from None
    if _marke(vorher) != _marke(nachher) or len(daten) != vorher.st_size:
        raise Abbruch(sicherung.EXIT_VORAUSSETZUNG, M_GEAENDERT)
    return daten


# ── Kopf und Entschluesselung ───────────────────────────────────────────────

def _varint(daten: bytes, stelle: int) -> Tuple[int, int]:
    wert = 0
    for schritt in range(10):
        byte = daten[stelle + schritt]            # IndexError: Datei zu kurz
        wert |= (byte & 127) << (7 * schritt)
        if byte < 128:
            return wert, stelle + schritt + 1
    raise ValueError("Varint")


def _bytefelder(daten: bytes) -> Dict[int, bytes]:
    """Alle Felder mit Laenge (Typ 2) einer Protobuf-Nachricht; andere Typen werden uebersprungen."""
    felder: Dict[int, bytes] = {}
    stelle = 0
    while stelle < len(daten):
        kopf, stelle = _varint(daten, stelle)
        art = kopf & 7
        if kopf >> 3 == 0:
            raise ValueError("Feldnummer")
        if art == 0:
            _, stelle = _varint(daten, stelle)
            continue
        if art == 2:
            laenge, stelle = _varint(daten, stelle)
        elif art in (1, 5):
            laenge = 8 if art == 1 else 4
        else:
            raise ValueError("Feldart")
        if stelle + laenge > len(daten):
            raise ValueError("Laenge")
        if art == 2:
            felder[kopf >> 3] = daten[stelle:stelle + laenge]
        stelle += laenge
    return felder


def _kopf_lesen(daten: bytes) -> Tuple[bytes, int]:
    """``(IV, Beginn der verschluesselten Daten)``; bei allem Unbekannten Abbruch.

    Beschreibungen widersprechen sich beim Anfang: Laenge als Varint, oder ein Laengenbyte mit
    zusaetzlichem ``01``, das nicht mitzaehlt. Ein Kopf kann nie mit ``01`` beginnen (Feldnummer 0),
    deshalb sind beide unterscheidbar. Eine Fehldeutung faellt spaetestens bei GCM auf.
    """
    for zusatzbyte in (False, True):
        try:
            laenge, anfang = (daten[0], 2) if zusatzbyte else _varint(daten, 0)
            if zusatzbyte and daten[1] != 1:
                continue
            ende = anfang + laenge
            if not 0 < laenge <= MAX_KOPF or ende + 16 >= len(daten):
                continue
            iv = _bytefelder(_bytefelder(daten[anfang:ende])[3])[1]
            if len(iv) == 16:
                return iv, ende
        except (ValueError, KeyError, IndexError):
            continue
    raise Abbruch(sicherung.EXIT_FEHLER, M_FORMAT)


def _dateischluessel(wurzel: bytes) -> bytes:
    from cryptography.hazmat.primitives.hashes import SHA256
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    return HKDF(algorithm=SHA256(), length=32, salt=bytes(32), info=b"backup encryption").derive(wurzel)


def _entschluesseln(daten: bytes, wurzel: bytes) -> bytes:
    """Klartext, aber nur nach bestandener Echtheitspruefung."""
    try:
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError:
        raise Abbruch(sicherung.EXIT_VORAUSSETZUNG, M_BIBLIOTHEK) from None
    iv, anfang = _kopf_lesen(daten)
    sicht = memoryview(daten)
    # Die MD5 entscheidet nur, wo die Daten enden; ueber die Echtheit entscheidet allein GCM.
    ende = len(daten)
    if hashlib.md5(sicht[:-16], usedforsecurity=False).digest() == daten[-16:]:
        ende -= 16
    if ende - anfang <= 16:
        raise Abbruch(sicherung.EXIT_FEHLER, M_FORMAT)
    try:
        return AESGCM(_dateischluessel(wurzel)).decrypt(iv, sicht[anfang:ende], None)
    except InvalidTag:
        raise Abbruch(sicherung.EXIT_FEHLER, M_ECHTHEIT) from None


def _entpacken(klartext: bytes, max_mib: int) -> bytes:
    """Rohinhalt (SQLite oder ZIP), mit Obergrenze beim Entpacken."""
    if klartext.startswith((KENNUNG_SQLITE, KENNUNG_ZIP)):
        return klartext
    grenze = max_mib * MIB
    entpacker = zlib.decompressobj()
    puffer = bytearray()
    daten = klartext
    try:
        while not entpacker.eof:
            teil = entpacker.decompress(daten, 16 * MIB)
            daten = entpacker.unconsumed_tail
            puffer += teil
            if len(puffer) > grenze:
                raise Abbruch(sicherung.EXIT_FEHLER, M_ZU_GROSS)
            if not teil and not daten:
                break
    except zlib.error:
        raise Abbruch(sicherung.EXIT_FEHLER, M_INHALT) from None
    if not entpacker.eof or not puffer.startswith((KENNUNG_SQLITE, KENNUNG_ZIP)):
        raise Abbruch(sicherung.EXIT_FEHLER, M_INHALT)
    return puffer


# ── Zaehlen ─────────────────────────────────────────────────────────────────

@contextmanager
def datenbank(roh: bytes) -> Any:
    """Die Datenbank im Speicher, geprueft und nur lesend; keine Zwischendateien."""
    if bytes(roh[18:20]) == b"\x02\x02":          # WAL-Kennung: im Speicher sonst nicht zu oeffnen
        roh = bytearray(roh)
        roh[18:20] = b"\x01\x01"
    schluss = time.monotonic() + MAX_SEKUNDEN
    with closing(sqlite3.connect(":memory:")) as con:
        try:
            con.deserialize(roh)
            del roh                               # SQLite hat eine eigene Kopie
            con.execute("PRAGMA trusted_schema=OFF")
            con.execute("PRAGMA query_only=ON")
            sicherung._speicherbetrieb_erzwingen(con)
            con.set_progress_handler(lambda: time.monotonic() > schluss, 100000)
            if con.execute("PRAGMA quick_check(1)").fetchone()[0] != "ok":
                raise Abbruch(sicherung.EXIT_FEHLER, M_SCHEMA)
        except (sqlite3.Error, OverflowError):
            raise Abbruch(sicherung.EXIT_FEHLER, M_SCHEMA) from None
        yield con


def _zaehlen(roh: bytes, nach_tag: Optional[datetime.date]) -> Dict[str, Any]:
    with datenbank(roh) as con:
        try:
            gesamt, mit_text, neueste = con.execute(
                "SELECT count(*), coalesce(sum(text_data IS NOT NULL AND text_data != ''), 0), "
                "max(timestamp) FROM message").fetchone()
            neu = None
            if nach_tag is not None:
                ab = datetime.datetime.combine(nach_tag + datetime.timedelta(days=1), datetime.time())
                neu = con.execute("SELECT count(*) FROM message WHERE timestamp >= ?",
                                  (int(ab.timestamp() * 1000),)).fetchone()[0]
        except (sqlite3.Error, OverflowError):
            raise Abbruch(sicherung.EXIT_FEHLER, M_SCHEMA) from None
    return {"gesamt": int(gesamt), "mit_text": int(mit_text), "neueste": neueste, "neu": neu}


def _index_tag(pfad: Optional[str]) -> Optional[datetime.date]:
    """Letzter Tag mit WhatsApp-Nachrichten im Suchindex des Agenten; ``None`` = unbekannt."""
    try:
        if pfad is None:
            import whatsapp_bestand
            pfad = whatsapp_bestand._genutzter_index()
        if not pfad or not os.path.isfile(pfad):
            return None
        with closing(sqlite3.connect(Path(pfad).resolve().as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
            ende = db.execute("SELECT max(ende) FROM chunks WHERE source = 'whatsapp'").fetchone()[0]
        return datetime.date.fromisoformat(str(ende)[:10])
    except (sqlite3.Error, ValueError, OSError):
        return None


def _zip_teile(roh: bytes) -> Tuple[int, int]:
    """``(Teile, davon SQLite-Datenbanken)``; von jedem Teil werden nur 16 Byte gelesen."""
    teile = datenbanken = 0
    with zipfile.ZipFile(io.BytesIO(roh)) as archiv:
        for info in archiv.infolist():
            teile += 1
            with archiv.open(info) as datei:
                datenbanken += datei.read(16) == KENNUNG_SQLITE
    return teile, datenbanken


def _zusatz_zeilen(ordner: str, namen: List[str], wurzel: bytes, args: Any) -> List[str]:
    """Zusatzdateien (``msgstore-increment…``): Anzahl, Alter und Art des Inhalts."""
    zusatz = sorted(n for n in namen if n.startswith("msgstore-increment") and n.endswith(".crypt15"))
    if not zusatz:
        return ["Zusatzdateien: 0"]
    staende = [st for st in (sicherung._sicherung_info(os.path.join(ordner, n)) for n in zusatz) if st]
    alter = f"{_stunden(max(st.st_mtime for st in staende))}" if staende else "unbekannt"
    db = zips = kaputt = teile = teil_db = 0
    for name in zusatz:
        try:
            roh = _entpacken(_entschluesseln(_datei_lesen(os.path.join(ordner, name), args.max_mib),
                                             wurzel), args.max_klartext_mib)
            if roh.startswith(KENNUNG_ZIP):
                anzahl, davon = _zip_teile(roh)
                zips, teile, teil_db = zips + 1, teile + anzahl, teil_db + davon
            else:
                db += 1
        except (Abbruch, zipfile.BadZipFile, zlib.error, RuntimeError, NotImplementedError, EOFError):
            kaputt += 1
    zeilen = [f"Zusatzdateien: {len(zusatz)}, neueste vor {alter}",
              f"Zusatzdateien nach Inhalt: Datenbank {db}, ZIP {zips}, nicht lesbar {kaputt}"]
    if zips:
        zeilen.append(f"in den ZIP-Dateien: {teile} Teile, davon Datenbanken {teil_db}")
    return zeilen + ["Nachrichten aus Zusatzdateien sind noch nicht mitgezaehlt"]


def _stunden(zeitpunkt: float) -> str:
    return f"{max(0.0, (time.time() - zeitpunkt) / 3600):.1f} Stunden"


def hauptsicherung(args: Any) -> Tuple[bytes, Any, str, List[str], bytes]:
    """``(Datenbank, Dateistand, Ordner, Dateinamen, Wurzelschluessel)``, echt und entpackt."""
    if tuple(sicherung._python_version()) < (3, 11):
        raise Abbruch(sicherung.EXIT_VORAUSSETZUNG, sicherung.M_PYTHON)
    ordner = os.path.expanduser(args.datenbank_ordner)
    namen = sicherung._ordner_lesen(ordner)
    if namen is None:
        raise Abbruch(sicherung.EXIT_VORAUSSETZUNG, sicherung.M_KEIN_ZUGRIFF)
    haupt = os.path.join(ordner, sicherung.SICHERUNG_NAME)
    st = sicherung._sicherung_info(haupt)
    if st is None:
        nur_alt = any(n.startswith("msgstore") and n.endswith(".crypt14") for n in namen)
        raise Abbruch(sicherung.EXIT_VORAUSSETZUNG,
                      sicherung.M_NUR_CRYPT14 if nur_alt else sicherung.M_KEINE)
    wurzel = _wurzelschluessel(os.path.expanduser(args.schluessel))
    roh = _entpacken(_entschluesseln(_datei_lesen(haupt, args.max_mib), wurzel), args.max_klartext_mib)
    if roh.startswith(KENNUNG_ZIP):
        raise Abbruch(sicherung.EXIT_VORAUSSETZUNG, M_MEHRTEILIG)
    return roh, st, ordner, namen, wurzel


def _lesen(args: Any) -> int:
    roh, st, ordner, namen, wurzel = hauptsicherung(args)
    zahlen = _zaehlen(roh, _index_tag(args.index))
    del roh
    print(f"Hauptsicherung: Groesse {st.st_size / MIB:.1f} MiB, vor {_stunden(st.st_mtime)}")
    print("Echtheit geprueft: ja")
    print(f"Eintraege gesamt: {zahlen['gesamt']}, davon mit Text: {zahlen['mit_text']}")
    neueste = zahlen["neueste"]
    tag = f"{datetime.datetime.fromtimestamp(neueste / 1000):%Y-%m-%d}" if neueste else "keine"
    print(f"neueste Nachricht: {tag}")
    print("neu gegenueber dem Suchindex: unbekannt" if zahlen["neu"] is None else
          f"nach dem letzten Tag im Suchindex: {zahlen['neu']}")
    for zeile in _zusatz_zeilen(ordner, namen, wurzel, args):
        print(zeile)
    return sicherung.EXIT_OK


# ── Schluessel ablegen ──────────────────────────────────────────────────────

def _verdeckt_fragen(text: str) -> str:
    try:                                          # Umbrueche im eingefuegten Schluessel erlaubt (Issue #734)
        return eingabe_hilfe.am_terminal()
    except (ImportError, OSError):                # kein Unix-Terminal: einzeilig mit getpass
        pass
    with warnings.catch_warnings():               # ohne verdeckte Eingabe lieber abbrechen
        warnings.simplefilter("error", getpass.GetPassWarning)
        return getpass.getpass(text)


def _ablegen(pfad: str) -> int:
    """64-stelligen Schluessel verdeckt abfragen und mit Rechten 600 speichern; nie ueberschreiben."""
    if sicherung.im_repo(pfad) is not False:
        raise Abbruch(sicherung.EXIT_AUFRUF, sicherung.M_ORDNER_SCHUTZ)
    if os.path.lexists(pfad):
        raise Abbruch(sicherung.EXIT_AUFRUF, M_SCHL_SCHON_DA)
    eingabe = re.sub(r"[\s-]", "", _verdeckt_fragen("64-stelliger WhatsApp-Schluessel (unsichtbar): "))
    if not re.fullmatch(r"[0-9a-fA-F]{64}", eingabe):
        raise Abbruch(sicherung.EXIT_AUFRUF, M_EINGABE)
    try:
        os.makedirs(os.path.dirname(pfad), mode=0o700, exist_ok=True)
        fd = os.open(pfad, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
        with os.fdopen(fd, "wb") as datei:
            datei.write(eingabe.lower().encode("ascii") + b"\n")
    except OSError:
        raise Abbruch(sicherung.EXIT_FEHLER, M_ABLAGE) from None
    print("Schluessel gespeichert, nur fuer diese Termux-Installation lesbar")
    return sicherung.EXIT_OK


def _kein_speicherabbild() -> None:
    """Ein Absturz soll keinen Klartext auf den Speicher schreiben (nur Linux/Termux)."""
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    except (ImportError, ValueError, OSError):
        pass


def gemeinsame_argumente(p: Any) -> Any:
    p.add_argument("--schluessel", default=sicherung.STANDARD_SCHLUESSEL, help="Schluesseldatei")
    p.add_argument("--datenbank-ordner", default=sicherung.STANDARD_DATENBANKORDNER)
    p.add_argument("--index", default=None, help="Suchindex (Standard: der vom Agenten genutzte)")
    p.add_argument("--max-mib", type=sicherung._positiv, default=sicherung.STANDARD_MAX_MIB)
    p.add_argument("--max-klartext-mib", type=sicherung._positiv, default=MAX_KLARTEXT_MIB)
    return p


def _argumente(argv: Optional[List[str]]) -> Any:
    p = sicherung.LeiserParser(description="WhatsApp-Sicherung im Speicher entschluesseln und zaehlen.")
    p.add_argument("--schluessel-ablegen", action="store_true", dest="ablegen",
                   help="einmalig: Schluessel verdeckt eingeben und geschuetzt speichern")
    return gemeinsame_argumente(p).parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    return geschuetzt(_argumente, lambda args: _ablegen(os.path.expanduser(args.schluessel))
                      if args.ablegen else _lesen(args), argv)


def geschuetzt(argumente: Any, lauf: Any, argv: Optional[List[str]]) -> int:
    """Fuehrt ``lauf`` aus; Meldungen enthalten nie Pfad, Name oder Inhalt."""
    try:
        args = argumente(argv)
    except SystemExit as ende:
        return int(ende.code or 0)
    _kein_speicherabbild()
    try:
        return lauf(args)
    except Abbruch as ende:
        print(ende.meldung, file=sys.stderr)
        return ende.code
    except MemoryError:
        print(M_SPEICHER, file=sys.stderr)
        return sicherung.EXIT_FEHLER
    except KeyboardInterrupt:
        print("abgebrochen", file=sys.stderr)
        return sicherung.EXIT_FEHLER
    except Exception as fehler:                      # nur der Klassenname, nie Pfad oder Inhalt
        print(f"Fehler: unerwarteter Abbruch ({fehler.__class__.__name__})", file=sys.stderr)
        return sicherung.EXIT_FEHLER


if __name__ == "__main__":
    raise SystemExit(main())
