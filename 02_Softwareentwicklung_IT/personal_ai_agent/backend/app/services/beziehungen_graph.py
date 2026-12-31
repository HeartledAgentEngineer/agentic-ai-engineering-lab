"""Beziehungen-Graph in der vorhandenen SQLite-Datenbank (Issue #814, Teil 3).

Speichert Verbindungen zwischen Personen, Orten, Ereignissen und Themen als
Tabellen (`graph_knoten`, `graph_kanten`) in `life_archive.db`, jeweils mit
Pflicht-`fundstelle` und verlustfreier Markierung überholter Kanten (`ueberholt`).

Enthaelt ausserdem das reproduzierbare Messwerkzeug `messen_gegen_wortsuche()`,
um auf einer synthetischen Fragenliste objektiv zu pruefen, ob der SQLite-Graph
bessere Antworten liefert als reine Wortsuche ueber flache Fakten und ob SQLite
ausreicht (ohne eigene Graphdatenbank).
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple, Union

from app.db.life_archive import LifeArchiveDB

ERLAUBTE_TYPEN = ("person", "ort", "ereignis", "thema")
_WORT_RE = re.compile(r"[a-zA-Z0-9äöüÄÖÜß]{2,}")


def _norm(text: Any) -> str:
    return " ".join(str(text or "").strip().lower().split())


def _jetzt_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class BeziehungenGraph:
    """Leichtgewichtiger Graph ueber `graph_knoten` und `graph_kanten` in SQLite."""

    def __init__(self, db_pfad: Union[str, Path]) -> None:
        self.db_pfad = Path(db_pfad)
        # Stellt sicher, dass das vollstaendige life_archive-Schema inkl. Graph-Tabellen existiert
        LifeArchiveDB(self.db_pfad).close()

    def _verbinden(self) -> sqlite3.Connection:
        if getattr(self, "_nur_lesend", False):
            return _ro_verbinden(self.db_pfad)
        con = sqlite3.connect(str(self.db_pfad))
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON;")
        return con

    def knoten_sichern(self, typ: str, name: str) -> int:
        t = _norm(typ)
        if t not in ERLAUBTE_TYPEN:
            raise ValueError(f"Unbekannter Knotentyp '{typ}' (erlaubt: {', '.join(ERLAUBTE_TYPEN)}).")
        sauber = " ".join(str(name or "").strip().split())
        if not sauber:
            raise ValueError("Knotenname darf nicht leer sein.")
        norm = _norm(sauber)
        with self._verbinden() as con:
            con.execute(
                "INSERT OR IGNORE INTO graph_knoten (typ, name, norm_name, erstellt_am) VALUES (?, ?, ?, ?)",
                (t, sauber, norm, _jetzt_iso()),
            )
            row = con.execute(
                "SELECT id FROM graph_knoten WHERE typ = ? AND norm_name = ?",
                (t, norm),
            ).fetchone()
            assert row is not None
            return int(row["id"])

    def kante_hinzufuegen(
        self,
        von_typ: str,
        von_name: str,
        relation: str,
        zu_typ: str,
        zu_name: str,
        fundstelle: str,
        zeit: Optional[str] = None,
    ) -> int:
        rel = _norm(relation)
        if not rel:
            raise ValueError("Relation darf nicht leer sein.")
        beleg = " ".join(str(fundstelle or "").strip().split())
        if not beleg:
            raise ValueError("Fundstelle ist Pflicht (jeder Eintrag muss belegt sein).")
        von_id = self.knoten_sichern(von_typ, von_name)
        zu_id = self.knoten_sichern(zu_typ, zu_name)
        with self._verbinden() as con:
            con.execute(
                """
                INSERT OR IGNORE INTO graph_kanten
                    (von_id, zu_id, relation, fundstelle, zeit, ueberholt, erstellt_am)
                VALUES (?, ?, ?, ?, ?, 0, ?)
                """,
                (von_id, zu_id, rel, beleg, str(zeit).strip() if zeit else None, _jetzt_iso()),
            )
            row = con.execute(
                """
                SELECT id FROM graph_kanten
                WHERE von_id = ? AND zu_id = ? AND relation = ? AND fundstelle = ?
                """,
                (von_id, zu_id, rel, beleg),
            ).fetchone()
            assert row is not None
            return int(row["id"])

    def kante_ueberholen(self, kante_id: int) -> bool:
        """Markiert eine Kante als ueberholt (kein hartes Loeschen)."""
        with self._verbinden() as con:
            cur = con.execute("UPDATE graph_kanten SET ueberholt = 1 WHERE id = ?", (int(kante_id),))
            return cur.rowcount > 0

    def statistik(self) -> Dict[str, int]:
        with self._verbinden() as con:
            knoten = con.execute("SELECT COUNT(*) FROM graph_knoten").fetchone()[0]
            kanten_aktiv = con.execute("SELECT COUNT(*) FROM graph_kanten WHERE ueberholt = 0").fetchone()[0]
            kanten_alt = con.execute("SELECT COUNT(*) FROM graph_kanten WHERE ueberholt = 1").fetchone()[0]
        return {"knoten": int(knoten), "kanten_aktiv": int(kanten_aktiv), "kanten_ueberholt": int(kanten_alt)}

    def nachbarn(
        self,
        name: str,
        *,
        max_tiefe: int = 2,
        typ: Optional[str] = None,
        nur_aktiv: bool = True,
    ) -> List[Dict[str, Any]]:
        """BFS ueber 1..max_tiefe Hops (ungerichtet traversiert, Richtung je Schritt erhalten)."""
        ziel_norm = _norm(name)
        if not ziel_norm:
            return []
        tiefe_limit = max(1, min(3, int(max_tiefe)))
        with self._verbinden() as con:
            if typ:
                start_rows = con.execute(
                    "SELECT id, typ, name, norm_name FROM graph_knoten WHERE norm_name = ? AND typ = ?",
                    (ziel_norm, _norm(typ)),
                ).fetchall()
            else:
                start_rows = con.execute(
                    "SELECT id, typ, name, norm_name FROM graph_knoten WHERE norm_name = ?",
                    (ziel_norm,),
                ).fetchall()
            if not start_rows:
                return []

            knoten_cache: Dict[int, Dict[str, Any]] = {
                int(r["id"]): {"id": int(r["id"]), "typ": r["typ"], "name": r["name"]}
                for r in con.execute("SELECT id, typ, name FROM graph_knoten").fetchall()
            }
            aktiv_sql = "WHERE ueberholt = 0" if nur_aktiv else ""
            kanten_rows = con.execute(
                f"SELECT id, von_id, zu_id, relation, fundstelle, zeit, ueberholt FROM graph_kanten {aktiv_sql}"
            ).fetchall()

        adj: Dict[int, List[Dict[str, Any]]] = {}
        for k in kanten_rows:
            eintrag = {
                "id": int(k["id"]),
                "von_id": int(k["von_id"]),
                "zu_id": int(k["zu_id"]),
                "relation": k["relation"],
                "fundstelle": k["fundstelle"],
                "zeit": k["zeit"],
            }
            adj.setdefault(eintrag["von_id"], []).append({**eintrag, "nachbar_id": eintrag["zu_id"], "richtung": "aus"})
            adj.setdefault(eintrag["zu_id"], []).append({**eintrag, "nachbar_id": eintrag["von_id"], "richtung": "ein"})

        treffer: List[Dict[str, Any]] = []
        besucht: set = {int(r["id"]) for r in start_rows}
        queue: deque = deque((int(r["id"]), 0, []) for r in start_rows)

        while queue:
            akt_id, tiefe, pfad = queue.popleft()
            if tiefe >= tiefe_limit:
                continue
            for kante in adj.get(akt_id, []):
                nb_id = kante["nachbar_id"]
                if nb_id in besucht:
                    continue
                besucht.add(nb_id)
                nb = knoten_cache[nb_id]
                schritt = {
                    "von": knoten_cache[kante["von_id"]]["name"],
                    "relation": kante["relation"],
                    "zu": knoten_cache[kante["zu_id"]]["name"],
                    "fundstelle": kante["fundstelle"],
                    "zeit": kante["zeit"],
                }
                neuer_pfad = pfad + [schritt]
                treffer.append({
                    "knoten": nb,
                    "tiefe": tiefe + 1,
                    "pfad": neuer_pfad,
                    "fundstellen": sorted({s["fundstelle"] for s in neuer_pfad}),
                })
                queue.append((nb_id, tiefe + 1, neuer_pfad))

        return treffer

    def frage_beantworten(
        self,
        frage: str,
        *,
        max_tiefe: int = 2,
        limit: int = 12,
    ) -> Dict[str, Any]:
        """Findet im Fragetext genannte Knoten und sammelt 1- und 2-Hop-Verbindungen samt Fundstellen."""
        frage_norm = _norm(frage)
        if not frage_norm:
            return {"erkannte_knoten": [], "treffer": [], "fundstellen": []}

        with self._verbinden() as con:
            alle = con.execute("SELECT id, typ, name, norm_name FROM graph_knoten").fetchall()

        erkannt: List[Dict[str, Any]] = []
        for r in alle:
            nn = str(r["norm_name"])
            if len(nn) >= 2 and re.search(rf"(?<![a-z0-9äöüß]){re.escape(nn)}(?![a-z0-9äöüß])", frage_norm):
                erkannt.append({"id": int(r["id"]), "typ": r["typ"], "name": r["name"]})

        if not erkannt:
            return {"erkannte_knoten": [], "treffer": [], "fundstellen": []}

        gesammelt: List[Dict[str, Any]] = []
        gesehen: set = set()
        for k in erkannt:
            for t in self.nachbarn(k["name"], max_tiefe=max_tiefe, typ=k["typ"]):
                schluessel = (t["knoten"]["id"], t["tiefe"])
                if schluessel not in gesehen:
                    gesehen.add(schluessel)
                    gesammelt.append(t)

        gesammelt.sort(key=lambda x: (x["tiefe"], x["knoten"]["name"]))
        begrenzt = gesammelt[: max(1, int(limit))]
        fundstellen = sorted({f for t in begrenzt for f in t["fundstellen"]})
        return {
            "erkannte_knoten": erkannt,
            "treffer": begrenzt,
            "fundstellen": fundstellen,
        }


# ---------------------------------------------------------------- Messwerkzeug (#814 Teil 3)


def _wortsuche_flach(frage: str, fakten: Sequence[Dict[str, str]]) -> List[str]:
    """Einfache Basislinie: Wortabgleich ueber flache Faktensaetze (ohne Graph-Traversierung)."""
    woerter = {w.lower() for w in _WORT_RE.findall(frage) if len(w) >= 3}
    stopp = {"wer", "was", "wo", "wie", "mit", "war", "hat", "und", "der", "die", "das", "den", "dem", "von", "fuer", "über", "ueber", "beim", "eine", "einen", "welches", "welche", "welcher", "thema", "verbindet", "selben", "demselben"}
    such = woerter - stopp
    if not such:
        return []
    bewertet: List[Tuple[int, str]] = []
    for f in fakten:
        text = str(f.get("text") or "")
        klein = text.lower()
        treffer = sum(1 for w in such if w in klein)
        if treffer > 0:
            bewertet.append((treffer, text))
    bewertet.sort(key=lambda x: x[0], reverse=True)
    return [t for _, t in bewertet[:3]]


def messen_gegen_wortsuche(
    fragenliste: Sequence[Dict[str, Any]],
    fakten: Sequence[Dict[str, str]],
    graph: BeziehungenGraph,
) -> Dict[str, Any]:
    """Misst flache Wortsuche gegen den SQLite-Beziehungsgraph auf derselben Fragenliste.

    Jeder Eintrag in `fragenliste` enthaelt:
    - `frage`: Fragetext
    - `art`: "1-hop" | "2-hop" | "negativ"
    - `erwartet`: erwarteter Zielbegriff (oder `None` bei Negativfragen)
    """
    flach_ok = 0
    graph_ok = 0
    zwei_hop_flach = 0
    zwei_hop_graph = 0
    zwei_hop_gesamt = 0
    mit_fundstelle = 0
    positiv_gesamt = 0
    details: List[Dict[str, Any]] = []

    t0 = time.perf_counter()
    for eintrag in fragenliste:
        frage = str(eintrag["frage"])
        art = str(eintrag.get("art") or "1-hop")
        erwartet = eintrag.get("erwartet")

        flach_texte = _wortsuche_flach(frage, fakten)
        g_res = graph.frage_beantworten(frage, max_tiefe=2)
        graph_namen = [t["knoten"]["name"] for t in g_res["treffer"]]

        if erwartet is None:
            f_passt = len(flach_texte) == 0
            g_passt = len(graph_namen) == 0
        else:
            positiv_gesamt += 1
            ziel_kl = _norm(erwartet)
            f_passt = any(ziel_kl in _norm(t) for t in flach_texte)
            g_passt = any(ziel_kl == _norm(n) or ziel_kl in _norm(n) for n in graph_namen)
            if g_passt and g_res["fundstellen"]:
                mit_fundstelle += 1

        flach_ok += int(f_passt)
        graph_ok += int(g_passt)
        if art == "2-hop":
            zwei_hop_gesamt += 1
            zwei_hop_flach += int(f_passt)
            zwei_hop_graph += int(g_passt)

        details.append({
            "frage": frage,
            "art": art,
            "erwartet": erwartet,
            "flach_ok": f_passt,
            "graph_ok": g_passt,
            "fundstellen": len(g_res["fundstellen"]),
        })

    dauer_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    gesamt = max(1, len(fragenliste))
    dauer_je_frage_ms = round(dauer_ms / gesamt, 2)
    return {
        "gesamt": len(fragenliste),
        "flach_treffer": flach_ok,
        "graph_treffer": graph_ok,
        "flach_quote": round(flach_ok / gesamt, 3),
        "graph_quote": round(graph_ok / gesamt, 3),
        "zwei_hop_gesamt": zwei_hop_gesamt,
        "zwei_hop_flach": zwei_hop_flach,
        "zwei_hop_graph": zwei_hop_graph,
        "fundstellen_abdeckung": round(mit_fundstelle / max(1, positiv_gesamt), 3),
        "dauer_ms": dauer_ms,
        "dauer_je_frage_ms": dauer_je_frage_ms,
        "sqlite_reicht": dauer_je_frage_ms < 250.0 and graph_ok >= flach_ok,
        "details": details,
    }


# ---------------------------------------------------------------- Rein lesende Abfrage-Helfer (#814 Teil 3b)


def _ro_verbinden(db_pfad: Path) -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{db_pfad.resolve()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def _hat_graph_tabellen(con: sqlite3.Connection) -> bool:
    rows = con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name IN ('graph_knoten', 'graph_kanten')"
    ).fetchall()
    return len(rows) == 2


def graph_status_lesen(db_pfad: Optional[Union[str, Path]]) -> Dict[str, Any]:
    """Liest die Graph-Statistik streng lesend, ohne eine fehlende DB anzulegen."""
    if not db_pfad:
        return {"vorhanden": False, "knoten": 0, "kanten_aktiv": 0, "kanten_ueberholt": 0}
    pfad = Path(db_pfad)
    if not pfad.is_file():
        return {"vorhanden": False, "knoten": 0, "kanten_aktiv": 0, "kanten_ueberholt": 0}
    try:
        with _ro_verbinden(pfad) as con:
            if not _hat_graph_tabellen(con):
                return {"vorhanden": True, "knoten": 0, "kanten_aktiv": 0, "kanten_ueberholt": 0}
            knoten = con.execute("SELECT COUNT(*) FROM graph_knoten").fetchone()[0]
            kanten_aktiv = con.execute("SELECT COUNT(*) FROM graph_kanten WHERE ueberholt = 0").fetchone()[0]
            kanten_alt = con.execute("SELECT COUNT(*) FROM graph_kanten WHERE ueberholt = 1").fetchone()[0]
    except sqlite3.Error:
        return {"vorhanden": False, "knoten": 0, "kanten_aktiv": 0, "kanten_ueberholt": 0}
    return {
        "vorhanden": True,
        "knoten": int(knoten),
        "kanten_aktiv": int(kanten_aktiv),
        "kanten_ueberholt": int(kanten_alt),
    }


def graph_suchen_lesen(
    db_pfad: Optional[Union[str, Path]],
    frage: str,
    *,
    max_tiefe: int = 2,
    limit: int = 12,
) -> Dict[str, Any]:
    """Sucht 1- bis 3-Hop-Verbindungen streng lesend, ohne eine fehlende DB anzulegen."""
    if not db_pfad:
        return {"vorhanden": False, "erkannte_knoten": [], "treffer": [], "fundstellen": []}
    pfad = Path(db_pfad)
    if not pfad.is_file():
        return {"vorhanden": False, "erkannte_knoten": [], "treffer": [], "fundstellen": []}
    try:
        with _ro_verbinden(pfad) as con:
            if not _hat_graph_tabellen(con):
                return {"vorhanden": True, "erkannte_knoten": [], "treffer": [], "fundstellen": []}
    except sqlite3.Error:
        return {"vorhanden": False, "erkannte_knoten": [], "treffer": [], "fundstellen": []}

    graph = BeziehungenGraph.__new__(BeziehungenGraph)
    graph.db_pfad = pfad
    graph._nur_lesend = True
    ergebnis = graph.frage_beantworten(frage, max_tiefe=max_tiefe, limit=limit)
    return {"vorhanden": True, **ergebnis}


# ---------------------------------------------------------------- Idempotenter Import aus beziehungen.jsonl (#814 Teil 3c)


def _person_label(eintrag: Any, *, nur_bestaetigte: bool) -> Optional[str]:
    if not isinstance(eintrag, dict):
        return None
    name = " ".join(str(eintrag.get("name") or "").strip().split())
    kennung = " ".join(str(eintrag.get("kennung") or "").strip().split())
    bestaetigt = bool(eintrag.get("bestaetigt"))
    if bestaetigt and name:
        return name
    if nur_bestaetigte:
        return None
    return name or kennung or None


def beziehungen_jsonl_importieren(
    db_pfad: Union[str, Path],
    jsonl_pfad: Union[str, Path],
    *,
    nur_bestaetigte: bool = False,
    max_zeilen: int = 50_000,
) -> Dict[str, Any]:
    """Importiert belegte Aussagen aus ``beziehungen.jsonl`` idempotent in ``graph_knoten``/``graph_kanten``.

    Kein Netz, kein LLM-Aufruf, eine einzelne SQLite-Transaktion. Fehlt ``jsonl_pfad``,
    wird keine Datenbankdatei angelegt.
    """
    quelle = Path(jsonl_pfad)
    if not quelle.is_file():
        return {
            "ok": False,
            "grund": "datei_fehlt",
            "gelesen": 0,
            "defekt": 0,
            "knoten_neu": 0,
            "kanten_neu": 0,
        }

    graph = BeziehungenGraph(db_pfad)
    vorher = graph.statistik()
    gelesen = 0
    defekt = 0
    jetzt = _jetzt_iso()
    limit_zeilen = max(1, int(max_zeilen))

    with graph._verbinden() as con:
        knoten_cache: Dict[Tuple[str, str], int] = {
            (str(r["typ"]), str(r["norm_name"])): int(r["id"])
            for r in con.execute("SELECT id, typ, norm_name FROM graph_knoten").fetchall()
        }

        def _sichere_knoten(typ: str, name: str) -> Optional[int]:
            sauber = " ".join(str(name or "").strip().split())
            if not sauber:
                return None
            norm = _norm(sauber)
            key = (typ, norm)
            if key in knoten_cache:
                return knoten_cache[key]
            con.execute(
                "INSERT OR IGNORE INTO graph_knoten (typ, name, norm_name, erstellt_am) VALUES (?, ?, ?, ?)",
                (typ, sauber, norm, jetzt),
            )
            row = con.execute(
                "SELECT id FROM graph_knoten WHERE typ = ? AND norm_name = ?",
                (typ, norm),
            ).fetchone()
            if row is None:
                return None
            kid = int(row["id"])
            knoten_cache[key] = kid
            return kid

        def _sichere_kante(
            von_id: Optional[int],
            zu_id: Optional[int],
            relation: str,
            fundstelle: str,
            zeit: Optional[str],
        ) -> None:
            if von_id is None or zu_id is None or von_id == zu_id:
                return
            rel = _norm(relation)
            if not rel or not fundstelle:
                return
            con.execute(
                """
                INSERT OR IGNORE INTO graph_kanten
                    (von_id, zu_id, relation, fundstelle, zeit, ueberholt, erstellt_am)
                VALUES (?, ?, ?, ?, ?, 0, ?)
                """,
                (von_id, zu_id, rel, fundstelle, zeit, jetzt),
            )

        with quelle.open("r", encoding="utf-8") as fh:
            for zeilen_nr, roh in enumerate(fh, 1):
                if gelesen >= limit_zeilen:
                    break
                text = roh.strip()
                if not text:
                    continue
                gelesen += 1
                try:
                    eintrag = json.loads(text)
                except ValueError:
                    defekt += 1
                    continue
                if not isinstance(eintrag, dict):
                    defekt += 1
                    continue

                anlass = " ".join(str(eintrag.get("anlass_id") or eintrag.get("ereignis_kennung") or "").strip().split())
                if not anlass:
                    defekt += 1
                    continue
                datum = " ".join(str(eintrag.get("datum") or "").strip().split()) or None
                unterart = _norm(eintrag.get("unterart") or "beziehung") or "beziehung"
                relation = f"beziehung_{unterart}"
                fundstelle = f"beziehungen.jsonl:{zeilen_nr}"

                ereignis_id = _sichere_knoten("ereignis", anlass)
                thema = " ".join(str(eintrag.get("thema") or "").strip().split())
                if thema:
                    thema_id = _sichere_knoten("thema", thema)
                    _sichere_kante(ereignis_id, thema_id, "hat_thema", fundstelle, datum)
                kategorie = " ".join(str(eintrag.get("kategorie") or "").strip().split())
                if kategorie and _norm(kategorie) != _norm(thema):
                    kat_id = _sichere_knoten("thema", kategorie)
                    _sichere_kante(ereignis_id, kat_id, "kategorie", fundstelle, datum)

                personen = eintrag.get("personen")
                if isinstance(personen, list):
                    for p in personen:
                        label = _person_label(p, nur_bestaetigte=nur_bestaetigte)
                        if label:
                            pid = _sichere_knoten("person", label)
                            _sichere_kante(pid, ereignis_id, relation, fundstelle, datum)

    nachher = graph.statistik()
    return {
        "ok": True,
        "gelesen": gelesen,
        "defekt": defekt,
        "knoten_neu": max(0, nachher["knoten"] - vorher["knoten"]),
        "kanten_neu": max(0, nachher["kanten_aktiv"] - vorher["kanten_aktiv"]),
        "gesamt": nachher,
    }
