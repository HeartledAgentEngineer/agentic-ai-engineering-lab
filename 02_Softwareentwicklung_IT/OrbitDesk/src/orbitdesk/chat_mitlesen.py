"""Laufenden Chat eines Projekts mitlesen (#360) und ihm schreiben (#371).

`stand` liest nur. `senden` schickt eine Nachricht über den vorhandenen Weg (`chat_nachricht`) an genau den
gezeigten Chat, nur auf ausdrückliches Absenden. Die Sitzung stammt ausschließlich aus der
registrierten Bindung des Themas (`chat_inspektor.gebundene_sitzungen`); der Aufrufer kann keine Sitzungs-ID
vorgeben. Von Werkzeugen erscheint nur der Name, nie Eingabe oder Ausgabe, denn dort können Schlüssel und
Pfade stehen. Eingeschobene Systemtexte fehlen ebenfalls. Gedanken kommen als eigene Rolle mit, soweit das Programm sie
lesbar speichert (Claude Code, bei Codex die Zusammenfassung), und erscheinen eingeklappt (#436). Sensible Themen liefern keinen Inhalt.
"""
from __future__ import annotations

import hashlib
import threading
from dataclasses import dataclass
import itertools
import json
import re
import sqlite3
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import ack, chat_discovery, chat_inspektor, chat_nachricht, leitwarte_aktivitaet, leitwarte_bindung

BEITRAEGE_MAX = 80
TEXT_MAX = 4000
BILD = "🖼 Bild angehängt"
NACHRICHT_MAX = 2000
PROGRAMME = ("claude", "codex", "agy", "hermes")
SENSIBEL = "Sensibles Thema. Der Inhalt bleibt bei Hermes."
KEIN_CHAT = "Kein Chat für dieses Projekt registriert."
ZEILEN_MAX = 3000   # Obergrenze je Abruf, falls eine Sitzung lange nur Werkzeuge benutzt

_SYSTEMTEXT = re.compile(r"<(system-reminder|environment_context|user_instructions|permissions instructions|"
                         r"task-notification|local-command-[a-z]+|command-[a-z]+)\b[^>]*>.*?</\1>", re.S)
_PFADE: dict[tuple[str, str], Path] = {}   # gefundene Protokolle; die Suche kostet sonst je Abruf rund 0,4 s
_SITZUNG = re.compile(r"[A-Za-z0-9_-]{4,150}")


def _text(wert: Any) -> str:
    return _SYSTEMTEXT.sub("", wert if isinstance(wert, str) else "").strip()   # nie Listen oder Objekte ausgeben


def _kurz(text: str) -> str:
    """Erst nach dem Lesen kürzen: Der Filter der Übergabe (#279) braucht den ganzen Text."""
    return text if len(text) <= TEXT_MAX else text[:TEXT_MAX].rstrip() + " …"


def _zwischenruf(anhang: Any) -> Iterator[tuple[str, str]]:
    """Nachricht des Nutzers, während Claude arbeitet (#436). Automatische Meldungen liegen im selben Format, tragen aber
    eine andere Art oder Herkunft und bleiben draußen."""
    if not isinstance(anhang, dict) or anhang.get("type") != "queued_command" or anhang.get("commandMode") != "prompt":
        return
    herkunft = anhang.get("origin")
    if herkunft is not None and (not isinstance(herkunft, dict) or herkunft.get("kind") != "human"):
        return
    inhalt = anhang.get("prompt")
    for block in [{"type": "text", "text": inhalt}] if isinstance(inhalt, str) else inhalt if isinstance(inhalt, list) else []:
        if isinstance(block, dict) and block.get("type") == "text":
            yield "nutzer", _text(block.get("text"))
        elif isinstance(block, dict) and block.get("type") == "image":
            yield "nutzer", BILD


