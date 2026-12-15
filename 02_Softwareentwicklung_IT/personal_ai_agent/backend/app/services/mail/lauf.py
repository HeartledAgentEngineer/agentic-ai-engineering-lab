"""Ein Lauf des Bewerbungstrackers (Plan §4).

1. Lauf-Sperre (eine Datei, `O_EXCL`), sonst „läuft schon“.
2. Je Konto und Ordner: Adapter holt ab der gespeicherten Marke. Fehler sind
   nie leere Listen — die Marke bleibt, `fehler_in_folge` steigt, beim dritten
   Fehler in Folge kommt genau eine Meldung.
3. Vorbereitung außerhalb der Transaktion: bekannte Mails überspringen, Mails
   ohne Bewerbungsbezug ignorieren (nicht speichern, nicht ans Modell),
   Kopien erkennen, den Rest einstufen (Modell nur bei Zweifel).
4. Verbuchen in einer Transaktion: Nachrichten, Änderungen, Mitteilungen,
   Prüfliste und die neue Marke — alles oder nichts.
5. Mitteilungen zustellen.
"""
from __future__ import annotations

import logging
import os
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, List, Optional, Sequence, Union

from app.services.mail import einstufung, mitteilung, status, tracker_db, zuordnung
from app.services.mail.modelle import Adapter, AdapterErgebnis, MailKopf, Ordner

logger = logging.getLogger(__name__)

Uhr = Callable[[], datetime]
SPERRE_MAX_ALTER = timedelta(minutes=30)
FEHLER_MELDEN_BEI = 3


def _jetzt() -> datetime:
    return datetime.now(timezone.utc)


# ── Lauf-Sperre ───────────────────────────────────────────────────────────

class LaeuftSchon(RuntimeError):
    """Ein anderer Lauf hält die Sperre."""


