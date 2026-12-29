"""
Router: Endpunkte fuer bidirektionalen Voice Mode und Telefon-Agent (Stufe D).

Spezifikation 31.10.2026 / 07.11.2026:
- POST /api/voice/session/start          Startet eine neue Voice- oder Telefon-Session
- GET  /api/voice/session/{session_id}   Liefert Zustand und Metriken
- POST /api/voice/session/{session_id}/interrupt Löst sofortigen Barge-In aus
- POST /api/voice/session/{session_id}/chunk     Verarbeitet einen Audioblock
- POST /api/voice/telephony/webhook      Verarbeitet Telefon-Ereignisse (Call Start/End/DTMF)
- GET  /api/voice/sessions               Liste aktiver Sitzungen
- POST /api/voice/befehl                 Analysiert Freitext auf App-Aktionen
- WS   /api/voice/stream/{session_id}    Bidirektionaler Audio- und Event-Stream
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Dict, List, Optional
from xml.sax.saxutils import escape

from fastapi import APIRouter, HTTPException, Query, Request, Response, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel, Field

from app.router import auth
from app.services import orbi_sonos, pc_bridge_service
from app.services.voice_session import (
    STANDARD_STILLE_MS,
    VoiceSessionState,
    voice_session_manager,
)
from app.services.sprachbefehl_service import analysiere_sprachbefehl

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/voice", tags=["voice"])


class SessionStartRequest(BaseModel):
    mode: str = Field("voice_chat", description="Modus: 'voice_chat', 'car_call' oder 'telephony'")
    caller_id: Optional[str] = Field(None, description="Anrufer-ID oder Telefonnummer")
    vad_sensitivity: float = Field(0.5, ge=0.0, le=1.0, description="VAD-Empfindlichkeit 0.0 - 1.0")
    silence_threshold_ms: int = Field(STANDARD_STILLE_MS, ge=100, le=3000, description="Stille-Schwellenwert in ms")
    car_mode: bool = Field(False, description="Kompakter Auto-/Freisprechmodus")
    conversation_id: Optional[str] = Field(None, description="Ziel-Chat: 'conv_main' oder 'conv_code'")


class PcDelegierenRequest(BaseModel):
    auftrag: str = Field(..., description="Konkrete Aufgabe für den PC-Job")
    ziel_harness: str = Field("auto", description="auto|hermes|codex|claude|agy|orbitdesk")
    thema: str = Field("", description="Optionales Ziel-Projekt")
    aktion: str = Field("auftrag", description="auftrag|wecken|status")


class TelephonyWebhookRequest(BaseModel):
    session_id: str = Field(..., description="Zugehoerige Session-ID")
    event: str = Field(..., description="Ereignis: 'call.start', 'call.speech', 'call.dtmf', 'call.end'")
    payload: Dict[str, Any] = Field(default_factory=dict, description="Zusatzdaten zum Ereignis")


class AudioChunkRequest(BaseModel):
    data_b64: Optional[str] = Field(None, description="Base64-kodierte Audiodaten (PCM 16 Bit / 16 kHz)")
    bytes_count: int = Field(0, description="Anzahl Bytes im Chunk (fuer Metriken)")


class BefehlAnalyseRequest(BaseModel):
    text: str = Field(..., description="Gesprochener oder getippter Freitext zur Aktions-Erkennung")


@router.post("/session/start", status_code=status.HTTP_201_CREATED)
async def start_voice_session(
    req: SessionStartRequest,
    request: Request,
    response: Response,
) -> Dict[str, Any]:
    """Startet eine neue bidirektionale Sprach-, Auto- oder Telefonsitzung."""
    # Notrufnummern-Schutz
    if req.caller_id in ("110", "112", "911"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Notrufnummern duerfen nicht ueber den Agenten geleitet werden.",
        )

    auth.loopback_sitzung_setzen(request, response)
    sess = voice_session_manager.create_session(
        mode=req.mode,
        caller_id=req.caller_id,
        vad_sensitivity=req.vad_sensitivity,
        silence_threshold_ms=req.silence_threshold_ms,
        car_mode=req.car_mode,
        conversation_id=req.conversation_id,
    )
    daten = sess.to_dict()
    daten["ws_path"] = f"/api/voice/stream/{sess.session_id}"
    return daten


@router.get("/session/{session_id}")
async def get_voice_session(session_id: str) -> Dict[str, Any]:
    """Liefert den aktuellen Zustand und Metriken einer Session."""
    sess = voice_session_manager.get_session(session_id)
    if not sess:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"VoiceSession '{session_id}' nicht gefunden.",
        )
    return sess.to_dict()


@router.post("/session/{session_id}/interrupt")
async def interrupt_voice_session(session_id: str) -> Dict[str, Any]:
    """Löst sofortigen Barge-In (Unterbrechung der Sprachausgabe) aus."""
    sess = voice_session_manager.get_session(session_id)
    if not sess:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"VoiceSession '{session_id}' nicht gefunden.",
        )
    res = sess.pipeline.trigger_barge_in()
    return {
        "status": "interrupted",
        "session_id": session_id,
        "new_state": sess.state.value,
        "barge_in_count": sess.barge_in_count,
    }


@router.post("/session/{session_id}/chunk")
async def process_audio_chunk(session_id: str, req: AudioChunkRequest) -> Dict[str, Any]:
    """Verarbeitet einen Audioblock fuer eine Session."""
    sess = voice_session_manager.get_session(session_id)
    if not sess:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"VoiceSession '{session_id}' nicht gefunden.",
        )
    dummy_bytes = b"\x00" * max(req.bytes_count, 320)
    sess.pipeline.ingest_pcm_chunk(dummy_bytes)
    ergebnis = sess.handle_audio_chunk(dummy_bytes)
    return ergebnis


@router.post("/telephony/webhook")
async def telephony_webhook(req: TelephonyWebhookRequest) -> Dict[str, Any]:
    """Empfaengt Telefondienst-Webhooks und aktualisiert die Session."""
    sess = voice_session_manager.get_session(req.session_id)
    if not sess:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"VoiceSession '{req.session_id}' fuer Telephony-Webhook nicht gefunden.",
        )
    res = sess.handle_telephony_event(req.event, req.payload)
    return res


@router.get("/sessions")
async def list_voice_sessions() -> Dict[str, Any]:
    """Liefert alle aktiven Sprach- und Telefonsitzungen."""
    voice_session_manager.cleanup_expired(max_idle_seconds=1800)
    aktive = voice_session_manager.list_active()
    return {
        "count": len(aktive),
        "sessions": aktive,
    }


@router.post("/befehl")
async def sprachbefehl_analysieren(req: BefehlAnalyseRequest) -> Dict[str, Any]:
    """Analysiert Freitext auf App-Aktionen (Navigation, Blaettern, Notizen, Bildgeschichten)."""
    return analysiere_sprachbefehl(req.text)


class OrbiNachrichtRequest(BaseModel):
    text: str
    anfrage_id: Optional[str] = None


@router.get("/pc-kanban")
def pc_kanban():
    """Nur die freigegebenen Karten des PC-Boards abrufen."""
    from app.services.orbit_kanban import board_lesen

    return board_lesen()


@router.get("/orbi-verlauf")
def orbi_verlauf_abrufen(
    nach: str = Query(""),
    limit: int = Query(20, ge=1, le=20),
) -> Dict[str, Any]:
    """Liest den freigegebenen PC-Orbi-Verlauf ueber OrbitDesk-MCP (Issue #271)."""
    from app.services import orbitdesk_mcp as omcp

    try:
        daten = omcp.orbi_verlauf_laden(nach=nach, limit=limit)
    except omcp.OrbitDeskMCPFehler as err:
        status = err.code if err.code in ("einrichten", "offline", "gesperrt") else "fehler"
        return {
            "status": status,
            "meldung": str(err),
            "eintraege": [],
            "weiter": nach,
            "mehr": False,
            "neu_beginnen": False,
            "laeuft": False,
            "vorhanden": None,
        }
    return {
        "status": "ok",
        "eintraege": [
            {"id": e.get("id"), "rolle": e.get("rolle"), "zeit": e.get("zeit"),
             "nur_pc": bool(e.get("nur_pc")), "text": "" if e.get("nur_pc") else e.get("text", "")}
            for e in daten.get("eintraege") or [] if isinstance(e, dict)
        ],
        "weiter": str(daten.get("weiter") or ""),
        "mehr": bool(daten.get("mehr")),
        "neu_beginnen": bool(daten.get("neu_beginnen")),
        "laeuft": bool(daten.get("laeuft")),
        "vorhanden": daten.get("vorhanden"),
    }


@router.post("/orbi-nachricht")
def orbi_nachricht_senden(req: OrbiNachrichtRequest) -> Dict[str, Any]:
    """Sendet eine Nachricht oder Bestaetigung an PC-Orbi ueber OrbitDesk-MCP (Issue #271)."""
    import re
    from app.services import orbitdesk_mcp as omcp

    text = str(req.text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Nachricht darf nicht leer sein.")
    anfrage_id = str(req.anfrage_id or "").strip() or None
    if anfrage_id and not re.fullmatch(r"[A-Za-z0-9_-]{8,64}", anfrage_id):
        raise HTTPException(status_code=400, detail="Ungueltige anfrage_id.")

    try:
        daten = omcp.orbi_fragen(text, anfrage_id=anfrage_id)
    except omcp.OrbitDeskMCPFehler as err:
        status = err.code if err.code in ("einrichten", "offline", "gesperrt", "eingabe") else "fehler"
        return {"status": status, "meldung": str(err)}

    return {
        "status": "ok",
        "antwort": "" if daten.get("nur_pc") else str(daten.get("antwort") or daten.get("text") or daten.get("meldung") or ""),
        "wartet": bool(daten.get("wartet") or daten.get("wartet_auf_bestaetigung")),
        "nur_pc": bool(daten.get("nur_pc")),
        "wiederholt": bool(daten.get("wiederholt")),
    }


@router.get("/pc-jobs")
async def pc_jobs_abfragen(
    erfrischen: bool = Query(True),
    thema: Optional[str] = Query(None),
) -> Dict[str, Any]:
    """Liefert den aktuellen Stand laufender PC-Jobs, Harnesses und Auftraege."""
    daten = await asyncio.to_thread(pc_bridge_service.pc_jobs_status, erfrischen, thema)
    daten["text"] = pc_bridge_service.pc_jobs_text(daten, kurz_fuer_sprache=True)
    return daten


@router.post("/pc-delegieren")
async def pc_job_delegieren(req: PcDelegierenRequest) -> Dict[str, Any]:
    """Delegiert eine Aufgabe per Sprache/Remote an einen PC-Harness oder das Auftragsbuch."""
    try:
        daten = await asyncio.to_thread(
            pc_bridge_service.pc_job_delegieren,
            req.auftrag,
            req.ziel_harness,
            req.thema,
            req.aktion,
        )
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err))
    daten["text"] = pc_bridge_service.delegation_text(daten)
    return daten