def _claude(obj: dict) -> Iterator[tuple[str, str]]:
    if obj.get("type") == "attachment" and not obj.get("isSidechain"):
        yield from _zwischenruf(obj.get("attachment"))
        return
    msg = obj.get("message")
    if obj.get("type") not in ("user", "assistant") or not isinstance(msg, dict) or obj.get("isMeta") or obj.get("isSidechain"):
        return
    rolle = "agent" if obj["type"] == "assistant" else "nutzer"
    inhalt = msg.get("content")
    for block in [{"type": "text", "text": inhalt}] if isinstance(inhalt, str) else inhalt or []:
        if isinstance(block, dict) and block.get("type") == "text":
            yield rolle, _text(block.get("text"))
        elif isinstance(block, dict) and block.get("type") == "image" and rolle == "nutzer":
            yield rolle, BILD
        elif isinstance(block, dict) and block.get("type") == "thinking" and rolle == "agent":
            yield "gedanke", _text(block.get("thinking"))
        elif isinstance(block, dict) and block.get("type") == "tool_use":
            yield "werkzeug", str(block.get("name") or "Werkzeug")


def _codex(obj: dict) -> Iterator[tuple[str, str]]:
    nutz = obj.get("payload")
    if obj.get("type") != "response_item" or not isinstance(nutz, dict):
        return
    if nutz.get("type") == "message" and nutz.get("role") in ("user", "assistant"):
        text = _text(ack._text(nutz.get("content")))
        if not text.startswith("# AGENTS.md instructions"):
            yield ("agent" if nutz["role"] == "assistant" else "nutzer"), text
    elif nutz.get("type") == "reasoning" and isinstance(nutz.get("summary"), list):
        for teil in nutz["summary"]:
            if isinstance(teil, dict):
                yield "gedanke", _text(teil.get("text"))
    elif nutz.get("type") in ("function_call", "custom_tool_call", "local_shell_call"):
        yield "werkzeug", str(nutz.get("name") or "shell")


def _ohne_huelle(text: str) -> str:
    """#587: Antigravity umhüllt die Nachricht mit eigenen Angaben. Übrig bleibt, was der Nutzer geschrieben hat."""
    innen = re.search(r"<USER_REQUEST>(.*?)(?:</USER_REQUEST>|\Z)", text, re.S)
    text = innen.group(1) if innen else text
    return re.sub(r"<(ADDITIONAL_METADATA|USER_SETTINGS_CHANGE)>.*?(?:</\1>|\Z)", "", text, flags=re.S).strip()


def _antigravity(obj: dict) -> Iterator[tuple[str, str]]:
    if obj.get("type") == "USER_INPUT":
        yield "nutzer", _ohne_huelle(_text(obj.get("content")))
    elif obj.get("type") == "PLANNER_RESPONSE":
        yield "agent", _text(obj.get("content"))
        for aufruf in obj.get("tool_calls") or []:
            if isinstance(aufruf, dict):
                yield "werkzeug", str(aufruf.get("name") or "Werkzeug")


_LESER = {"claude": _claude, "codex": _codex, "agy": _antigravity}


def _datei(harness: str, sitzung: str) -> Path | None:
    if harness == "agy":
        pfad = (Path.home() / ".gemini" / "antigravity" / "brain" / sitzung / ".system_generated" / "logs" / "transcript.jsonl")
        return pfad if pfad.is_file() else None
    bekannt = _PFADE.get((harness, sitzung))
    if bekannt is not None and bekannt.is_file():
        return bekannt
    gefunden = leitwarte_aktivitaet.protokoll_finden(harness, sitzung)
    if gefunden is not None:
        _PFADE[(harness, sitzung)] = gefunden
    return gefunden