def _prozess_lebt(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        # Unter Windows nie os.kill(pid, 0): Signal 0 ist dort CTRL_C_EVENT bzw. beendet den Prozess.
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ctypes.get_last_error() == 5  # Zugriff verweigert: Prozess existiert
        try:
            code = wintypes.DWORD()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return True
            return code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class LaufSperre:
    """Sperrdatei mit PID und Startzeit. Eine Sperre älter als 30 Minuten,
    deren Prozess nicht mehr lebt, wird übernommen."""

    def __init__(self, pfad: Union[str, Path], uhr: Optional[Uhr] = None,
                 prozess_lebt: Optional[Callable[[int], bool]] = None) -> None:
        self.pfad = Path(pfad)
        self.uhr = uhr or _jetzt
        self.prozess_lebt = prozess_lebt or _prozess_lebt
        self._besitz = False

    def _verwaist(self) -> Optional[str]:
        """Inhalt der Sperre, wenn sie übernommen werden darf, sonst None."""
        try:
            inhalt = self.pfad.read_text(encoding="utf-8")
        except FileNotFoundError:
            return ""
        try:
            pid_text, zeit_text = inhalt.split(" ", 1)
            pid = int(pid_text)
            zeit = tracker_db.zeit_lesen(zeit_text.strip())
        except ValueError:
            pid, zeit = 0, datetime.fromtimestamp(self.pfad.stat().st_mtime, timezone.utc)
        if zeit is None or self.uhr() - zeit <= SPERRE_MAX_ALTER:
            return None
        return None if self.prozess_lebt(pid) else inhalt

    def __enter__(self) -> "LaufSperre":
        for versuch in range(3):
            try:
                fd = os.open(self.pfad, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                if versuch > 0:
                    raise LaeuftSchon("Der Bewerbungstracker läuft schon.") from None
                alt = self._verwaist()
                if alt is None:
                    raise LaeuftSchon("Der Bewerbungstracker läuft schon.") from None
                # Prüfung 09.12.2026 (Einwand 1): Die Übernahme muss atomar sein.
                # Die alte Sperre wird per rename ATOMAR beiseitegeschafft —
                # genau ein Prozess bekommt sie. Danach wird der Beute-Inhalt
                # noch einmal geprüft: Wer statt der verwaisten Sperre eine
                # frisch angelegte eines anderen erwischt hat, legt sie
                # unverändert zurück und meldet „läuft schon“ — nichts Fremdes
                # wird gelöscht. (Das frühere Vergleich-dann-Löschen ließ zwei
                # Prozesse gleichzeitig übernehmen.)
                beute = self.pfad.with_name(f"{self.pfad.name}.beute{os.getpid()}")
                try:
                    os.rename(self.pfad, beute)
                except OSError:
                    continue  # Datei ist weg (anderer war schneller) -> neuer O_EXCL-Versuch
                try:
                    inhalt = beute.read_text(encoding="utf-8")
                except FileNotFoundError:
                    continue
                if inhalt != alt:
                    try:
                        os.rename(beute, self.pfad)
                    except OSError:
                        try:
                            beute.unlink()
                        except OSError:
                            pass
                    raise LaeuftSchon("Der Bewerbungstracker läuft schon.") from None
                try:
                    beute.unlink()
                except OSError:
                    pass
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as datei:
                datei.write(f"{os.getpid()} {tracker_db.zeit_text(self.uhr())}")
            self._besitz = True
            return self
        raise LaeuftSchon("Der Bewerbungstracker läuft schon.")

    def __exit__(self, *_exc) -> None:
        if self._besitz:
            self._besitz = False
            try:
                self.pfad.unlink()
            except FileNotFoundError:
                pass


# ── Lauf ──────────────────────────────────────────────────────────────────

@dataclass
class LaufBericht:
    neu: int = 0
    aenderungen: int = 0
    belege: int = 0
    pruefliste: int = 0
    ignoriert: int = 0
    fehler: List[str] = field(default_factory=list)
    laeuft_schon: bool = False


@dataclass
class _Zaehler:
    aenderungen: int = 0
    belege: int = 0
    pruefliste: int = 0


def _relevant(con: sqlite3.Connection, kopf: MailKopf, ordner: Ordner,
              abruf_ids: Optional[set] = None) -> bool:
    if ordner.ist_bewerbungsordner:
        return True
    if einstufung.ist_bewerbungsbezug(kopf.betreff, kopf.textanfang):
        return True
    verweise = [k for k in (kopf.in_reply_to, *kopf.references) if k]
    if abruf_ids and any(v in abruf_ids for v in verweise):
        # Prüfung 09.12.2026 (Einwand 2): Auch Nachrichten des AKTUELLEN Abrufs
        # gelten als bekannte Verweise — gespeichert wird erst später, sonst
        # ging z. B. die Antwort auf eine neue Bewerbungsmail verloren.
        return True
    return tracker_db.message_ids_bekannt(con, [kopf.message_id, kopf.in_reply_to, *kopf.references])


def _verbuchen(con: sqlite3.Connection, kopf: MailKopf, klasse: Optional[str], jetzt: datetime,
               z: _Zaehler) -> None:
    if tracker_db.nachricht_bekannt(con, kopf.mail_schluessel):
        return
    zu = zuordnung.zuordnen(con, kopf)
    if zu.nur_beleg:
        tracker_db.nachricht_eintragen(con, kopf, klasse, zu.bewerbung_id, "beleg")
        z.belege += 1
        return
    if zu.bewerbung_id is None:
        tracker_db.nachricht_eintragen(con, kopf, klasse, None, "pruefliste")
        tracker_db.pruefliste_eintragen(con, kopf.mail_schluessel, zu.grund, jetzt)
        z.pruefliste += 1
        return
    if not klasse or klasse == "unklar":
        tracker_db.nachricht_eintragen(con, kopf, "unklar", zu.bewerbung_id, "pruefliste")
        tracker_db.pruefliste_eintragen(con, kopf.mail_schluessel, "Einstufung unklar", jetzt)
        z.pruefliste += 1
        return
    b = tracker_db.bewerbung(con, zu.bewerbung_id)
    seit = tracker_db.zeit_lesen(b["status_seit_mail_datum"])
    entscheidung = status.entscheide(b["status"], seit, klasse, kopf.datum)
    if entscheidung == "aenderung":
        tracker_db.nachricht_eintragen(con, kopf, klasse, zu.bewerbung_id, "aenderung")
        tracker_db.aenderung_eintragen(con, zu.bewerbung_id, kopf.mail_schluessel, b["status"], klasse,
                                       kopf.datum, jetzt)
        tracker_db.status_setzen(con, zu.bewerbung_id, klasse, kopf.datum)
        z.aenderungen += 1
    elif entscheidung == "pruefliste":
        tracker_db.nachricht_eintragen(con, kopf, klasse, zu.bewerbung_id, "pruefliste")
        tracker_db.pruefliste_eintragen(con, kopf.mail_schluessel,
                                        "Endzustand, neuere Mail legt anderen Status nahe", jetzt)
        z.pruefliste += 1
    else:
        tracker_db.nachricht_eintragen(con, kopf, klasse, zu.bewerbung_id, "beleg")
        if entscheidung == "beleg" and status.datum_fortschreiben(b["status"], seit, klasse, kopf.datum):
            tracker_db.status_datum_setzen(con, zu.bewerbung_id, kopf.datum)
        z.belege += 1


def _fehler(con: sqlite3.Connection, adapter: Adapter, ordner: Ordner, grund: str, jetzt: datetime,
            sender: Optional[mitteilung.Sender], bericht: LaufBericht) -> None:
    bericht.fehler.append(f"{adapter.konto}/{ordner.name}: {grund}")
    try:
        with tracker_db.transaktion(con):
            anzahl = tracker_db.fehler_vermerken(con, adapter.konto, ordner.name, grund, jetzt)
    except sqlite3.Error as e:
        logger.warning("Mail-Tracker: Fehler nicht vermerkbar (%s)", type(e).__name__)
        return
    if anzahl == FEHLER_MELDEN_BEI and sender is not None:
        try:
            sender(f"bewerbung-fehler-{adapter.konto}",
                   f"{adapter.anzeigename}: {grund} (Ordner {ordner.name}, {anzahl} Läufe in Folge)")
        except Exception as e:  # noqa: BLE001
            logger.warning("Mail-Tracker: Fehlermeldung nicht zustellbar (%s)", type(e).__name__)


def _ordner_lauf(con: sqlite3.Connection, adapter: Adapter, ordner: Ordner, modell: Optional[einstufung.Modell],
                 jetzt: datetime, sender: Optional[mitteilung.Sender], bericht: LaufBericht) -> None:
    stand = tracker_db.pruefstand(con, adapter.konto, ordner.name)
    marke = stand["marke"] if stand else None
    try:
        ergebnis = adapter.abholen(ordner, marke)
    except Exception as e:  # noqa: BLE001 — ein Adapterabsturz ist ein Fehlschlag, keine leere Liste
        ergebnis = AdapterErgebnis(False, grund=f"Adapterfehler ({type(e).__name__})")
    if not ergebnis.ok:
        _fehler(con, adapter, ordner, ergebnis.grund or "unbekannter Fehler", jetzt, sender, bericht)
        return

    vorbereitet = []
    gesehen = set()
    kandidaten = []
    for kopf in sorted(ergebnis.nachrichten, key=lambda k: k.datum):
        if kopf.mail_schluessel in gesehen or tracker_db.nachricht_bekannt(con, kopf.mail_schluessel):
            continue
        gesehen.add(kopf.mail_schluessel)
        bericht.neu += 1
        kandidaten.append(kopf)
    # Message-IDs bereits als relevant erkannter Mails dieses Abrufs (Einwand 2, 09.12.2026):
    # Verweise auf sie gelten als bekannt, obwohl noch nichts gespeichert ist. Nur relevante
    # Mails zählen (#391): sonst machte eine Antwort auf einen Newsletter aus demselben Abruf
    # die Antwort relevant. Bis zum Fixpunkt, damit die Reihenfolge egal ist: Eine vor ihrem
    # Original einsortierte Antwort ginge sonst verloren (nicht gespeichert, Marke rückt vor).
    abruf_ids: set = set()
    relevant = []
    offen = kandidaten
    while True:
        urteil = [(k, _relevant(con, k, ordner, abruf_ids)) for k in offen]
        rest = [k for k, ja in urteil if not ja]
        neu_relevant = [k for k, ja in urteil if ja]
        if not neu_relevant:
            break
        relevant += neu_relevant
        abruf_ids.update(k.message_id for k in neu_relevant if k.message_id)
        offen = rest
    bericht.ignoriert += len(offen)
    for kopf in sorted(relevant, key=lambda k: k.datum):
        if zuordnung.zuordnen(con, kopf).nur_beleg:
            klasse = einstufung.regeln(kopf.betreff, kopf.textanfang)  # Kopie: kein Modellaufruf
        else:
            klasse = einstufung.einstufen(kopf.betreff, kopf.textanfang, modell)
        vorbereitet.append((kopf, klasse))

    zaehler = _Zaehler()
    try:
        with tracker_db.transaktion(con):
            for kopf, klasse in vorbereitet:
                _verbuchen(con, kopf, klasse, jetzt, zaehler)
            for schluessel, grund in ergebnis.pruefliste:
                tracker_db.pruefliste_eintragen(con, schluessel, grund, jetzt)
                zaehler.pruefliste += 1
            tracker_db.marke_setzen(con, adapter.konto, ordner.name, ergebnis.neue_marke, jetzt)
    except Exception as e:  # noqa: BLE001 — nichts halb geschrieben, Marke bleibt
        _fehler(con, adapter, ordner, f"Speichern fehlgeschlagen ({type(e).__name__})", jetzt, sender, bericht)
        return
    bericht.aenderungen += zaehler.aenderungen
    bericht.belege += zaehler.belege
    bericht.pruefliste += zaehler.pruefliste


def lauf_ausfuehren(con: sqlite3.Connection, adapter: Sequence[Adapter], *, sperrpfad: Union[str, Path],
                    modell: Optional[einstufung.Modell] = None, sender: Optional[mitteilung.Sender] = None,
                    hinweis: Optional[mitteilung.Hinweis] = None, uhr: Optional[Uhr] = None,
                    prozess_lebt: Optional[Callable[[int], bool]] = None) -> LaufBericht:
    """Ein vollständiger Lauf über alle Adapter. Ohne `sender` bleiben Mitteilungen offen."""
    uhr = uhr or _jetzt
    bericht = LaufBericht()
    try:
        sperre = LaufSperre(sperrpfad, uhr=uhr, prozess_lebt=prozess_lebt).__enter__()
    except LaeuftSchon:
        bericht.laeuft_schon = True
        return bericht
    try:
        jetzt = uhr()
        for a in adapter:
            try:
                ordner_liste = a.ordner()
            except Exception as e:  # noqa: BLE001
                bericht.fehler.append(f"{a.konto}: Ordner nicht lesbar ({type(e).__name__})")
                continue
            for o in ordner_liste:
                _ordner_lauf(con, a, o, modell, jetzt, sender, bericht)
        if sender is not None:
            mitteilung.zustellen(con, sender, hinweis)
    finally:
        sperre.__exit__(None, None, None)
    return bericht