@router.post("/telephony/twiml")
async def telephony_twiml(request: Request) -> Response:
    """Erzeugt TwiML-XML fuer Key-authentifizierte Telefonie-Gateways / Proxys."""
    daten: Dict[str, Any] = {}
    try:
        roh = await request.json()
        if isinstance(roh, dict):
            daten = roh
    except Exception:
        try:
            form = await request.form()
            daten = {str(k): str(v) for k, v in form.items()}
        except Exception:
            daten = {}

    caller_id = str(daten.get("caller_id") or daten.get("From") or daten.get("Caller") or "").strip() or None
    if caller_id in ("110", "112", "911"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Notrufnummern duerfen nicht ueber den Agenten geleitet werden.",
        )

    ws_url = str(daten.get("ws_url") or "").strip()
    if ws_url:
        low = ws_url.lower()
        lokal_ws = low.startswith(("ws://127.0.0.1", "ws://localhost"))
        if not low.startswith("wss://") and not lokal_ws:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="ws_url muss wss:// sein.")

    sess = voice_session_manager.create_session(mode="telephony", caller_id=caller_id)
    gruss = str(daten.get("begrueßung") or daten.get("begruessung") or daten.get("greeting") or "Hallo Sebastian, hier ist Orbi. Wie kann ich helfen?")
    teile = ['<?xml version="1.0" encoding="UTF-8"?>', "<Response>", f'<Say language="de-DE">{escape(gruss)}</Say>']
    if ws_url:
        teile.append(f'<Connect><Stream url="{escape(ws_url, {chr(34): "&quot;"})}"/></Connect>')
    teile.append("</Response>")
    return Response(content="\n".join(teile), media_type="application/xml", headers={"X-Voice-Session": sess.session_id})


