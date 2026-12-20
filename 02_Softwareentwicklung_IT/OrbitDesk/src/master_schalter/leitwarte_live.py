"""Lokale Aktivität auf der zuletzt geladenen Projektbelegung (#297)."""
from __future__ import annotations

from datetime import datetime, timezone
import re
import threading
import time

from . import chat_inspektor, leitwarte_aktivitaet as la, leitwarte_bindung as lb

_PROGRAMME = {"codex": "Codex", "claude": "Claude", "agy": "Antigravity"}
_TEXTE = {**la.TEXTE, "werkzeug": "nutzt ein Werkzeug", "arbeitet": "arbeitet",
          "lesen": "liest Dateien", "review": "prüft", "pausiert": "pausiert", "beendet": "beendet"}


def gebundene_signale(projekte: set[str]) -> list[dict]:
    """Keine Chatsuche. Hermes und Helfer kommen nur aus dem regulären Boardstand."""
    if not projekte:
        return []
    ergebnis = []
    for thema, h, sid in chat_inspektor.gebundene_sitzungen():
        if (h not in _PROGRAMME or lb.projekt(thema) not in projekte
                or chat_inspektor.ist_sensibles_thema(thema)
                or not re.fullmatch(r"[a-zA-Z0-9_-]{4,150}", sid)):
            continue
        stand = chat_inspektor.agent_ausfuehrungs_status(h, sid, thema=thema)
        if not stand.get("aktiv") and stand.get("status") != "rechnet":
            continue
        datei = la.protokoll_finden(h, sid)
        art = la.letzte_taetigkeit(datei) if datei else None
        zeit = stand.get("zeit", "")
        if datei:
            zeit = datetime.fromtimestamp(datei.stat().st_mtime, timezone.utc).isoformat()
        ergebnis.append(dict(thema=lb.projekt(thema), harness=_PROGRAMME[h], zeit=zeit,
                             cwd=la.arbeitsordner(datei) if datei else "",
                             **(art or {"art": "arbeitet"})))
    return ergebnis


def _zeit(wert) -> str:
    try:
        dt = datetime.fromisoformat(wert)
        return dt.isoformat() if dt.tzinfo else dt.replace(tzinfo=timezone.utc).isoformat()
    except (ValueError, TypeError):
        return ""


def _technisch(eintraege, projekte, namen):
    for a in la.worktree_zuordnen(eintraege, namen):
        thema = lb.projekt(a.get("thema"))
        if thema not in projekte or not a.get("bestaetigt", True):
            continue
        h = a.get("harness")
        if h not in ("Codex", "Claude", "Claude Code", "Antigravity", "Hermes"):
            continue
        art = a.get("art")
        if art not in _TEXTE:
            art = "arbeitet"
        yield dict(thema=thema, harness=h, worktree=a["worktree"], art=art, text=_TEXTE[art],
                   zeit=_zeit(a.get("zeit")), wartet_seit=_zeit(a.get("wartet_seit")))


class Signale:
    """Nur board() darf die externe Quelle anstoßen. Ein lokaler Leser für alle Clients."""

    def __init__(self, board_fn, messen=gebundene_signale, *, uhr=time.monotonic):
        self._board_fn, self._messen, self._uhr = board_fn, messen, uhr
        self._sperre = threading.Lock()
        self._basis = None
        self._basiszeit = self._gemessen = 0.0
        self._bindung = None
        self._signale = []
        self._fehler = False
        self._abruf = ""

    def board(self) -> dict:
        basis = self._board_fn()
        zeit = self._uhr() - (basis.get("stand_alter_s") or 0)
        with self._sperre:
            self._basis, self._basiszeit = basis, zeit
            return self._stand()

    def kurz(self) -> dict | None:
        with self._sperre:
            if self._basis is None:
                return None
            stand = self._stand()
            return {k: stand[k] for k in ("belegungen", "stand_alter_s", "signal_abruf", "signal_fehler")}

    def _stand(self) -> dict:
        basis = self._basis
        projekte = {t for t in basis.get("belegungen", {}) if re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", t)
                    and not chat_inspektor.ist_sensibles_thema(t)}
        bindung = {t: (a.get("worktree"), a.get("branch"), a.get("issue"))
                   for t, a in basis.get("belegungen", {}).items() if t in projekte}
        if self._bindung != bindung or self._uhr() - self._gemessen >= 1:
            try:
                self._signale = self._messen(projekte)
                self._fehler = False
            except Exception:
                self._signale = []
                self._fehler = True
            self._bindung, self._gemessen = bindung, self._uhr()
            self._abruf = datetime.now(timezone.utc).isoformat()
        alter = max(0.0, self._uhr() - self._basiszeit)
        namen = {w["name"] for w in basis.get("worktrees", []) if w.get("name")}
        aktiv = list(_technisch(self._signale, projekte, namen))
        # Die langsamere Quelle liefert nur technische Helfer- und Hermes-Signale mit Originalzeit.
        for a in basis.get("aktivitaet", []):
            if a.get("harness") not in (*_PROGRAMME.values(), "Claude Code", "Hermes"):
                continue
            if a.get("worker") or a.get("harness") == "Hermes":
                if lb.projekt(a.get("thema")) in projekte and not self._fehler:
                    art = a.get("art") if a.get("art") in _TEXTE else "arbeitet"
                    aktiv.append(dict(thema=a["thema"], harness=a["harness"], art=art, text=_TEXTE[art],
                                      zeit=_zeit(a.get("zeit")), wartet_seit=_zeit(a.get("wartet_seit")),
                                      worker=bool(a.get("worker")), worktree=a.get("worktree", "")))
        fehler = [f for f in basis.get("fehler", []) if not str(f).startswith("aktivitaet:")]
        if self._fehler:
            fehler.append("aktivitaet: lokale Messung fehlt")
        stand = dict(basis, aktivitaet=aktiv, stand_alter_s=round(alter, 1), signal_abruf=self._abruf,
                     signal_fehler=self._fehler, fehler=fehler)
        stand["belegungen"] = {k: v for k, v in lb.belegungen(stand).items() if k in projekte}
        return stand
