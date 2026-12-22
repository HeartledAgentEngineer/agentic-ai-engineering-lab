"""Begrenzte Zustellbrücke ExamTrainer → vorhandene gebundene Chats.

Das Ziel steht als separates, allowlist-geprüftes Argument; der Nachrichtentext
kommt ausschließlich als JSON über stdin. Diese Datei legt keine Bindungen an.

Seit #426 eigenständig: Codex, Hermes und Claude laufen über `chat_bruecke.py`
(kopierte Mechanik, kein OrbitDesk-Import). AGY kann direkt oder über den bisherigen OrbitDesk-Adapter senden.
"""
from __future__ import annotations

import contextlib
import inspect
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import chat_bruecke  # noqa: E402


THEMA = "weiterbildung"
ZIELE = {"agy", "claude", "codex", "hermes"}
MAX_EINGABE_BYTES = 48 * 1024
MAX_NACHRICHT_CHARS = 32_000
STATUS = {"zugestellt", "eingereiht", "wartet_auf_sitzungsaktivitaet", "gesperrt", "fehler"}
ANZEIGE = {"agy": "Antigravity (AGY)", "claude": "Claude", "codex": "Codex", "hermes": "Hermes"}


def _orbitdesk_adapter() -> tuple[Any, Any]:
    """Nur noch für AGY (Übergang, #426)."""
    projekt_root = Path(__file__).resolve().parents[3]
    master_src = projekt_root / "OrbitDesk" / "src"
    if not master_src.is_dir():
        master_src = projekt_root / "master-schalter" / "src"
    sys.path.insert(0, str(master_src))
    # Ein Import darf die einzige stdout-Ausgabe, das Ergebnisobjekt, nicht verunreinigen.
    with contextlib.redirect_stdout(sys.stderr):
        from master_schalter import chat_inspektor, chat_nachricht
    return chat_inspektor, chat_nachricht


def _result(ok: bool, status: str, message: str) -> dict[str, Any]:
    safe_status = status if status in STATUS or status == "nicht_bestaetigt" else "fehler"
    clean_message = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(message))[:600]
    return {"ok": bool(ok), "status": safe_status, "meldung": clean_message}


def _adapter_message(result: Any, sitzung_id: str) -> str:
    text = getattr(result, "meldung", "")
    if not isinstance(text, str):
        return "Die Zustellung konnte nicht bestätigt werden."
    if sitzung_id:
        text = text.replace(sitzung_id, "gebundene Sitzung")
    return text[:600]


def zustellen(ziel: str, nachricht: str, *, inspector: Any = None, sender: Any = None) -> dict[str, Any]:
    """Prüft Sensibilität und eindeutige Bindung und nutzt dann den vorhandenen Sender."""
    if ziel not in ZIELE:
        return _result(False, "fehler", "Ungültiges Ziel. Wähle AGY, Claude, Codex oder Hermes.")
    if not isinstance(nachricht, str) or not nachricht.strip() or len(nachricht) > MAX_NACHRICHT_CHARS:
        return _result(False, "fehler", "Die Nachricht ist leer oder überschreitet das Größenlimit.")

    if inspector is None and sender is None and (ziel != "agy" or chat_bruecke.eigene_bindungen() is not None):
        return _zustellen_eigenstaendig(ziel, nachricht)

    if inspector is None or sender is None:
        try:
            inspector, sender = _orbitdesk_adapter()
        except Exception:
            return _result(False, "fehler", "Die vorhandene OrbitDesk-Chat-Schnittstelle ist nicht verfügbar.")

    try:
        if inspector.ist_sensibles_thema(THEMA):
            return _result(False, "gesperrt", "Das Thema ist als sensibel markiert; die Übertragung wurde nicht gestartet.")
        binding = inspector.gebundene_sitzung(THEMA, harness=ziel)
    except Exception:
        return _result(False, "fehler", "Themenstatus oder Chatbindung konnten nicht geprüft werden.")

    if not isinstance(binding, (tuple, list)) or len(binding) != 2:
        return _result(False, "fehler", f"Für {ANZEIGE[ziel]} ist keine eindeutige Sitzung zum Thema Weiterbildung gebunden.")
    harness, sitzung_id = binding
    if harness != ziel or not isinstance(sitzung_id, str) or not sitzung_id.strip():
        return _result(False, "fehler", f"Für {ANZEIGE[ziel]} ist keine gültige eindeutige Sitzung gebunden.")

    if ziel == "claude":
        try:
            if not sender.hat_claude_watch(sitzung_id):
                return _result(False, "fehler", "Für Claude fehlt eine aktive Zustell-Watch. Die App legt sie nicht an.")
        except Exception:
            return _result(False, "fehler", "Der Claude-Watch-Status konnte nicht geprüft werden.")

    try:
        # Als Auftrag annehmen: OrbitDesk führt die Zustellung aus und meldet sofort ihren Stand,
        # statt den Aufrufer auf eine vollständige Agentenantwort warten zu lassen.
        if "hintergrund" in inspect.signature(sender.senden).parameters:
            ergebnis = sender.senden(harness, sitzung_id, THEMA, nachricht, hintergrund=True)
        else:
            # Ältere OrbitDesk-Fassung ohne Auftragsmodus: weiterhin zustellen, nur eben blockierend.
            ergebnis = sender.senden(harness, sitzung_id, THEMA, nachricht)
    except Exception:
        return _result(False, "fehler", f"Die Nachricht konnte an {ANZEIGE[ziel]} nicht übergeben werden.")

    status = getattr(ergebnis, "status", "fehler")
    ok = bool(getattr(ergebnis, "ok", False))
    if status not in STATUS:
        return _result(False, "fehler", f"Der Sender lieferte für {ANZEIGE[ziel]} einen unbekannten Status.")
    message = _adapter_message(ergebnis, sitzung_id)
    return _result(ok, status, message or f"Zustellstatus für {ANZEIGE[ziel]}: {status}.")


