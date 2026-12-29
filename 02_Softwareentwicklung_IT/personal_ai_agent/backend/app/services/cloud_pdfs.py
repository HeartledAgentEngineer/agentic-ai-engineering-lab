"""PDFs in allen Ordnern der pCloud über Namen und Ordner finden (Issue #849). Nur lesend.

Gelesen wird je Ast in einer Abfrage. Ist er zu groß oder zu langsam, teilt ihn der Dienst eine Ebene tiefer. Gemessen am
29.12.2026: Zwei Hauptordner enthalten über 430.000 Unterordner, und einzeln beantwortet pCloud nur etwa 1,4 Ordner je Sekunde.
Technische Ordner werden übersprungen. Gemerkt werden nur Name, Ordner, Datum und Kennung der PDFs, auf dem Gerät. Der
``Crypto Folder`` bleibt außen vor. Protokolle nennen nur Zahlen.
"""
from __future__ import annotations

import difflib
import json
import logging
import os
import re
import threading
import time
import unicodedata
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from email.utils import parsedate_to_datetime
from typing import Any, Dict, List, Optional, Tuple

from app.config import settings
from app.services.pcloud_service import PCloudAnmeldungUngueltig, PCloudFehler, PCloudZuGross, pcloud_service

logger = logging.getLogger(__name__)

UEBERSPRUNGEN = {"crypto folder", "node_modules", "__pycache__", "venv", "site-packages", "dist", "build", "target", "vendor",
                 "obj", "bin", "cache", "caches", "gradle", "appdata", "programdata", "windows", "program files",
                 "program files (x86)"}
GLEICHZEITIG = 4
AST_BYTES = 8 * 1024 * 1024      # je Abfrage, damit der Speicher am Handy reicht
AST_SEKUNDEN = 12.0
HOECHSTENS_AESTE = 1500
HOECHSTENS_S = 600
FRISCH_S = 24 * 3600     # so lange gilt das Verzeichnis ohne Nachfrage
NACHSEHEN_S = 3600       # ohne Treffer wird ein älteres Verzeichnis sofort erneuert
HOECHSTENS = 30


def _uebersprungen(ordner: str) -> bool:
    return ordner.startswith((".", "$", "%")) or ordner.casefold() in UEBERSPRUNGEN


def _flach(text: str) -> str:
    """Kleinschreibung ohne Akzente; ä und ae, ß und ss gelten als gleich."""
    text = text.casefold()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(a, b)
    return "".join(z for z in unicodedata.normalize("NFKD", text) if not unicodedata.combining(z))


def _woerter(text: str) -> List[str]:
    # Zuerst zusammensetzen: Manche Geräte speichern ä als a mit eigenem Punktezeichen.
    return re.findall(r"[a-z0-9]+", _flach(unicodedata.normalize("NFC", text)))


def _enthalten(wort: str, name: List[str]) -> bool:
    # Zusammengeschrieben zählt mit: „Übergabeprotokoll“ meint auch „Übergabe-Protokoll“.
    if any(wort in n for n in name) or (len(wort) >= 5 and wort in "".join(name)):
        return True
    # Diktierte Namen sind oft um einen Buchstaben daneben.
    return len(wort) >= 5 and any(difflib.SequenceMatcher(None, wort, n).ratio() >= 0.85 for n in name)


def _tag(roh: Any) -> str:
    try:
        return parsedate_to_datetime(str(roh)).date().isoformat()
    except (TypeError, ValueError):
        return ""


def _ist_pdf(eintrag: Dict[str, Any]) -> bool:
    return bool(eintrag.get("fileid")) and str(eintrag.get("name") or "").lower().endswith(".pdf")


def _pdf(name: str, fileid: Any, ordner: str, geaendert: Any) -> Dict[str, Any]:
    return {"name": name, "fileid": fileid, "ordner": ordner, "datum": _tag(geaendert)}