def _aus_datei(harness: str, datei: Path) -> list[dict[str, str]]:
    """Beiträge vom Dateiende her, Ergebnis in Lesereihenfolge; Werkzeugschritte in Folge werden eine Zeile."""
    rueckwaerts: list[dict[str, str]] = []
    for roh in itertools.islice(chat_inspektor._zeilen_rueckwaerts(datei), ZEILEN_MAX):
        try:
            obj = json.loads(roh)
        except ValueError:
            continue
        if not isinstance(obj, dict):
            continue
        zeit = str(obj.get("timestamp") or obj.get("created_at") or "")
        for rolle, text in reversed(list(_LESER[harness](obj))):
            if not text:
                continue
            if rolle == "werkzeug" and rueckwaerts and rueckwaerts[-1]["rolle"] == "werkzeug":
                rueckwaerts[-1]["text"] = text + ", " + rueckwaerts[-1]["text"]
            else:
                rueckwaerts.append({"rolle": rolle, "text": _kurz(text), "zeit": zeit})
        if len(rueckwaerts) > BEITRAEGE_MAX:
            break
    return rueckwaerts[:BEITRAEGE_MAX][::-1]


def _aus_hermes(sitzung: str) -> list[dict[str, str]]:
    pfad = chat_discovery.hermes_db_pfad()
    if not pfad.exists():
        return []
    con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True)
    try:
        zeilen = con.execute("SELECT role, content, timestamp FROM messages WHERE session_id = ? "
                             "AND role IN ('user', 'assistant') ORDER BY id DESC LIMIT ?", (sitzung, BEITRAEGE_MAX)).fetchall()
    finally:
        con.close()
    return [{"rolle": "agent" if r == "assistant" else "nutzer", "text": _kurz(_text(c)), "zeit": _zeit(t)}
            for r, c, t in reversed(zeilen) if _text(c)]


def _zeit(wert: Any) -> str:
    try:
        return datetime.fromtimestamp(float(wert), timezone.utc).isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return str(wert or "")


class NichtGesendet(Exception):
    """Feste, für die Anzeige geeignete Meldung; es wurde nichts gesendet."""


def _chats_finden(thema: str, harness: str) -> list[tuple] | str:
    """Registrierte Chats des Projekts, jeder einmal, oder der Grund, warum keiner gezeigt wird."""
    ziel = leitwarte_bindung.projekt(thema)
    if not ziel or chat_inspektor.ist_sensibles_thema(thema) or chat_inspektor.ist_sensibles_thema(ziel):
        return SENSIBEL
    kandidaten: list[tuple] = []
    for name in sorted({thema} | leitwarte_bindung.signal_themen({ziel})):
        if chat_inspektor.ist_sensibles_thema(name):
            continue
        for _t, h, sid in chat_inspektor.gebundene_sitzungen(name, harness=harness or None):
            if not _SITZUNG.fullmatch(sid):
                continue
            datei = _datei(h, sid) if h in _LESER else None
            try:
                info = datei.stat() if datei else None
            except OSError:
                info = None
            if (info or h == "hermes") and not any((k[1], k[2]) == (h, sid) for k in kandidaten):
                kandidaten.append((info.st_mtime if info else 0.0, h, sid, datei, name, info.st_size if info else 0))
    if not kandidaten:
        return KEIN_CHAT
    return kandidaten


def ziel_waehlen(chats: list[tuple], thema: str) -> tuple:
    """Der zuletzt geschriebene Chat, wobei ein Chat des Projekts selbst vor dem eines mitgezählten Nebenthemas kommt (#600)."""
    return max([c for c in chats if c[4] == thema] or chats, key=lambda c: c[0])


def _chat_finden(thema: str, harness: str) -> tuple | str:
    """Der zuletzt geschriebene davon."""
    chats = _chats_finden(thema, harness)
    return chats if isinstance(chats, str) else max(chats, key=lambda k: k[0])


_VERSAND = {
    "wartet_auf_weckung": "In der Warteschlange. Codex konnte den Chat nicht aufwecken. Bitte nicht erneut senden.",
    "zugestellt": "Angekommen.",
    "danach": "Eingereiht. Der Chat liest sie, sobald er mit dem laufenden Schritt fertig ist.",
    "eingereiht": "Eingereiht. Der Agent liest sie bei seinem nächsten Schritt.",
    "wartet_auf_sitzungsaktivitaet": "Gespeichert. Der Agent liest sie, sobald in dieser Sitzung wieder etwas passiert.",
}