@router.websocket("/stream/{session_id}")
async def voice_stream_websocket(websocket: WebSocket, session_id: str):
    """Bidirektionaler WebSocket-Stream fuer Audio und Echtzeit-Ereignisse."""
    await websocket.accept()
    sess = voice_session_manager.get_session(session_id)
    if not sess:
        ziel_chat = websocket.query_params.get("conversation_id")
        sess = voice_session_manager.create_session(
            session_id=session_id,
            mode="voice_chat",
            conversation_id=ziel_chat,
        )

    send_lock = asyncio.Lock()

    async def ws_send_json(payload: Dict[str, Any]) -> None:
        async with send_lock:
            try:
                await websocket.send_json(payload)
            except Exception:
                pass

    outbound_task: Optional[asyncio.Task] = None

    async def outbound_sender():
        try:
            while True:
                event = await sess.pipeline.speaker_output_queue.get()
                await ws_send_json(event)
        except asyncio.CancelledError:
            pass

    outbound_task = asyncio.create_task(outbound_sender())

    # S3 (24.11.2026): Solange Orbi verbunden ist, bleibt Sonos leise. Kehrt sofort zurück.
    orbi_sonos.halten(f"orbi:{session_id}", True)
    letzter_ack_state: Optional[str] = None
    try:
        while True:
            message = await websocket.receive()
            if message.get("type") == "websocket.disconnect":
                break
            if "bytes" in message and message["bytes"]:
                audio_chunk = message["bytes"]
                res = sess.handle_audio_chunk(audio_chunk)
                ingest_res = sess.pipeline.ingest_pcm_chunk(audio_chunk)

                if ingest_res.get("barge_in"):
                    # Event 'interrupted' wurde bereits von trigger_barge_in in speaker_output_queue gelegt
                    # und wird vom outbound_sender an den WebSocket gestreamt.
                    letzter_ack_state = sess.state.value
                else:
                    # Gedrosselte ACKs (1. Paket, Zustandswechsel oder alle 10 Pakete = ~5/s statt 50/s)
                    aktueller_state = sess.state.value
                    if (
                        res["total_packets"] == 1
                        or aktueller_state != letzter_ack_state
                        or res["total_packets"] % 10 == 0
                    ):
                        letzter_ack_state = aktueller_state
                        await ws_send_json({
                            "type": "chunk_ack",
                            "total_packets": res["total_packets"],
                            "bytes_received": res["bytes_received"],
                            "state": aktueller_state,
                            "rms_level": sess.pipeline.last_rms_level,
                        })

            elif "text" in message and message["text"]:
                try:
                    data = json.loads(message["text"])
                except Exception:
                    data = {"type": "raw", "text": message["text"]}

                typ = data.get("type")
                if typ == "interrupt":
                    if data.get("grund") == "laut":
                        sess.pipeline.laut_unterbrochen()
                    else:
                        sess.pipeline.trigger_barge_in()
                elif typ == "speech_end":
                    sess.pipeline.flush_speech_segment()
                    await ws_send_json({
                        "type": "speech_end_ack",
                        "state": sess.state.value,
                    })
                elif typ == "utterance_text":
                    text = data.get("text", "")
                    asyncio.create_task(sess.pipeline.process_text_turn(text))
                elif typ == "befehl":
                    text = data.get("text", "")
                    ergebnis = analysiere_sprachbefehl(text)
                    await ws_send_json({
                        "type": "befehl_ergebnis",
                        "data": ergebnis,
                    })
                elif typ == "ping":
                    await ws_send_json({"type": "pong"})
                elif typ == "greet":
                    asyncio.create_task(sess.pipeline.greet())
                elif typ == "config":
                    if isinstance(data.get("car_mode"), bool):
                        sess.car_mode = data["car_mode"]
                    if data.get("web_search") in ("off", "manual", "auto"):
                        sess.websuche_an = data["web_search"] != "off"
                    vad = data.get("vad_threshold")
                    if not isinstance(vad, bool) and isinstance(vad, (int, float)):
                        sess.pipeline.vad_rms_threshold = max(0.005, min(0.5, float(vad)))
                    await ws_send_json({
                        "type": "config_ack",
                        "car_mode": sess.car_mode,
                        "vad_threshold": sess.pipeline.vad_rms_threshold,
                    })
                elif typ == "pc_jobs":
                    thema = str(data.get("thema") or "").strip() or None
                    daten = await asyncio.to_thread(pc_bridge_service.pc_jobs_status, True, thema)
                    await ws_send_json({
                        "type": "pc_jobs_status",
                        "data": daten,
                        "text": pc_bridge_service.pc_jobs_text(daten, kurz_fuer_sprache=True),
                    })
                elif typ == "wiedergabe_ende":
                    # Echo-Schutz (12.12.2026): Die Wiedergabe ist fertig - in den
                    # naechsten ~0,6 s startet kein neues Sprechsegment (Nachklang
                    # des Lautsprechers wuerde sonst als Nutzer-Stimme transkribiert).
                    sess.pipeline.echo_nachlauf_merken()
                elif typ in ("hangup", "end"):
                    sess.transition(VoiceSessionState.HANGUP)
                    await ws_send_json({
                        "type": "ended",
                        "session_id": session_id,
                    })
                    break
    except WebSocketDisconnect:
        logger.info("Voice-WebSocket getrennt: %s", session_id)
    except Exception as e:
        logger.exception("Fehler im Voice-WebSocket %s: %s", session_id, e)
    finally:
        orbi_sonos.halten(f"orbi:{session_id}", False)   # Musik kommt nach dem Nachlauf zurück
        sess.pipeline.cancel_active_tasks()
        await sess.pipeline.close_http_client()
        if outbound_task and not outbound_task.done():
            outbound_task.cancel()
        try:
            await websocket.close()
        except Exception:
            pass
