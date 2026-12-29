"""Gemini-Chats aus dem Google-Export („Meine Aktivitaeten“, JSON) in den Suchindex haengen (Issue #697).

* Google liefert je Eingabe einen Eintrag ohne Gespraechskennung. Ein Tag wird deshalb ein Gespraech.
* Uebernommen wird nur, was juenger ist als der juengste Gemini-Eintrag im Archiv. Der alte Bestand bleibt unberuehrt.
* Haengt nur an, in einer Transaktion. Rechnet keine Vektoren: Kein Text verlaesst das Geraet.
* Googles Feldbeschreibung nennt kein Feld fuer die Antwort. Gelesen wird ``safeHtmlItem``; fehlt es, bleibt die
  Frage allein stehen und der Eintrag zaehlt als ``ohne_antwort``.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import zipfile
from contextlib import closing
from datetime import datetime, timedelta
from html.parser import HTMLParser
from typing import Any, Dict, Iterable, List, Optional, Tuple

from app.services.archiv_suche import abbruch_zurueckrollen
from scripts import agentenverlaeufe_import as anhaengen

pflege = anhaengen.pflege
QUELLE = "gemini"
META_IMPORTE = "gemini_importe"
_VORNE = re.compile(r"^(?:Prompted|Eingegebener Prompt|Prompt|Said|Asked|Gefragt|Gesagt)\s*:?\s+", re.IGNORECASE)

Eintrag = Tuple[str, str, str]                   # zeit (UTC, ganze Sekunden), frage, antwort


class ExportKaputt(Exception):
    """Keine lesbaren Gemini-Aktivitaeten im JSON-Format."""


class _Text(HTMLParser):
    ABSATZ = {"p", "br", "div", "li", "tr", "pre", "h1", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.teile: List[str] = []
        self.stumm = 0

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        self.stumm += tag in ("script", "style")
        if tag in self.ABSATZ:
            self.teile.append("\n- " if tag == "li" else "\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style"):
            self.stumm = max(0, self.stumm - 1)
        elif tag in self.ABSATZ:
            self.teile.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.stumm:
            self.teile.append(data)


def html_zu_text(html: str) -> str:
    leser = _Text()
    leser.feed(html)
    leser.close()
    zeilen = (" ".join(z.split()) for z in "".join(leser.teile).split("\n"))
    return "\n".join(z for z in zeilen if z and z != "-")


def _ist_gemini(name: str) -> bool:
    # Umlaute im ZIP-Namen kommen je nach Packprogramm verschieden an, deshalb nur der ASCII-Teil.
    ordner, _, datei = name.lower().rpartition("/")
    return "gemini" in ordner and datei.endswith(".json") and ("aktivit" in datei or "activity" in datei)


def export_lesen(datei: str) -> List[Any]:
    """Eintraege aus der JSON-Datei oder direkt aus der ZIP-Datei des Exports."""
    try:
        if zipfile.is_zipfile(datei):
            with zipfile.ZipFile(datei) as archiv:
                roh = [archiv.read(n) for n in archiv.namelist() if _ist_gemini(n)]
        else:
            with open(datei, "rb") as f:
                roh = [f.read()]
        listen = [json.loads(r.decode("utf-8-sig")) for r in roh]
    except (OSError, ValueError, zipfile.BadZipFile):
        raise ExportKaputt from None
    if not listen or not all(isinstance(liste, list) for liste in listen):
        raise ExportKaputt
    return [e for liste in listen for e in liste]


def eintraege_bauen(roh: Iterable[Any]) -> Tuple[List[Eintrag], Dict[str, int]]:
    """Frage und Antwort je Eintrag, zeitlich geordnet. Doppelte aus mehreren Exporten zaehlen einmal."""
    fertig = set()
    weggelassen = 0
    for e in roh:
        try:
            titel = str(e["title"]).strip()
            zeit = datetime.fromisoformat(anhaengen._utc(e["time"])).replace(microsecond=0).isoformat()
            antwort = "\n".join(filter(None, (html_zu_text(str(h["html"])) for h in e.get("safeHtmlItem") or [])))
        except (AttributeError, KeyError, TypeError, ValueError):
            weggelassen += 1
            continue
        frage = _VORNE.sub("", titel).strip()
        if not frage or (frage == titel and not antwort):      # z. B. „Gemini-Apps verwendet“
            weggelassen += 1
        else:
            fertig.add((zeit, frage, antwort))
    return sorted(fertig), {"ohne_antwort": sum(1 for _, _, a in fertig if not a), "weggelassen": weggelassen}


def _glatt(text: str) -> str:
    return " ".join(str(text or "").split()).casefold()


def neue_eintraege(index: sqlite3.Connection, eintraege: List[Eintrag]) -> Tuple[List[Eintrag], Optional[str]]:
    """Alles nach dem juengsten Gemini-Eintrag. Gleiche Fragen kurz danach gelten als bekannt."""
    bestand = []
    for zeit, rolle, text in index.execute("SELECT timestamp, role, text FROM nachrichten WHERE source = ?", (QUELLE,)):
        try:
            bestand.append((anhaengen._utc(zeit), rolle, text))
        except ValueError:
            continue
    if not bestand:
        return eintraege, None
    letzter = datetime.fromisoformat(max(b[0] for b in bestand)).replace(microsecond=0)
    grenze = letzter.isoformat()
    ab = (letzter - timedelta(days=1)).isoformat()
    bekannt = {_glatt(t) for z, r, t in bestand if r == "user" and z >= ab}
    nah = (letzter + timedelta(hours=3)).isoformat()           # alte Zeiten koennen ohne Zeitzone gespeichert sein
    return [e for e in eintraege if e[0] > grenze and not (e[0] <= nah and _glatt(e[1]) in bekannt)], grenze


def nachrichten(eintraege: List[Eintrag]) -> List[Dict[str, Any]]:
    fertig = []
    for zeit, frage, antwort in eintraege:
        tag = datetime.fromisoformat(zeit).astimezone()
        kopf = {"conversation_id": f"{QUELLE}:{tag.date().isoformat()}", "source": QUELLE, "timestamp": zeit,
                "title": f"Gemini am {tag:%d.%m.%Y}", "project": None}
        fertig += [{**kopf, "role": rolle, "text": text}
                   for rolle, text in (("user", frage), ("assistant", antwort)) if text]
    return fertig


def _zahlen(alle: List[Eintrag], neu: List[Eintrag], grenze: Optional[str]) -> Dict[str, Any]:
    return {"gelesen": len(alle), "schon_da": len(alle) - len(neu), "neu": len(neu), "bisher_bis": (grenze or "")[:10],
            "von": neu[0][0][:10] if neu else "", "bis": neu[-1][0][:10] if neu else ""}


def importieren(eintraege: List[Eintrag], index_pfad: str, schreiben: bool = False,
                stand: Optional[str] = None) -> Dict[str, Any]:
    """Zahlen des Laufs; geschrieben wird nur mit ``schreiben=True``."""
    if pflege.ist_im_repo(index_pfad):
        raise ValueError("Index liegt im Projektordner")
    if not os.path.isfile(index_pfad):
        raise FileNotFoundError("Index fehlt")
    if not schreiben:
        abbruch_zurueckrollen(index_pfad)
        with closing(sqlite3.connect(f"file:{index_pfad}?mode=ro", uri=True)) as index:
            return _zahlen(eintraege, *neue_eintraege(index, eintraege))
    with pflege.index_sperre(index_pfad):
        abbruch_zurueckrollen(index_pfad)
        with closing(sqlite3.connect(index_pfad, timeout=pflege.SPERRE_WARTEN_S, isolation_level=None)) as index:
            index.row_factory = sqlite3.Row
            with pflege._schreibsperre(index):
                neu, grenze = neue_eintraege(index, eintraege)
                zahlen = _zahlen(eintraege, neu, grenze)
                if neu:
                    anhaengen._schreiben(index, nachrichten(neu), zahlen, stand, META_IMPORTE)
    return zahlen