@dataclass
class _Quittung:
    zeit: datetime
    status: str
    vergleich: bytes
    geprueft: str = ""


# Flüchtig, keine zweite Kopie der Unterhaltung. Ein Eintrag je Ziel, auch bei mehreren Browserfenstern.
_quittungen: dict[tuple[str, str], _Quittung] = {}
_sperre = threading.Lock()
_CODEX = {
    "danach": _VERSAND["danach"],
    "eingereiht": "In der Warteschlange · Eingang bei Codex noch offen.",
    "im_lauf": "Im laufenden Schritt angekommen.",
    "angekommen": "Im Codex-Chat angekommen · Bearbeitung noch nicht bestätigt.",
    "wartet_auf_weckung": _VERSAND["wartet_auf_weckung"],
    "zurueckgezogen": "Zurückgezogen. Die Nachricht wurde nicht an den Chat gesendet.",
    "unklar": "Zustellung unklar. Vor erneutem Senden bitte den Chat prüfen.",
}


def _abdruck(text: str) -> bytes:
    return hashlib.sha256(text.strip().encode("utf-8")).digest()


def _eingang(datei: Path, beleg: _Quittung) -> bool:
    for roh in itertools.islice(chat_inspektor._zeilen_rueckwaerts(datei), ZEILEN_MAX):
        try:
            obj = json.loads(roh)
            if not isinstance(obj, dict):
                continue
            zeit = datetime.fromisoformat(str(obj.get("timestamp")))
            if zeit.tzinfo is None:
                continue
            if zeit < beleg.zeit:
                break  # Rückwärts im zeitlich sortierten Protokoll, ältere Nachrichten zählen nie.
        except ValueError:
            continue
        text = chat_nachricht._rollout_nutzertext(obj)
        if text and _abdruck(text) == beleg.vergleich:
            return True
    return False


def _codex_stand(name: str, sid: str, datei: Path, marke: str) -> dict[str, str] | None:
    wartend = chat_nachricht.codex_wartend_stand(sid)
    if wartend is not None:
        return wartend
    with _sperre:
        beleg = _quittungen.get((name, sid))
    if not beleg:
        return None
    if beleg.vergleich and beleg.geprueft != marke and beleg.status not in ("angekommen", "im_lauf", "zurueckgezogen"):
        try:
            angekommen = _eingang(datei, beleg)
        except OSError:
            pass  # Den nächsten Abruf erneut prüfen.
        else:
            with _sperre:
                if angekommen:
                    beleg.status = "angekommen"
                beleg.geprueft = marke
    with _sperre:
        aktuell = _quittungen.get((name, sid))
        if aktuell:
            return {"status": aktuell.status, "zeit": aktuell.zeit.isoformat(), "meldung": _CODEX[aktuell.status]}
    return None


def _ziel(thema: str, harness: str, sitzung: str) -> tuple:
    chats = _chats_finden(thema, harness)
    if isinstance(chats, str):
        raise NichtGesendet(chats)
    chat = ziel_waehlen(chats, thema)      # dieselbe Wahl wie in der Anzeige
    if chat[2] != sitzung:
        raise NichtGesendet("Der Chat hat inzwischen gewechselt. Nichts gesendet. Bitte die neue Anzeige prüfen.")
    return chat