class CloudPdfs:
    def __init__(self, dienst: Any = pcloud_service, ablage: Optional[str] = None) -> None:
        self._dienst = dienst
        self._ablage = ablage
        self._schloss = threading.Lock()
        self._liste: Optional[List[Dict[str, Any]]] = None
        self._zeit = 0.0
        self._laeuft = self._erster = self._teilweise = False
        self._fertig = 0
        self._fehler: Optional[PCloudFehler] = None

    # ── Ablage ──────────────────────────────────────────────────────────
    def _pfad(self) -> str:
        return self._ablage or os.path.join(settings.chroma_persist_dir, "cloud_pdfs.json")

    def _laden(self) -> None:
        if self._liste is not None:
            return
        try:
            with open(self._pfad(), encoding="utf-8") as f:
                daten = json.load(f)
            liste, zeit = daten["pdfs"], float(daten["zeit"])
            if all(isinstance(p["name"], str) and isinstance(p["ordner"], str) and int(p["fileid"]) for p in liste):
                self._liste, self._zeit, self._teilweise = liste, zeit, bool(daten.get("teilweise"))
        except (OSError, ValueError, KeyError, TypeError):
            return

    def _sichern(self) -> None:
        neu = self._pfad() + ".neu"
        try:
            with open(os.open(neu, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
                json.dump({"zeit": self._zeit, "teilweise": self._teilweise, "pdfs": self._liste}, f, ensure_ascii=False)
            os.replace(neu, self._pfad())
        except OSError as e:
            logger.warning("PDF-Verzeichnis nicht gespeichert (%s)", type(e).__name__)

    # ── Einlesen ────────────────────────────────────────────────────────
    def _ebene(self, nr: int, pfad: str) -> Tuple[List[Dict[str, Any]], List[Tuple[int, str]]]:
        """PDFs genau dieses Ordners und seine Unterordner."""
        eintraege = self._dienst.liste(nr)
        self._fertig += 1
        return ([_pdf(e["name"], e["fileid"], pfad, e["geaendert"]) for e in eintraege if not e["ist_ordner"] and _ist_pdf(e)],
                [(int(e["folderid"]), f"{pfad}/{e['name']}".lstrip("/")) for e in eintraege
                 if e["ist_ordner"] and e.get("folderid") and not _uebersprungen(e["name"])])

    def _ast(self, nr: int, pfad: str) -> Optional[Tuple[List[Dict[str, Any]], List[Tuple[int, str]]]]:
        """Alles unter einem Ordner. Ist der Ast zu groß, nur diese Ebene und die Unterordner als neue Äste."""
        try:
            try:
                stapel = [(self._dienst.baum(nr, AST_BYTES, AST_SEKUNDEN), pfad)]
            except PCloudZuGross:
                return self._ebene(nr, pfad)
        except PCloudAnmeldungUngueltig:
            raise
        except PCloudFehler:
            return None
        pdfs = []
        while stapel:
            knoten, ort = stapel.pop()
            self._fertig += 1
            for e in knoten.get("contents") or []:
                name = str(e.get("name") or "")
                if e.get("isfolder"):
                    if not _uebersprungen(name):
                        stapel.append((e, f"{ort}/{name}"))
                elif _ist_pdf(e):
                    pdfs.append(_pdf(name, e["fileid"], ort, e.get("modified")))
        return pdfs, []

    def _einlesen(self) -> None:
        try:
            gefunden, aeste = self._ebene(0, "")
            if self._liste is None:
                self._erster, self._liste = True, gefunden           # erste Treffer schon während des Lesens
            ende, gefragt, offen, teilweise = time.monotonic() + HOECHSTENS_S, 0, 0, False
            with ThreadPoolExecutor(GLEICHZEITIG) as pool:
                laufend = {pool.submit(self._ast, *ast) for ast in aeste}
                while laufend:
                    fertig, laufend = wait(laufend, return_when=FIRST_COMPLETED)
                    for auftrag in fertig:
                        gefragt += 1
                        teil = auftrag.result()
                        if teil is None:
                            offen += 1
                            continue
                        gefunden += teil[0]
                        if teil[1] and (gefragt + len(laufend) > HOECHSTENS_AESTE or time.monotonic() > ende):
                            teilweise = True
                        else:
                            laufend |= {pool.submit(self._ast, *ast) for ast in teil[1]}
            if offen * 10 > gefragt:                 # eine Lücke dieser Größe wäre ein falsches „nicht da“
                raise PCloudFehler("Viele Cloud-Ordner waren nicht lesbar. Bitte später noch einmal suchen.")
            self._liste, self._zeit, self._teilweise, self._erster = gefunden, time.time(), teilweise, False
            self._sichern()
            logger.info("PDF-Verzeichnis: %d Ordner, %d Abfragen, %d PDFs, %d nicht lesbar",
                        self._fertig, gefragt, len(gefunden), offen)
        except Exception as e:
            logger.warning("PDF-Verzeichnis nicht erneuert (%s)", type(e).__name__)
            self._fehler = e if isinstance(e, PCloudFehler) else PCloudFehler("Die Cloud-Ordner waren nicht lesbar.")
            if self._erster:
                self._liste, self._erster = None, False
        finally:
            self._laeuft = False

    def _anstossen(self) -> None:
        with self._schloss:
            if self._laeuft:
                return
            self._laeuft, self._fertig, self._fehler = True, 0, None
        threading.Thread(target=self._einlesen, name="cloud-pdfs", daemon=True).start()

    def ergaenzen(self, original: int, name: str, fileid: int, tag: str) -> None:
        """Neue Fassung neben ihrem Original eintragen, damit die Suche sie sofort findet."""
        alt = next((p for p in self._liste or [] if p["fileid"] == original), None)
        if alt and self._liste is not None and not self._laeuft:
            self._liste = [*self._liste, {"name": name, "fileid": fileid, "ordner": alt["ordner"], "datum": tag}]
            self._sichern()

    # ── Suche ───────────────────────────────────────────────────────────
    def _treffer(self, begriff: str) -> List[Dict[str, Any]]:
        gesucht = _woerter(begriff)
        if not gesucht:
            return []
        bewertet = []
        for p in list(self._liste or []):
            name = _woerter(p["name"][:-4])
            im_namen = sum(_enthalten(w, name) for w in gesucht)
            ordner = _woerter(p["ordner"])
            dazu = sum(_enthalten(w, ordner) for w in gesucht if not _enthalten(w, name))
            if im_namen + dazu == len(gesucht):
                bewertet.append((im_namen, p["datum"], p))
        bewertet.sort(key=lambda b: (b[0], b[1]), reverse=True)
        return [{**p, "genau": n == len(gesucht)} for n, _, p in bewertet[:HOECHSTENS]]

    def suche(self, begriff: str, nachfrage: bool = False) -> Dict[str, Any]:
        """Treffer und Stand des Verzeichnisses. ``nachfrage``: wartet nur auf ein laufendes Einlesen."""
        self._laden()
        treffer = self._treffer(begriff)
        alter = time.time() - self._zeit
        if not nachfrage and (self._liste is None or alter > FRISCH_S or (not treffer and alter > NACHSEHEN_S)):
            self._anstossen()
        laeuft = self._laeuft
        if not laeuft:                               # eben fertig geworden: erst jetzt stehen Liste und Fehler fest
            treffer = self._treffer(begriff)
            if self._fehler and (nachfrage or not treffer):
                raise self._fehler
        # ``erster``: Das Verzeichnis entsteht gerade erst, weitere Treffer können folgen.
        return {"treffer": treffer, "laeuft": laeuft, "erster": self._erster, "fertig": self._fertig,
                "teilweise": self._teilweise}


cloud_pdfs = CloudPdfs()