def _zustellen_eigenstaendig(ziel: str, nachricht: str) -> dict[str, Any]:
    """Codex/Hermes/Claude ohne OrbitDesk-Code (#426)."""
    try:
        binding = chat_bruecke.gebundene_sitzung(THEMA, ziel)
    except Exception:
        return _result(False, "fehler", "Die Chatbindung konnte nicht geprüft werden.")
    if not binding:
        return _result(False, "fehler", f"Für {ANZEIGE[ziel]} ist keine eindeutige Sitzung zum Thema Weiterbildung gebunden.")
    _harness, sitzung_id = binding
    try:
        if ziel == "agy":
            ergebnis = chat_bruecke.senden_agy(sitzung_id, nachricht)
        elif ziel == "codex":
            ergebnis = chat_bruecke.senden_codex(sitzung_id, nachricht)
        elif ziel == "hermes":
            ergebnis = chat_bruecke.senden_hermes(sitzung_id, nachricht)
        else:
            ergebnis = chat_bruecke.senden_claude(sitzung_id, THEMA, nachricht)
    except Exception:
        return _result(False, "fehler", f"Die Nachricht konnte an {ANZEIGE[ziel]} nicht übergeben werden.")
    meldung = str(ergebnis.get("meldung") or "").replace(sitzung_id, "gebundene Sitzung")
    return _result(bool(ergebnis.get("ok")), str(ergebnis.get("status") or "fehler"), meldung)


def _read_request(stdin: Any) -> dict[str, Any]:
    raw = stdin.read(MAX_EINGABE_BYTES + 1)
    if not isinstance(raw, str) or len(raw.encode("utf-8")) > MAX_EINGABE_BYTES:
        raise ValueError("Eingabe zu groß")
    payload = json.loads(raw)
    if not isinstance(payload, dict) or set(payload) != {"nachricht"}:
        raise ValueError("Ungültige Eingabe")
    return payload


def main(argv: list[str] | None = None, *, stdin: Any = None, stdout: Any = None) -> int:
    if stdin is None and hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
    if stdout is None and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = list(sys.argv[1:] if argv is None else argv)
    input_stream = stdin or sys.stdin
    output_stream = stdout or sys.stdout
    if len(args) != 1 or args[0] not in ZIELE:
        result = _result(False, "fehler", "Ungültiges Ziel. Wähle AGY, Claude, Codex oder Hermes.")
    else:
        try:
            payload = _read_request(input_stream)
            result = zustellen(args[0], payload["nachricht"])
        except (ValueError, json.JSONDecodeError, UnicodeError):
            result = _result(False, "fehler", "Ungültige oder zu große Versand-Eingabe.")
        except Exception:
            result = _result(False, "fehler", "Die Frage-an-KI-Brücke konnte nicht ausgeführt werden.")
    output_stream.write(json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n")
    output_stream.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