def vorziehen(thema: Any, harness: Any, sitzung: Any, nachricht: Any) -> dict[str, Any]:
    """#843, #927: Eine mit „Danach“ eingereihte Nachricht doch sofort in den Lauf geben. Es bleibt dieselbe Nachricht."""
    if not all(isinstance(w, str) for w in (thema, harness, sitzung, nachricht)):
        raise NichtGesendet("Ungültige Eingabe.")
    chat = _ziel(thema, harness, sitzung)
    if chat[1] == "codex":
        geklappt, status, meldung = chat_nachricht.codex_vorziehen(chat[2], nachricht)
        if geklappt is None:
            raise NichtGesendet(meldung)
        if not geklappt:
            raise NichtGesendet(meldung)
        with _sperre:
            alt = _quittungen.get((chat[4], chat[2]))
            if alt:
                alt.status = status
        return {"ok": True, "status": status, "meldung": meldung}
    geklappt = chat_nachricht.vorziehen(chat[2], nachricht) if chat[1] == "claude" else None
    if geklappt is None:
        raise NichtGesendet("Das ging gerade nicht. Oben steht, ob der Chat die Nachricht schon geholt hat.")
    if not geklappt:
        raise NichtGesendet("Die Nachricht ist schon beim Chat.")
    return {"ok": True, "status": "eingereiht", "meldung": _VERSAND["eingereiht"]}


def zurueckziehen(thema: Any, harness: Any, sitzung: Any, nachricht: Any) -> dict[str, Any]:
    """#927: Eine noch wartende Nachricht zurückziehen, bevor sie den Chat erreicht."""
    if not all(isinstance(w, str) for w in (thema, harness, sitzung, nachricht)):
        raise NichtGesendet("Ungültige Eingabe.")
    chat = _ziel(thema, harness, sitzung)
    if chat[1] == "codex":
        ergebnis = chat_nachricht.codex_zurueckziehen(chat[2], nachricht)
        if ergebnis == "zurueckgezogen":
            with _sperre:
                _quittungen[chat[4], chat[2]] = _Quittung(datetime.now(timezone.utc), "zurueckgezogen", b"")
            return {"ok": True, "status": "zurueckgezogen", "meldung": _CODEX["zurueckgezogen"]}
        if ergebnis == "bereits_zurueckgezogen":
            raise NichtGesendet("Die Nachricht wurde bereits zurückgezogen.")
        if ergebnis == "schon_beim_chat":
            raise NichtGesendet("Die Nachricht ist schon beim Chat.")
        raise NichtGesendet("Das ging gerade nicht. Oben steht, ob der Chat die Nachricht schon geholt hat.")
    geklappt = chat_nachricht.zurueckziehen(chat[2], nachricht) if chat[1] == "claude" else None
    if geklappt is None:
        raise NichtGesendet("Das ging gerade nicht. Oben steht, ob der Chat die Nachricht schon geholt hat.")
    if not geklappt:
        raise NichtGesendet("Die Nachricht ist schon beim Chat.")
    return {"ok": True, "status": "zurueckgezogen", "meldung": _CODEX["zurueckgezogen"]}


def senden(thema: Any, harness: Any, sitzung: Any, text: Any, wann: Any = "", bild: Any = None) -> dict[str, Any]:
    """Nachricht an den gezeigten Chat. `sitzung` dient nur dem Abgleich, das Ziel kommt immer aus der Bindung."""
    if wann not in ("", chat_nachricht.SOFORT, chat_nachricht.DANACH):
        raise NichtGesendet("Ungültige Eingabe.")
    if not all(isinstance(w, str) for w in (thema, harness, sitzung, text)):
        raise NichtGesendet("Ungültige Eingabe.")
    if not (text.strip() or bild) or len(text) > NACHRICHT_MAX or "\0" in text:
        raise NichtGesendet("Bitte eine Nachricht mit höchstens 2.000 Zeichen eingeben.")
    _mtime, h, sid, _pfad, name, _groesse = _ziel(thema, harness, sitzung)
    inhalt_text = text.strip()
    if bild:      # #839
        from . import bilder
        if h not in bilder.KANN_BILDER:
            raise NichtGesendet("Dieses Programm kann hier noch keine Bilder ansehen. Nichts gesendet.")
        try:
            inhalt_text = bilder.text_mit_bild(inhalt_text, bilder.ablegen(bilder.pruefen(bild)))
        except bilder.BildFehler as fehler:
            raise NichtGesendet(str(fehler)) from None
    beleg = _Quittung(datetime.now(timezone.utc), "unklar", b"")

    def merken(inhalt: str) -> None:
        beleg.vergleich = _abdruck(inhalt)

    try:
        erg = chat_nachricht.senden(h, sid, name, inhalt_text, praefix="OrbitDesk", als_user=True, regeln=False,
                                    hintergrund=True, codex_beleg=merken if h == "codex" else None,
                                    **({"wann": wann or chat_nachricht.SOFORT} if h in ("claude", "codex") else {}))
        ok, status = erg.ok, erg.status
    except Exception:  # noqa: BLE001 - nach dem Aufruf ist offen, ob etwas ankam
        ok, status = False, "unklar"
    if h == "codex":
        if ok:
            if status == "zugestellt":
                beleg.status = "angekommen"
            elif status in _CODEX:
                beleg.status = status
        with _sperre:
            alt = _quittungen.get((name, sid))
            if not alt or alt.zeit <= beleg.zeit:
                _quittungen[name, sid] = beleg
            if len(_quittungen) > 64:
                del _quittungen[min(_quittungen, key=lambda k: _quittungen[k].zeit)]
        return {"ok": beleg.status != "unklar", "status": beleg.status, "meldung": _CODEX[beleg.status],
                "zeit": beleg.zeit.isoformat(), **({"id": erg.nachricht_id} if ok and getattr(erg, "nachricht_id", "") else {})}
    if ok and h == "claude" and wann == chat_nachricht.DANACH and status == "eingereiht":
        status = "danach"
    if ok and status in _VERSAND:
        return {"ok": True, "status": status, "meldung": _VERSAND[status]}
    return {"ok": False, "status": "unklar", "meldung": "Zustellung nicht bestätigt. Bitte im Chat nachsehen, bevor du erneut sendest."}


def kopf(chat: tuple) -> dict[str, Any]:
    """Zustand eines Chats ohne seinen Inhalt, für das Schreibfeld im Projektverlauf (#600)."""
    mtime, h, sid, datei, name, groesse = chat
    aus = {"harness": h, "sitzung": sid, "zeit": _zeit(mtime) if mtime else "",
           "status": str(chat_inspektor.agent_ausfuehrungs_status(h, sid, thema=name).get("status") or "")}
    if h == "claude":
        aus["auftrag"] = chat_nachricht.nachricht_stand(sid, protokoll=datei)
    elif h == "codex":
        aus["auftrag"] = _codex_stand(name, sid, datei, f"{sid}:{groesse}:{int(mtime)}")
    return aus


def stand(thema: str, harness: str = "", *, marke: str = "") -> dict[str, Any]:
    """Letzte Beiträge des gebundenen Chats. Mit unveränderter `marke` kommt kein Inhalt zurück."""
    chat = _chat_finden(thema, harness)
    if isinstance(chat, str):
        return {"thema": thema, "harness": "", "sitzung": "", "status": "", "zeit": "", "marke": "", "beitraege": [],
                "grund": chat}
    mtime, h, sid, datei, name, groesse = chat
    status = str(chat_inspektor.agent_ausfuehrungs_status(h, sid, thema=name).get("status") or "")
    if h == "hermes":
        beitraege = _aus_hermes(sid)
        neu = f"{sid}:{len(beitraege)}:{beitraege[-1]['zeit'] if beitraege else ''}"
        zeit = beitraege[-1]["zeit"] if beitraege else ""
    else:
        neu, zeit = f"{sid}:{groesse}:{int(mtime)}", _zeit(mtime)
        beitraege = None
    kopf = {"thema": thema, "harness": h, "sitzung": sid, "status": status, "zeit": zeit, "marke": neu, "grund": ""}
    if h == "claude":       # #425: Wo steckt die letzte Nachricht?
        kopf["auftrag"] = chat_nachricht.nachricht_stand(sid, protokoll=datei)
    elif h == "codex":
        kopf["auftrag"] = _codex_stand(name, sid, datei, neu)
    if marke and marke == neu:
        return dict(kopf, unveraendert=True)
    return dict(kopf, beitraege=beitraege if beitraege is not None else _aus_datei(h, datei))
