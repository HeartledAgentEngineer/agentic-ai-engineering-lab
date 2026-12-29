"""
VoiceSessionManager & Zustandsautomat fuer bidirektionalen Voice Mode und Telefon-Agent.

Spezifikation Stufe D (31.10.2026 / 07.11.2026 Voll-Duplex Engine):
- Verwaltet Vollduplex-Audio-Sitzungen (Browser-WebRTC/AudioWorklet und Telefonie-Gateways).
- Zustandsautomat: IDLE -> RINGING -> CONNECTED -> LISTENING -> THINKING -> SPEAKING -> INTERRUPTED -> HANGUP.
- Unterstuetzt Voice Activity Detection (VAD) Schwellenwerte und sofortiges Barge-In (Sprachunterbrechung).
- 4-Queue-Architektur (FullDuplexVoicePipeline): mic_pcm_queue, text_input_queue, tts_sentence_queue, speaker_output_queue.
- Nicht-blockierendes Thread-Streaming (to_thread) mit Generationszähler-Schutz gegen veraltetes Audio.
- Fast-Brain / Slow-Brain Handoff ueber dispatch_background_job.
- Verarbeitet Telefondienste-Webhooks (Inbound/Outbound, DTMF, Hangup).
"""

from __future__ import annotations

import asyncio
import base64
import collections
import enum
import hashlib
import io
import json
import logging
import math
import os
import re
import struct
import time
import uuid
import wave
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set

import httpx

from app.config import settings
from app.services import openrouter_client, web_suche, werkzeuge
from app.services.llm_service import llm_service
from app.services.sprach_ansage import ansage
from app.services.sprachbefehl_service import BESTAETIGT, analysiere_sprachbefehl
from app.services.auftrag_service import auftrag_service
from app.services.auftrags_erkennung import ist_auftrag
from app.services import chat_verlauf

logger = logging.getLogger(__name__)

_TTS_ENDE = object()
MAX_VOICE_TOOL_ROUNDS = 5
WERKZEUG_WARTEN_S = 40.0       # danach antwortet Orbi mit dem, was da ist (#875)
WARTEHINWEIS_S = 9.0           # so lange Stille beim Nachschlagen ist in Ordnung, danach ein Lebenszeichen
MAX_HISTORY_MESSAGES = 32

STANDARD_STILLE_MS = 1500  # 1,5 s Denkpause (75 * 20 ms), damit ganze Saetze zusammenbleiben (#781)

ORBI_VOICE_SYSTEM_PROMPT = (
    "Du bist Orbi, Sebastians persönlicher Vollduplex-Sprachassistent. "
    "SPRECHSTIL (strikt einhalten): "
    "Antworte auf Deutsch in 5 bis 15 Wörtern pro Satz, maximal 2 kurze, natürlich gesprochene Sätze "
    "(außer Sebastian bittet ausdrücklich um Details). "
    "Keine Einleitungsfloskeln, wiederhole niemals die Frage, starte direkt mit der Antwort. "
    "Verwende absolut KEIN Markdown (keine Sternchen, Rauten, Backticks, Aufzählungen oder Codeblöcke) "
    "und schreibe Zahlen sowie Uhrzeiten sprechfreundlich. "
    "Nutze deine Werkzeuge aktiv für Urlaube, Ereignisse, Gedächtnis, frühere Gespräche und "
    "frühere Arbeit mit den KI-Agenten (`archiv_suchen`), Sonos-Boxen, Spotify/Musik sowie "
    "für alle Fragen, Überblicke, Hinweise, Kosten und Aufträge rund um OrbitDesk über die "
    "MCP-Werkzeuge (`orbitdesk_orbi` und `orbitdesk_leitwarte`; Pläne laufen erst nach Sebastians 'ja'). "
    "Weitere Werkzeuge wie `pc_jobs_status`, `pc_job_delegieren` und `dispatch_background_job` bleiben ebenfalls nutzbar."
)

# Issue #875: Ohne diesen Hinweis blieb die letzte Antwort nach vielen Werkzeugrunden in 5 von 24 Messläufen leer.
SCHLUSS_HINWEIS = (
    "Jetzt antworten: Fasse in höchstens zwei gesprochenen Sätzen zusammen, was die Werkzeuge ergeben haben. "
    "Fehlt etwas, sag offen, was du nicht gefunden hast. Keine weiteren Werkzeuge."
)
KEINE_ANTWORT = "Dazu habe ich gerade keine Antwort zustande gebracht. Frag mich bitte noch einmal, gern etwas genauer."
FEHLER_ANTWORT = "Da ist gerade etwas schiefgegangen. Frag mich bitte noch einmal."
WEB_AN = (
    " Du hast Zugriff aufs Internet: Für Aktuelles und Allgemeines wie Wetter, Nachrichten, Öffnungszeiten oder Preise nutze "
    "`web_suche`. Behaupte nie, du hättest keine Websuche."
)
WEB_AUS = (
    " Die Websuche ist gerade ausgeschaltet. Braucht eine Frage das Internet, sag das kurz: Sebastian schaltet sie im Chat "
    "über den Knopf Web ein."
)
ANSAGE_HINWEIS = " Kündige Werkzeuge nicht an, das übernimmt die App: Rufe sie sofort auf, auch mehrere zugleich."

CAR_MODE_ZUSATZ = (
    " AKTIVER AUTO-MODUS (Freisprechanlage): Halte Antworten extrem knapp (meist 1 kurzer Satz), "
    "rein akustisch verständlich, ohne jeden Verweis auf Bildschirm oder Text oben. "
    "Fuehre im Telefonmodus KEINE Oberflaechen-, Tab- oder Bildwechsel aus und behaupte sie auch nicht. "
    "Kurze Folgewoerter wie 'weiter' beantworte im Gespraechskontext als natuerliche Fortsetzung. "
    "Vorhandene Datenwerkzeuge bleiben nutzbar."
)

GREET_TEXT_STANDARD = "Hallo Sebastian, ich höre zu."
GREET_TEXT_AUTO = "Hallo Sebastian, Auto-Modus aktiv. Sprich einfach los."


ECHO_VERGLEICH_S = 45.0        # so lange gilt ein gesprochener Satz als moegliches Echo (#689)
_WORT = re.compile(r"\w+")
# Issue #795: Diese Woerter machen aus einer wiederholten Frage keine neue.
_FUELLWOERTER = frozenset("äh ähm also bitte hallo hey mal noch nochmal orbi".split())
NACHFRAGE_WARTEN_S = 12.0


def gleiche_frage(eine: str, andere: str) -> bool:
    """Wortgleich bis auf Fuellwoerter. Bewusst streng: „morgen“ statt „heute“ ist eine neue Frage."""
    a, b = ([w for w in _WORT.findall(t.casefold()) if w not in _FUELLWOERTER] for t in (eine, andere))
    return bool(a) and a == b


def berechne_rms_pegel(pcm_bytes: bytes) -> float:
    """Berechnet den RMS-Pegel von 16-Bit Mono PCM-Rohdaten, normiert auf 0.0 .. 1.0.

    Reine Python-Standardbibliothek (struct.unpack + math.sqrt).
    Bei weniger als 2 Bytes wird 0.0 zurueckgegeben.
    """
    if len(pcm_bytes) < 2:
        return 0.0
    anzahl = len(pcm_bytes) // 2
    samples = struct.unpack(f"<{anzahl}h", pcm_bytes[:anzahl * 2])
    summe_quadrate = sum(s * s for s in samples)
    rms = math.sqrt(summe_quadrate / anzahl)
    normiert = rms / 32768.0
    return max(0.0, min(1.0, normiert))


def pcm_zu_wav_16k(pcm_bytes: bytes, sample_rate: int = 16000) -> bytes:
    """Packt 16-Bit Mono PCM-Rohdaten in einen gueltigen RIFF-WAV-Container."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


class SentenceAggregator:
    """Sammelt Streaming-Tokens und trennt sie sofort an Satzgrenzen fuer TTS.

    - Trennt einlaufende Tokens sofort an Satzendezeichen (., !, ?, :, ;, \\n)
      gefolgt von Whitespace oder Zeilenende, sofern der Teilsatz mindestens
      4 Zeichen lang ist und keine Abkuerzung darstellt.
    - Entfernt Markdown-Zeichen (*, #, `) und Codebloecke.
    """

    ABKUERZUNGEN = (
        "z.", "bzw.", "ca.", "nr.", "dr.", "prof.", "d.h.", "u.a.", "vs.", "usw.", "etc.",
    )
    TRENNER = (".", "!", "?", ":", ";", "\n")

    def __init__(self) -> None:
        self.buffer: str = ""

    @staticmethod
    def _bereinige_markdown(text: str) -> str:
        # Codebloecke komplett entfernen
        t = re.sub(r"```[\s\S]*?```", "", text)
        # Inline-Code und Markdown-Formatierungszeichen entfernen
        t = re.sub(r"[*#`]", "", t)
        # Whitespace normalisieren
        t = re.sub(r"\s+", " ", t).strip()
        return t

    def push_token(self, token: str) -> List[str]:
        self.buffer += token

        # Vollstaendige Codebloecke sofort aus dem Puffer entfernen
        if "```" in self.buffer:
            self.buffer = re.sub(r"```[\s\S]*?```", "", self.buffer)

        # Wenn noch ein ungeschlossener Codeblock offen ist, auf Abschluss warten
        if self.buffer.count("```") % 2 == 1:
            return []

        saetze: List[str] = []

        while True:
            trenner_pos = -1
            for idx, char in enumerate(self.buffer):
                if char in self.TRENNER:
                    # Dezimalzahlen (3.5), Versionen (v0.7) und Uhrzeiten (10:30) zwischen Ziffern nie zerschneiden
                    if char in (".", ":") and idx > 0 and idx + 1 < len(self.buffer):
                        if self.buffer[idx - 1].isdigit() and self.buffer[idx + 1].isdigit():
                            continue
                    is_followed_by_space = (idx + 1 < len(self.buffer) and self.buffer[idx + 1].isspace())
                    is_at_end = (idx + 1 == len(self.buffer) and char == "\n")
                    if is_followed_by_space or is_at_end:
                        kandidat = self.buffer[:idx + 1].strip()
                        if len(kandidat) >= 4:
                            kandidat_klein = kandidat.lower()
                            ist_abk = any(
                                kandidat_klein == abk or kandidat_klein.endswith(" " + abk)
                                for abk in self.ABKUERZUNGEN
                            )
                            if not ist_abk and char == "." and re.search(r"(?:^|\s)\d{1,2}\.$", kandidat):
                                ist_abk = True
                            if not ist_abk and re.search(r"(?:^|\s)[a-zA-Z]\.$", kandidat):
                                ist_abk = True

                            if not ist_abk:
                                trenner_pos = idx + 1
                                break
            if trenner_pos != -1:
                rohsatz = self.buffer[:trenner_pos]
                self.buffer = self.buffer[trenner_pos:].lstrip()
                bereinigt = self._bereinige_markdown(rohsatz)
                if len(bereinigt) >= 2:
                    saetze.append(bereinigt)
            else:
                break

        return saetze

    def flush(self) -> Optional[str]:
        if not self.buffer.strip():
            self.buffer = ""
            return None
        rest = self._bereinige_markdown(self.buffer)
        self.buffer = ""
        return rest if len(rest) >= 2 else None

    def reset(self) -> None:
        self.buffer = ""


def dispatch_background_job(task_description: str, kategorie: str = "voice_call") -> Dict[str, Any]:
    """Erstellt einen Coding- oder System-Hintergrundauftrag im Auftragsbuch fuer Hermes."""
    sauberer_auftrag = task_description.strip()
    eintrag = auftrag_service.anlegen(
        auftrag=sauberer_auftrag,
        hinweis="Via Voll-Duplex Voice Call gestartet",
        kategorie=kategorie,
        komplexitaet="mittel",
    )
    return {
        "ok": True,
        "job_id": eintrag.get("id"),
        "status": eintrag.get("status"),
        "confirmation": "Alles klar, ich habe den Auftrag im Hintergrund gestartet und melde mich, sobald er fertig ist.",
    }


def synthetisiere_satz_cached(
    text: str,
    voice: Optional[str] = None,
    model: Optional[str] = None,
) -> Optional[bytes]:
    """Synthetisiert einen gesprochenen Satz ueber OpenRouter mit lokalem SHA-256-Dateicache."""
    if not text or not text.strip():
        return None

    sauber = text.strip()
    modell = model or getattr(settings, "tts_model", "microsoft/mai-voice-2-flash")
    stimme = voice or getattr(settings, "tts_voice", "de-DE-Klaus:MAI-Voice-2")

    cache_env = os.environ.get("VOICE_TTS_CACHE_DIR", "").strip()
    if cache_env:
        cache_dir = Path(cache_env)
    else:
        basis_pfad = Path(getattr(settings, "base_dir", Path(__file__).resolve().parents[3]))
        cache_dir = basis_pfad / "data" / "voice_tts_cache"
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass

    hash_key = hashlib.sha256(f"{modell}|{stimme}|{sauber}".encode("utf-8")).hexdigest()
    cache_datei = cache_dir / f"{hash_key}.mp3"

    if cache_datei.exists():
        try:
            return cache_datei.read_bytes()
        except Exception as e:
            logger.warning("Cache-Datei %s konnte nicht gelesen werden: %s", cache_datei, e)

    audio_bytes = llm_service.speak(sauber, voice=stimme, model=modell)
    if not audio_bytes:
        return None

    try:
        tmp_datei = cache_dir / f"{hash_key}.tmp_{uuid.uuid4().hex[:6]}"
        tmp_datei.write_bytes(audio_bytes)
        tmp_datei.replace(cache_datei)

        # Cache-Obergrenze: 200 Dateien
        mp3_dateien = list(cache_dir.glob("*.mp3"))
        if len(mp3_dateien) > 200:
            mp3_dateien.sort(key=lambda p: p.stat().st_mtime)
            for alt in mp3_dateien[:len(mp3_dateien) - 200]:
                try:
                    alt.unlink(missing_ok=True)
                except Exception:
                    pass
    except Exception as e:
        logger.warning("Konnte Audio nicht im TTS-Cache speichern: %s", e)

    return audio_bytes


class FullDuplexVoicePipeline:
    """Asynchrone 4-Queue-Pipeline fuer Vollduplex-Sprachinteraktion mit < 10 ms Reaktionszeit."""

    def __init__(self, session: VoiceSession) -> None:
        self._letzter_befehl: Optional[str] = None
        self.session = session

        # 4 entkoppelte asyncio.Queue-Instanzen
        self.mic_pcm_queue: asyncio.Queue[bytes] = asyncio.Queue()
        self.text_input_queue: asyncio.Queue[str] = asyncio.Queue()
        self.tts_sentence_queue: asyncio.Queue[Any] = asyncio.Queue()
        self.speaker_output_queue: asyncio.Queue[Dict[str, Any]] = asyncio.Queue()

        # Kontroll- und VAD-Parameter
        self.interrupt_event = asyncio.Event()
        self._turn_generation: int = 0
        self.vad_rms_threshold: float = 0.025
        self.barge_in_chunks_required: int = 10  # 10 * 20 ms = 200 ms
        # Sprachfilter fürs Unterbrechen (24.11.2026, S1b): von den letzten 10 lauten Blöcken müssen
        # mindestens 6 nach Stimme klingen. Geschirr, Wasser, Pfeifen unterbrechen Orbi nicht mehr;
        # kurze Konsonanten (s, f, t) brechen eine echte Unterbrechung nicht ab.
        self.barge_in_sprachfilter: bool = True
        self.barge_in_sprach_min: int = 6
        # Echo-Schutz im Freisprechbetrieb (12.12.2026, Befund Sebastian im Auto):
        # Im Auto-/Lautsprecher-Betrieb hoert das Mikrofon Orbis eigene Stimme.
        # Unterbrechen verlangt dort mehr: hoehere Schwelle und mehr Bloecke
        # (200 ms -> 300 ms), damit Orbi sich nicht selbst abbricht.
        self.car_barge_schwelle_faktor: float = 1.6
        self.car_barge_zusatz_chunks: int = 5
        self.sample_rate: int = 16000
        self.silence_chunks_required: int = max(
            10, round(int(getattr(session, "silence_threshold_ms", STANDARD_STILLE_MS)) / 20)
        )  # Standard: 75 * 20 ms = 1500 ms (#781)
        self.min_speech_chunks: int = 8  # 160 ms Mindestsprachlaenge
        self.last_rms_level: float = 0.0

        # Interne VAD- und Puffer-Zustaende
        self._barge_in_counter: int = 0
        self._barge_in_sprache: collections.deque[bool] = collections.deque(
            maxlen=self.barge_in_chunks_required
        )
        self._silence_counter: int = 0
        self._speech_active: bool = False
        self._speech_chunks: List[bytes] = []
        # Echo-Nachlauf (12.12.2026): Der Client meldet das Ende der Wiedergabe;
        # das Mikrofon hoert den Lautsprecher danach noch kurz nachklingen. In
        # diesem Fenster startet kein NEUES Sprechsegment. Echtes Unterbrechen
        # laeuft weiter ueber den Barge-In (siehe ingest_pcm_chunk).
        self.echo_nachlauf_bis: float = 0.0
        self.echo_nachlauf_dauer_s: float = 0.6
        # Issue #689: Verschickt ist nicht abgespielt. Bis das Handy "wiedergabe_ende" meldet, laeuft
        # Orbis Stimme noch; so lange entsteht kein Sprechsegment. Die Zeitgrenze ist aus der
        # Textlaenge geschaetzt und greift nur, wenn die Meldung ausbleibt.
        self.wiedergabe_bis: float = 0.0
        self._gesprochen: List[tuple[float, str]] = []      # (Zeit, Satz) fuer den Vergleich mit Gehoertem
        self._pre_roll_chunks: collections.deque[bytes] = collections.deque(
            maxlen=self.barge_in_chunks_required
        )
        self.conversation_history: List[Dict[str, str]] = []

        # Issue #795: Frage in Arbeit (None = keine, "" = wird noch verstanden). Spricht Sebastian waehrenddessen,
        # laeuft die Arbeit weiter, bis der Wortlaut da ist; nur die Antwort wartet so lange.
        self._laufende_frage: Optional[str] = None
        self._antwort_begonnen: bool = False       # Issue #875: Die Ansage vor dem Nachschlagen zählt nicht als Antwort
        self._nachfrage: bool = False
        self._antwort_frei = asyncio.Event()
        self._antwort_frei.set()
        self._active_nachfrage_task: Optional[asyncio.Task] = None
        self._nachfrage_nr: int = 0
        self._offene_nachfragen: Dict[int, int] = {}       # Nummer -> Generation, solange die STT laeuft

        # Aktive Hintergrund-Tasks & persistenter HTTP-Client (spart TLS-Handshake je Zug)
        self._active_llm_task: Optional[asyncio.Task] = None
        self._active_tts_task: Optional[asyncio.Task] = None
        self._active_transcribe_task: Optional[asyncio.Task] = None
        self._active_tool_task: Optional[asyncio.Task] = None
        self._http_client: Optional[httpx.AsyncClient] = None

        # Austauschbare Worker-Funktionen (fuer Tests und Mocks)
        self._transcribe_fn: Callable[[bytes], Optional[str]] = llm_service.transcribe
        self._tts_fn: Callable[[str], Optional[bytes]] = synthetisiere_satz_cached
        self._llm_stream_fn: Optional[Callable[[Dict[str, Any]], Any]] = None

    def _chat_anhaengen(self, role: str, content: str) -> Optional[str]:
        """Speichert eine Chat-Nachricht append-only im gebundenen Verlauf und
        liefert die message_id. Kein zweiter Verlauf, keine Memory-Extraktion.
        """
        if not content or not str(content).strip():
            return None
        cid = getattr(self.session, "conversation_id", None) or "conv_main"
        mid = f"vm_{uuid.uuid4().hex[:16]}"
        try:
            chat_verlauf.verlauf_nachricht_anhaengen(
                cid, role, content, ui={"typ": "sprache", "message_id": mid}
            )
        except Exception as e:
            logger.warning("Voice-Chat-Nachricht nicht gespeichert: %s", e)
        return mid

    async def _chat_anhaengen_async(self, role: str, content: str) -> Optional[str]:
        """Asynchroner Schreibweg: blockiert den Audio-Eventloop nicht (to_thread)."""
        return await asyncio.to_thread(self._chat_anhaengen, role, content)

    async def _chat_event_async(self, role: str, content: str) -> Optional[Dict[str, Any]]:
        """Speichert asynchron und liefert das inhaltsgleiche chat_message-Event."""
        mid = await self._chat_anhaengen_async(role, content)
        if not mid:
            return None
        return {
            "type": "chat_message",
            "message_id": mid,
            "role": role,
            "content": content,
            "conversation_id": getattr(self.session, "conversation_id", None) or "conv_main",
            "ui": {"typ": "sprache"},
            "session_id": self.session.session_id,
        }

    def _chat_event(self, role: str, content: str) -> Optional[Dict[str, Any]]:
        """Speichert und liefert das inhaltsgleiche chat_message-Event."""
        mid = self._chat_anhaengen(role, content)
        if not mid:
            return None
        return {
            "type": "chat_message",
            "message_id": mid,
            "role": role,
            "content": content,
            "conversation_id": getattr(self.session, "conversation_id", None) or "conv_main",
            "ui": {"typ": "sprache"},
            "session_id": self.session.session_id,
        }

    @staticmethod
    def leere_queue(q: asyncio.Queue) -> int:
        """Leert eine Queue synchron per get_nowait() in < 1 ms."""
        anzahl = 0
        while not q.empty():
            try:
                q.get_nowait()
                anzahl += 1
            except (asyncio.QueueEmpty, ValueError):
                break
        return anzahl

    def trigger_barge_in(self) -> Dict[str, Any]:
        """Bricht die laufende Sprachausgabe/Denkphase augenblicklich ab (< 10 ms)."""
        self._turn_generation += 1
        self.interrupt_event.set()
        self._barge_in_counter = 0
        self._barge_in_sprache.clear()
        self.wiedergabe_bis = 0.0
        self._laufende_frage = None
        self._offene_nachfragen.clear()
        self._nachfrage_ende()

        # 1. Queues sofort synchron leeren (< 1 ms)
        self.leere_queue(self.tts_sentence_queue)
        self.leere_queue(self.speaker_output_queue)

        # 2. Laufende LLM-, Tool- und TTS-Tasks sofort abbrechen
        if self._active_llm_task and not self._active_llm_task.done():
            self._active_llm_task.cancel()
            self._active_llm_task = None
        if self._active_tool_task and not self._active_tool_task.done():
            self._active_tool_task.cancel()
            self._active_tool_task = None
        if self._active_tts_task and not self._active_tts_task.done():
            self._active_tts_task.cancel()
            self._active_tts_task = None

        # 3. Session-Zustand aktualisieren
        self.session.interrupt()

        event = {
            "type": "interrupted",
            "session_id": self.session.session_id,
            "new_state": self.session.state.value,
            "barge_in_count": self.session.barge_in_count,
        }
        self.speaker_output_queue.put_nowait(event)
        return event

    def laut_unterbrochen(self) -> None:
        """Das Handy hat laute Töne gehört. Während Orbi noch nachschlägt, entscheidet erst der Wortlaut (#875).

        Sonst verwarf ein Geräusch während „Ich suche …“ die ganze Frage, und es kam nie eine Antwort.
        """
        if self._laufende_frage is None or self._antwort_begonnen:
            self.trigger_barge_in()
            return
        self.wiedergabe_bis = 0.0
        self._nachfrage_beginnt()

    def cancel_active_tasks(self) -> None:
        """Beendet Tasks und leert beim Trennen alle Eingabe- und Ausgabepuffer."""
        self._turn_generation += 1
        self.interrupt_event.set()
        for queue in (
            self.mic_pcm_queue,
            self.text_input_queue,
            self.tts_sentence_queue,
            self.speaker_output_queue,
        ):
            self.leere_queue(queue)
        self._speech_chunks.clear()
        self._pre_roll_chunks.clear()
        self._speech_active = False
        self._silence_counter = 0
        self._barge_in_counter = 0
        self._laufende_frage = None
        self._offene_nachfragen.clear()
        self._nachfrage_ende()
        for attr in ("_active_transcribe_task", "_active_nachfrage_task", "_active_llm_task", "_active_tool_task", "_active_tts_task"):
            task = getattr(self, attr, None)
            if task and not task.done():
                task.cancel()
            setattr(self, attr, None)

    async def close_http_client(self) -> None:
        """Schliesst den persistenten HTTP-Client sauber beim Trennen der Verbindung."""
        client = self._http_client
        self._http_client = None
        if client is not None:
            try:
                await client.aclose()
            except Exception:
                pass

    def _http_client_holen(self) -> httpx.AsyncClient:
        """Hält eine Keep-Alive-Verbindung zu OpenRouter offen (spart TLS-Handshake je Zug)."""
        if self._http_client is None or getattr(self._http_client, "is_closed", False):
            self._http_client = httpx.AsyncClient(timeout=20.0)
        return self._http_client

    def _zurueck_zu_idle(self, reason: str, *, event_type: str = "state_change") -> None:
        """Setzt die Session sauber auf IDLE zurueck und informiert das Frontend."""
        self._laufende_frage = None
        self._nachfrage_ende()
        if self.session.state == VoiceSessionState.HANGUP:
            return
        self.session.transition(VoiceSessionState.IDLE, reason)
        self.speaker_output_queue.put_nowait({
            "type": event_type,
            "state": VoiceSessionState.IDLE.value,
            "reason": reason,
            "session_id": self.session.session_id,
        })

    async def greet(self) -> None:
        """Sendet eine kurze, lokal gecachte Begruessung beim Anrufstart (0 Ct ab Cache-Treffer)."""
        if self.session.state == VoiceSessionState.HANGUP:
            return
        self.interrupt_event.clear()
        gen = self._turn_generation
        gruss = GREET_TEXT_AUTO if getattr(self.session, "car_mode", False) else GREET_TEXT_STANDARD
        await self.speaker_output_queue.put({
            "type": "llm_sentence",
            "sentence": gruss,
            "greeting": True,
            "session_id": self.session.session_id,
        })
        await self.consume_tts_sentence(gruss, gen)
        if gen == self._turn_generation and not self.interrupt_event.is_set():
            self._zurueck_zu_idle("greeting_done", event_type="turn_done")

    def _nachfrage_beginnt(self) -> None:
        self._nachfrage = True
        self._antwort_frei.clear()

    def _nachfrage_fertig(self) -> None:
        """Gibt die Antwort frei, wenn nichts mehr aufgenommen oder verstanden wird."""
        if not self._offene_nachfragen and not self._speech_active:
            self._nachfrage_ende()

    def _nachfrage_ende(self) -> None:
        self._nachfrage = False
        self._antwort_frei.set()

    async def _nachfrage_abwarten(self) -> None:
        """Haelt die Antwort zurueck, solange Sebastian dazwischen spricht."""
        if self._nachfrage:
            try:
                await asyncio.wait_for(self._antwort_frei.wait(), NACHFRAGE_WARTEN_S)
            except asyncio.TimeoutError:
                self._nachfrage_ende()

    def _klingt_nach_sprache(self) -> bool:
        """Prüft die letzten 40 ms (2 Blöcke) mit dem Sprachfilter aus ``sonos_drop``.

        40 statt 20 ms, damit auch tiefe Stimmen (< 100 Hz Grundton) eine volle Periode zeigen.
        Rechenzeit ohne Last ~2,4 ms (numpy-Autokorrelation).
        """
        from app.services.sonos_drop import sprach_block_analysieren  # lazy: schneller Start

        fenster = b"".join(list(self._pre_roll_chunks)[-2:])
        anzahl = len(fenster) // 2
        if anzahl < 16:
            return True
        proben = struct.unpack(f"<{anzahl}h", fenster[:anzahl * 2])
        return bool(sprach_block_analysieren(proben, rate=self.sample_rate)["ist_sprache"])

    def echo_nachlauf_merken(self) -> None:
        """Wiedergabe-Ende (Client-Meldung): Echo-Nachlauf startet.

        Das Mikrofon hoert den Lautsprecher/Das Autoradio noch kurz nachklingen.
        In dieser Zeit startet kein neues Sprechsegment - sonst transkribiert die
        STT Orbis eigene Stimme (Im Freisprechbetrieb) und Orbi antwortet sich selbst.
        """
        self.echo_nachlauf_bis = time.monotonic() + self.echo_nachlauf_dauer_s
        self.wiedergabe_bis = 0.0

    def _wiedergabe_merken(self, satz: str) -> None:
        """Ein Satz geht ans Handy: Sperre verlaengern und Wortlaut fuer den Echo-Vergleich merken."""
        jetzt = time.monotonic()
        self.wiedergabe_bis = max(jetzt, self.wiedergabe_bis) + 2.0 + len(satz) * 0.1
        self._gesprochen = [(z, s) for z, s in self._gesprochen if jetzt - z < ECHO_VERGLEICH_S] + [(jetzt, satz)]

    def _ist_eigenes_echo(self, text: str) -> bool:
        """Hat die Spracherkennung nur Orbis letzte Saetze gehoert? Erst ab vier Woertern sicher genug."""
        gehoert = _WORT.findall(text.casefold())
        if len(gehoert) < 4:
            return False
        jetzt = time.monotonic()
        eigene: set[tuple[str, str]] = set()
        for zeit, satz in self._gesprochen:
            if jetzt - zeit < ECHO_VERGLEICH_S:
                woerter = _WORT.findall(satz.casefold())
                eigene.update(zip(woerter, woerter[1:]))
        paare = list(zip(gehoert, gehoert[1:]))
        return sum(p in eigene for p in paare) >= 0.8 * len(paare)

    def _echo_nachlauf_aktiv(self) -> bool:
        """True, solange der Echo-Nachlauf nach dem Wiedergabe-Ende laeuft."""
        return time.monotonic() < self.echo_nachlauf_bis

    def ingest_pcm_chunk(self, chunk: bytes) -> Dict[str, Any]:
        """Nimmt einen 20-ms-PCM-Block entgegen, prueft RMS-VAD und erkennt 200-ms-Barge-In."""
        rms = berechne_rms_pegel(chunk)
        self.last_rms_level = rms
        self.mic_pcm_queue.put_nowait(chunk)
        self._pre_roll_chunks.append(chunk)

        barge_in_triggered = False
        spielt_noch = time.monotonic() < self.wiedergabe_bis
        arbeitet = self._laufende_frage is not None and not spielt_noch
        nachfrage_gestartet = False

        # 1. Barge-In waehrend SPEAKING oder THINKING (nur bei Stimme, siehe Sprachfilter).
        #    Echo-Schutz (12.12.2026): Im Auto-/Lautsprecher-Betrieb (car_mode) verlangt
        #    Unterbrechen mehr - sonst bricht Orbi sich mit der eigenen Stimme ab.
        if (self.session.state in (VoiceSessionState.SPEAKING, VoiceSessionState.THINKING)
                and not self._nachfrage):
            car = bool(getattr(self.session, "car_mode", False))
            barge_schwelle = self.vad_rms_threshold * (
                self.car_barge_schwelle_faktor if car else 1.0
            )
            barge_ziel = self.barge_in_chunks_required + (
                self.car_barge_zusatz_chunks if car else 0
            )
            if rms >= barge_schwelle:
                self._barge_in_counter += 1
                self._barge_in_sprache.append(
                    self._klingt_nach_sprache() if self.barge_in_sprachfilter else True
                )
                if (self._barge_in_counter >= barge_ziel
                        and sum(self._barge_in_sprache) >= self.barge_in_sprach_min):
                    if arbeitet:              # Issue #795: erst verstehen, dann ueber den Abbruch entscheiden
                        self._nachfrage_beginnt()
                        nachfrage_gestartet = True
                        self._barge_in_counter = 0
                        self._barge_in_sprache.clear()
                    else:
                        self.trigger_barge_in()
                        barge_in_triggered = True
                    # Neuen Sprachpuffer mit echtem Pre-Roll aus dem Barge-In-Fenster fuellen
                    self._speech_active = True
                    self._silence_counter = 0
                    self._speech_chunks = list(self._pre_roll_chunks)
            else:
                self._barge_in_counter = 0
                self._barge_in_sprache.clear()

        # 2. VAD-Gating und Segment-Sammlung (bewusst nur Pegel: Zischlaute beim Diktieren behalten)
        #    Echo-Schutz (12.12.2026, Befund Sebastian im Auto): Solange Orbi selbst spricht
        #    oder denkt, kann kein Sprechsegment entstehen. Im Freisprechbetrieb landet sonst
        #    Orbis eigene Stimme (Lautsprecher-Echo) im Segment, die STT transkribiert sie und
        #    Orbi antwortet sich selbst. Echte Unterbrechungen laufen ueber den Barge-In oben
        #    (inkl. Pre-Roll) und sind davon nicht betroffen. Nach dem Wiedergabe-Ende (Client
        #    meldet "wiedergabe_ende") startet zusaetzlich fuer ~0,6 s kein neues Segment.
        #    Issue #689: Dasselbe gilt, solange das Handy verschickte Saetze noch abspielt.
        if spielt_noch or (not self._nachfrage and self.session.state in (
                VoiceSessionState.SPEAKING, VoiceSessionState.THINKING)):
            self._speech_active = False
            self._silence_counter = 0
            self._speech_chunks = []
        if not barge_in_triggered and not nachfrage_gestartet:
            if rms >= self.vad_rms_threshold and not spielt_noch and not self._echo_nachlauf_aktiv():
                if arbeitet and not self._nachfrage and self.session.state == VoiceSessionState.LISTENING:
                    self._nachfrage_beginnt()  # die erste Frage wird gerade noch verstanden
                self._speech_active = True
                self._silence_counter = 0
                self._speech_chunks.append(chunk)
                if self.session.state in (VoiceSessionState.IDLE, VoiceSessionState.CONNECTED):
                    self.session.transition(VoiceSessionState.LISTENING, "speech_detected")
            elif self._speech_active:
                self._silence_counter += 1
                self._speech_chunks.append(chunk)
                if self._silence_counter >= self.silence_chunks_required:
                    # Stille-Grenze erreicht (Standard: 75 Chunks = 1500 ms, #781) -> Segment abschliessen
                    self.flush_speech_segment()

        return {
            "rms": rms,
            "barge_in": barge_in_triggered,
            "speech_active": self._speech_active,
            "state": self.session.state.value,
        }

    def flush_speech_segment(self) -> Optional[bytes]:
        """Schliesst ein Sprachsegment ab und startet asynchron die Transkription."""
        chunks = self._speech_chunks
        self._speech_chunks = []
        self._speech_active = False
        self._silence_counter = 0

        if len(chunks) < self.min_speech_chunks:
            if self._laufende_frage is not None:  # kurzes Geraeusch: Die laufende Frage bleibt in Arbeit (#795)
                self._nachfrage_fertig()
                return None
            if self.session.state not in (VoiceSessionState.SPEAKING, VoiceSessionState.HANGUP):
                self._zurueck_zu_idle("segment_too_short")
            return None

        pcm_data = b"".join(chunks)
        wav_bytes = pcm_zu_wav_16k(pcm_data)
        gen = self._turn_generation

        try:
            loop = asyncio.get_running_loop()
            if self._laufende_frage is not None:
                self._nachfrage_beginnt()
                self._nachfrage_nr += 1
                self._offene_nachfragen[self._nachfrage_nr] = gen
                self._active_nachfrage_task = loop.create_task(self._nachfrage_pruefen(wav_bytes, self._nachfrage_nr))
                return wav_bytes
            self._laufende_frage = ""
            task = loop.create_task(self._transcribe_and_enqueue(wav_bytes, gen))
            self._active_transcribe_task = task
        except RuntimeError:
            pass

        return wav_bytes

    async def _transcribe_and_enqueue(self, wav_bytes: bytes, gen: int) -> None:
        # Interrupts sperren alte Generationen; aktuelle Eingaben duerfen weiterlaufen.
        if gen != self._turn_generation or self.session.state == VoiceSessionState.HANGUP:
            return

        try:
            text = await asyncio.to_thread(self._transcribe_fn, wav_bytes)
        except Exception as e:
            logger.error("Fehler bei STT-Transkription: %s", e)
            if gen == self._turn_generation and self.session.state != VoiceSessionState.HANGUP:
                self.speaker_output_queue.put_nowait({
                    "type": "voice_error",
                    "stage": "stt",
                    "message": "Spracherkennung gerade nicht erreichbar.",
                    "session_id": self.session.session_id,
                })
                self._zurueck_zu_idle("stt_error")
            return

        # Waehrend der STT kann aufgelegt oder eine neuere Generation gestartet worden sein.
        if gen != self._turn_generation or self.session.state == VoiceSessionState.HANGUP:
            return

        if text and self._ist_eigenes_echo(text):
            logger.info("Eigene Stimme mitgehoert, keine Antwort (%d Zeichen).", len(text))
            self._zurueck_zu_idle("eigenes_echo")
            return

        if text and text.strip():
            sauberer_text = text.strip()
            await self._frage_uebernehmen(sauberer_text)
        else:
            # Leere Transkription (z. B. kurzes Geraeusch): Frontend aus 'thinking' befreien
            self._zurueck_zu_idle("empty_transcript")

    async def _frage_uebernehmen(self, text: str) -> None:
        # Bewusst ohne await bis process_text_turn seine Generation liest: Im
        # Event-Loop kann so kein Barge-in/HANGUP zwischen Pruefung und Uebergabe
        # laufen (Queues sind unbegrenzt, put_nowait wirft nicht).
        gen = self._turn_generation
        self._laufende_frage = text
        self.text_input_queue.put_nowait(text)
        self.speaker_output_queue.put_nowait({
            "type": "transcript",
            "text": text,
            "session_id": self.session.session_id,
        })
        try:
            await self.process_text_turn(text)
        finally:
            if gen == self._turn_generation:
                self._laufende_frage = None

    async def _nachfrage_pruefen(self, wav_bytes: bytes, nr: int) -> None:
        """Waehrend der Arbeit gesprochen: Wiederholtes wird uebergangen, Neues loest die alte Frage ab (#795)."""
        try:
            text = (await asyncio.to_thread(self._transcribe_fn, wav_bytes) or "").strip()
        except Exception as e:
            logger.error("Zwischenruf nicht verstanden: %s", type(e).__name__)
            text = ""
        gen = self._offene_nachfragen.pop(nr, None)
        if gen != self._turn_generation or self.session.state == VoiceSessionState.HANGUP:
            return
        if not text or self._ist_eigenes_echo(text) or gleiche_frage(text, self._laufende_frage or ""):
            self._nachfrage_fertig()
            return
        # Die neueste Frage gewinnt: Aeltere fallen weg, spaeter Gesprochenes darf diese noch abloesen.
        juengere = [n for n in self._offene_nachfragen if n > nr]
        self.trigger_barge_in()
        self._offene_nachfragen = dict.fromkeys(juengere, self._turn_generation)
        if juengere or self._speech_active:      # auch ein Satz, der gerade noch aufgenommen wird
            self._nachfrage_beginnt()
        await self._frage_uebernehmen(text)

    async def process_text_turn(self, user_text: str) -> None:
        """Verarbeitet eine Nutzer-Eingabe: Befehl -> Auftrag -> OpenRouter SSE Fast-Brain."""
        if not user_text or not user_text.strip():
            return
        if self.session.state == VoiceSessionState.HANGUP:
            return
        self.interrupt_event.clear()
        gen = self._turn_generation
        self._laufende_frage = user_text
        self._antwort_begonnen = False
        user_event = await self._chat_event_async("user", user_text)
        # Nach dem await kann ein Barge-In/HANGUP/neuer Turn gelaufen sein.
        # Die bereits persistierte Nutzereingabe bleibt, aber alte Events und
        # Zustandswechsel duerfen nicht mehr ins neue Gespraech laufen.
        if gen != self._turn_generation or self.interrupt_event.is_set() or self.session.state == VoiceSessionState.HANGUP:
            return
        if user_event:
            await self.speaker_output_queue.put(user_event)
        self.session.transition(VoiceSessionState.THINKING, "user_utterance_received")
        await self.speaker_output_queue.put({
            "type": "state_change",
            "state": VoiceSessionState.THINKING.value,
            "session_id": self.session.session_id,
        })

        # 1. App-Sprachbefehl pruefen (im Telefonmodus uebersprungen: 'weiter' ist dort
        #    Gespraechsfortsetzung, keine Bildblaetter-Aktion)
        befehl = {} if self.session.car_mode else analysiere_sprachbefehl(user_text)
        davor = self._letzter_befehl
        self._letzter_befehl = (befehl.get("aktionen") or [{}])[-1].get("aktion")
        if befehl.get("aktion") in BESTAETIGT and BESTAETIGT[befehl["aktion"]] != davor:
            befehl = {}
        if befehl.get("ist_befehl") is True:
            await self.speaker_output_queue.put({
                "type": "befehl_ergebnis",
                "data": befehl,
            })
            antwort = befehl.get("antwort") or "Befehl ausgeführt."
            antwort_event = await self._chat_event_async("assistant", antwort)
            if gen != self._turn_generation or self.interrupt_event.is_set() or self.session.state == VoiceSessionState.HANGUP:
                return
            if antwort_event:
                await self.speaker_output_queue.put(antwort_event)
            await self.tts_sentence_queue.put(antwort)
            await self._run_tts_queue_consumer(gen)
            if gen == self._turn_generation and not self.interrupt_event.is_set():
                self._zurueck_zu_idle("turn_done", event_type="turn_done")
            return

        # 2. Coding-Auftrag pruefen
        ist_auf, *_ = ist_auftrag(user_text)
        if ist_auf:
            job = dispatch_background_job(user_text)
            await self.speaker_output_queue.put({
                "type": "background_job",
                "job": job,
            })
            bestaetigung = job.get("confirmation", "Auftrag im Hintergrund gestartet.")
            bestaetigung_event = await self._chat_event_async("assistant", bestaetigung)
            if gen != self._turn_generation or self.interrupt_event.is_set() or self.session.state == VoiceSessionState.HANGUP:
                return
            if bestaetigung_event:
                await self.speaker_output_queue.put(bestaetigung_event)
            await self.tts_sentence_queue.put(bestaetigung)
            await self._run_tts_queue_consumer(gen)
            if gen == self._turn_generation and not self.interrupt_event.is_set():
                self._zurueck_zu_idle("turn_done", event_type="turn_done")
            return

        # 3. Paralleles Vollduplex: OpenRouter ZDR/Tool-Stream + nebenlaeufiger TTS-Consumer
        llm_task = self._active_llm_task = asyncio.create_task(
            self._stream_openrouter_sentences(user_text, gen)
        )
        try:
            await llm_task
        except asyncio.CancelledError:
            pass
        finally:
            if self._active_llm_task is llm_task:  # sonst gehoert er schon der naechsten Frage
                self._active_llm_task = None

    async def _run_tts_queue_consumer(self, gen: int) -> None:
        """Konsumiert alle Teilsaetze aus tts_sentence_queue ueber _active_tts_task."""
        async def _worker() -> None:
            while not self.tts_sentence_queue.empty():
                if gen != self._turn_generation or self.interrupt_event.is_set():
                    return
                try:
                    item = self.tts_sentence_queue.get_nowait()
                except asyncio.QueueEmpty:
                    break
                if item is _TTS_ENDE:
                    return
                if isinstance(item, str) and item.strip():
                    await self.consume_tts_sentence(item, gen)

        self._active_tts_task = asyncio.create_task(_worker())
        try:
            await self._active_tts_task
        except asyncio.CancelledError:
            pass
        finally:
            self._active_tts_task = None

    async def _tts_stream_consumer(self, gen: int) -> None:
        """Wartet kontinuierlich auf Saetze aus tts_sentence_queue bis _TTS_ENDE oder Barge-In."""
        while True:
            if gen != self._turn_generation or self.interrupt_event.is_set():
                return
            item = await self.tts_sentence_queue.get()
            if item is _TTS_ENDE:
                return
            if gen != self._turn_generation or self.interrupt_event.is_set():
                return
            if isinstance(item, str) and item.strip():
                await self.consume_tts_sentence(item, gen)

    async def _iter_llm_chunks(self, payload: Dict[str, Any], gen: int):
        """Liefert Delta-Chunks aus injiziertem Test-Hook oder gehaertetem OpenRouter-SSE."""
        if self._llm_stream_fn is not None:
            stream = self._llm_stream_fn(payload)
            if hasattr(stream, "__aiter__"):
                async for chunk in stream:
                    if gen != self._turn_generation or self.interrupt_event.is_set():
                        return
                    yield chunk
            else:
                for chunk in stream:
                    if gen != self._turn_generation or self.interrupt_event.is_set():
                        return
                    yield chunk
                    await asyncio.sleep(0)
            return

        api_key = getattr(settings, "openrouter_api_key", "")
        base_url = getattr(settings, "openrouter_base_url", "https://openrouter.ai/api/v1").rstrip("/")
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://personal-ai.local",
            "X-Title": "Personal AI Agent - Vollduplex Orbi",
        }
        client = self._http_client_holen()
        async with client.stream(
            "POST",
            f"{base_url}/chat/completions",
            headers=headers,
            json=payload,
        ) as response:
            if response.status_code != 200:
                err_text = await response.aread()
                logger.error("OpenRouter HTTP %d: %s", response.status_code, err_text)
                yield {"_http_error": response.status_code}
                return
            async for line in response.aiter_lines():
                if gen != self._turn_generation or self.interrupt_event.is_set():
                    return
                if not line or not line.startswith("data: "):
                    continue
                data_str = line[6:].strip()
                if data_str == "[DONE]":
                    break
                try:
                    yield json.loads(data_str)
                except Exception:
                    continue

    async def _tool_ausfuehren(self, fn_name: str, fn_args_raw: str, nutzer_text: str = "") -> tuple[str, Optional[Dict[str, Any]]]:
        """Fuehrt dispatch_background_job oder ein Portfolio-Werkzeug nicht-blockierend aus."""
        if fn_name == "dispatch_background_job":
            task_desc = ""
            try:
                parsed = json.loads(fn_args_raw or "{}")
                if isinstance(parsed, dict):
                    task_desc = str(parsed.get("task_description") or "")
            except Exception:
                task_desc = ""
            task = asyncio.create_task(asyncio.to_thread(dispatch_background_job, task_desc or "Aufgabe"))
            self._active_tool_task = task
            try:
                job = await task
            finally:
                if self._active_tool_task is task:
                    self._active_tool_task = None
            return json.dumps(job, ensure_ascii=False), job

        if fn_name == "web_suche":
            aufruf = asyncio.to_thread(self._im_web_suchen, fn_args_raw, nutzer_text)
        else:
            aufruf = asyncio.to_thread(self._werkzeug_text, fn_name, fn_args_raw or "{}")
        task = asyncio.create_task(aufruf)
        self._active_tool_task = task
        try:
            return await asyncio.wait_for(task, WERKZEUG_WARTEN_S), None
        except asyncio.TimeoutError:
            logger.warning("Sprachgespräch: Werkzeug %s nach %.0f s nicht fertig", fn_name, WERKZEUG_WARTEN_S)
            return "Dauert zu lange, noch kein Ergebnis. Sag das offen; ob es noch fertig wird, ist unklar.", None
        except Exception as e:
            logger.warning("Sprachgespräch: Werkzeug %s fehlgeschlagen (%s)", fn_name, type(e).__name__)
            return "Fehlgeschlagen, kein Ergebnis.", None
        finally:
            if self._active_tool_task is task:
                self._active_tool_task = None

    @staticmethod
    def _werkzeug_text(name: str, argumente: str) -> str:
        return werkzeuge.ausfuehren(name, argumente).text

    def _im_web_suchen(self, argumente: str, nutzer_text: str) -> str:
        """Gleicher Schutz wie im Chat: nur der geprüfte Suchtext geht ins Netz, nie Verlauf oder Namen."""
        if not self.session.websuche_an:
            return "Websuche ist aus."
        anfrage = str(werkzeuge._args_lesen(argumente).get("anfrage") or "")
        return web_suche.suchen(anfrage, nutzer_text, max_laenge=web_suche.MAX_ANFRAGE_MODELL).text

    async def _stream_openrouter_sentences(self, user_text: str, gen: int) -> None:
        werkzeuge.neue_nachricht()
        api_key = getattr(settings, "openrouter_api_key", "")
        model = settings.llm_model

        tts_task = asyncio.create_task(self._tts_stream_consumer(gen))
        self._active_tts_task = tts_task
        gesprochen_teile: List[str] = []
        abgebrochen = False

        async def _satz_einreihen(satz: str, filler: bool = False) -> None:
            if not satz or gen != self._turn_generation or self.interrupt_event.is_set():
                return
            evt: Dict[str, Any] = {"type": "llm_sentence", "sentence": satz}
            if filler:
                evt["filler"] = True
            else:
                gesprochen_teile.append(satz)
                self._antwort_begonnen = True
                if warten is not None:
                    warten.cancel()
            await self.speaker_output_queue.put(evt)
            self.tts_sentence_queue.put_nowait(satz)

        async def _lebenszeichen() -> None:
            await asyncio.sleep(WARTEHINWEIS_S)
            await _satz_einreihen("Das dauert noch einen Moment.", filler=True)

        gesagt: Set[str] = set()
        geantwortet, ansage_bis = False, 0.0
        warten: Optional[asyncio.Task] = None
        try:
            if not api_key and self._llm_stream_fn is None:
                logger.warning("OpenRouter API-Schluessel fehlt fuer Live Voice Call.")
                await _satz_einreihen("Ich bin bereit, aber mein Sprachmodell hat noch keinen API-Schlüssel.")
                return

            web_an = self.session.websuche_an
            system_prompt = ORBI_VOICE_SYSTEM_PROMPT + ANSAGE_HINWEIS + (WEB_AN if web_an else WEB_AUS) + werkzeuge.heute_hinweis()
            if getattr(self.session, "car_mode", False):
                system_prompt += CAR_MODE_ZUSATZ

            turn_messages: List[Dict[str, Any]] = [
                {"role": "system", "content": system_prompt},
                *list(self.conversation_history[-MAX_HISTORY_MESSAGES:]),
                {"role": "user", "content": user_text},
            ]

            tools = [
                {
                    "type": "function",
                    "function": {
                        "name": "dispatch_background_job",
                        "description": "Erstellt einen Hintergrundauftrag fuer komplexe Programmier- oder Systemaufgaben im Auftragsbuch.",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "task_description": {
                                    "type": "string",
                                    "description": "Detaillierte Beschreibung der auszufuehrenden Programmier- oder Systemaufgabe.",
                                }
                            },
                            "required": ["task_description"],
                        },
                    },
                },
                *(s for s in werkzeuge.schemata() if web_an or s["function"]["name"] != "web_suche"),
            ]

            schluss = False
            for runde in range(MAX_VOICE_TOOL_ROUNDS + 1):
                if gen != self._turn_generation or self.interrupt_event.is_set():
                    abgebrochen = True
                    return

                erzwinge_antwort = schluss or runde >= MAX_VOICE_TOOL_ROUNDS
                raw_payload: Dict[str, Any] = {
                    "model": model,
                    "messages": turn_messages,
                    "stream": True,
                    "max_tokens": 1200,        # Nachdenken zählt mit; die Kürze regelt der Auftrag oben
                    "temperature": 0.5,
                }
                if erzwinge_antwort:
                    raw_payload["messages"] = [*turn_messages, {"role": "system", "content": SCHLUSS_HINWEIS}]
                else:
                    raw_payload.update(tools=tools, tool_choice="auto")
                payload = openrouter_client.haerte_payload(raw_payload)

                aggregator = SentenceAggregator()
                tool_calls_map: Dict[int, Dict[str, str]] = {}
                runden_text: List[str] = []
                http_fehler = False

                async for chunk in self._iter_llm_chunks(payload, gen):
                    if gen != self._turn_generation or self.interrupt_event.is_set():
                        abgebrochen = True
                        return
                    if isinstance(chunk, dict) and "_http_error" in chunk:
                        http_fehler = True
                        break

                    choices = chunk.get("choices", []) if isinstance(chunk, dict) else []
                    if not choices:
                        continue
                    delta = choices[0].get("delta", {}) or {}

                    for tc in delta.get("tool_calls") or []:
                        idx = int(tc.get("index", 0) or 0)
                        ziel = tool_calls_map.setdefault(idx, {"id": tc.get("id") or f"call_{runde}_{idx}", "name": "", "arguments": ""})
                        if tc.get("id"):
                            ziel["id"] = str(tc["id"])
                        fn = tc.get("function") or {}
                        if fn.get("name"):
                            ziel["name"] += str(fn["name"])
                        if fn.get("arguments"):
                            ziel["arguments"] += str(fn["arguments"])

                    content = delta.get("content")
                    if content:
                        runden_text.append(content)
                        for s in aggregator.push_token(content):
                            await _satz_einreihen(s)

                if http_fehler:
                    geantwortet = True
                    await _satz_einreihen("Entschuldige, ich konnte gerade keine Verbindung zum Modell aufbauen.")
                    return

                rest = aggregator.flush()
                if rest:
                    await _satz_einreihen(rest)

                if not tool_calls_map or erzwinge_antwort:
                    geantwortet = bool("".join(runden_text).strip())
                    if geantwortet or erzwinge_antwort:
                        break
                    schluss = True             # leer geblieben: einmal mit klarem Auftrag nachfassen
                    continue

                # Werkzeuge ausfuehren und sofort waehrenddessen einen Voice-Filler sprechen ("Weiterdenken")
                ordered_calls = [
                    {
                        "id": tc["id"],
                        "type": "function",
                        "function": {"name": tc["name"], "arguments": tc["arguments"] or "{}"},
                    }
                    for _, tc in sorted(tool_calls_map.items())
                    if tc.get("name")
                ]
                if not ordered_calls:
                    schluss = True
                    continue

                self._antwort_begonnen = False     # Was bisher zu hören war, war nur die Ansage
                if time.monotonic() >= ansage_bis:  # Läuft die letzte Ansage noch, würde eine weitere nur die Antwort aufhalten
                    satz = ansage(ordered_calls, gesagt)
                    ansage_bis = time.monotonic() + 1.0 + len(satz) * 0.08
                    await _satz_einreihen(satz, filler=True)
                if warten is None:
                    warten = asyncio.create_task(_lebenszeichen())

                turn_messages.append({
                    "role": "assistant",
                    "content": "".join(runden_text) or None,
                    "tool_calls": ordered_calls,
                })

                for call in ordered_calls:
                    if gen != self._turn_generation or self.interrupt_event.is_set():
                        abgebrochen = True
                        return
                    fn_name = call["function"]["name"]
                    fn_args = call["function"]["arguments"]
                    detail = werkzeuge.status_text(fn_name, fn_args) if fn_name in werkzeuge.REGISTER else "🔧 startet Hintergrundauftrag …"
                    await self.speaker_output_queue.put({
                        "type": "tool_status",
                        "tool": fn_name,
                        "detail": detail,
                        "session_id": self.session.session_id,
                    })
                    res_text, bg_job = await self._tool_ausfuehren(fn_name, fn_args, user_text)
                    if bg_job is not None:
                        await self.speaker_output_queue.put({"type": "background_job", "job": bg_job})
                    turn_messages.append({
                        "role": "tool",
                        "tool_call_id": call["id"],
                        "content": res_text,
                    })

            if not geantwortet:
                logger.warning("Sprachgespräch: Modell blieb ohne Antwort (%d Werkzeugrunden).", runde)
                await _satz_einreihen(KEINE_ANTWORT)

            if not abgebrochen and gesprochen_teile and gen == self._turn_generation and not self.interrupt_event.is_set():
                antwort_voll = " ".join(gesprochen_teile).strip()
                if antwort_voll:
                    antwort_event = await self._chat_event_async("assistant", antwort_voll)
                    if gen != self._turn_generation or self.interrupt_event.is_set() or self.session.state == VoiceSessionState.HANGUP:
                        return
                    if antwort_event:
                        await self.speaker_output_queue.put(antwort_event)
                    self.conversation_history.extend([
                        {"role": "user", "content": user_text},
                        {"role": "assistant", "content": antwort_voll},
                    ])
                    if len(self.conversation_history) > MAX_HISTORY_MESSAGES:
                        self.conversation_history = self.conversation_history[-MAX_HISTORY_MESSAGES:]

        except asyncio.CancelledError:
            abgebrochen = True
            logger.info("OpenRouter-Stream abgebrochen (Barge-In / Generation Guard)")
            raise
        except Exception as e:
            logger.exception("Fehler beim SSE-Stream von OpenRouter: %s", type(e).__name__)
            if not geantwortet:
                await _satz_einreihen(FEHLER_ANTWORT)
        finally:
            if warten is not None:
                warten.cancel()
            if abgebrochen or gen != self._turn_generation or self.interrupt_event.is_set():
                if not tts_task.done():
                    tts_task.cancel()
            else:
                self.tts_sentence_queue.put_nowait(_TTS_ENDE)
            try:
                await tts_task
            except asyncio.CancelledError:
                pass
            if self._active_tts_task is tts_task:
                self._active_tts_task = None
            if not abgebrochen and gen == self._turn_generation and not self.interrupt_event.is_set():
                self._zurueck_zu_idle("turn_done", event_type="turn_done")

    async def consume_tts_sentence(self, satz: str, gen: int) -> None:
        """Synthetisiert und sendet einen einzelnen Teilsatz (nicht-blockierend via to_thread)."""
        await self._nachfrage_abwarten()
        if gen != self._turn_generation or self.interrupt_event.is_set():
            return

        self.session.transition(VoiceSessionState.SPEAKING, "tts_speaking")

        try:
            mp3_bytes = await asyncio.to_thread(self._tts_fn, satz)
        except Exception as e:
            logger.error("TTS-Synthese fehlgeschlagen: %s", e)
            mp3_bytes = None

        await self._nachfrage_abwarten()
        if gen != self._turn_generation or self.interrupt_event.is_set():
            logger.info("Veraltetes TTS-Audio (Gen %d vs %d) verworfen.", gen, self._turn_generation)
            return

        # Erst jetzt ist etwas zu hoeren. Frueher gemeldet, braeche das Handy beim Zwischenruf sofort ab (#795).
        await self.speaker_output_queue.put({
            "type": "state_change",
            "state": VoiceSessionState.SPEAKING.value,
            "session_id": self.session.session_id,
        })
        if mp3_bytes:
            audio_b64 = base64.b64encode(mp3_bytes).decode("ascii")
            self._wiedergabe_merken(satz)
            await self.speaker_output_queue.put({
                "type": "tts_audio",
                "sentence": satz,
                "audio_b64": audio_b64,
                "state": self.session.state.value,
                "session_id": self.session.session_id,
            })
        else:
            await self.speaker_output_queue.put({
                "type": "tts_fallback",
                "sentence": satz,
                "state": self.session.state.value,
                "session_id": self.session.session_id,
            })


class VoiceSessionState(str, enum.Enum):
    IDLE = "idle"
    RINGING = "ringing"
    CONNECTED = "connected"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    INTERRUPTED = "interrupted"
    HANGUP = "hangup"


class VoiceSession:
    """Repraesentiert eine einzelne bidirektionale Sprach- oder Telefonsitzung."""

    def __init__(
        self,
        session_id: str,
        mode: str = "voice_chat",
        caller_id: Optional[str] = None,
        vad_sensitivity: float = 0.5,
        silence_threshold_ms: int = STANDARD_STILLE_MS,
        car_mode: bool = False,
        conversation_id: Optional[str] = None,
    ) -> None:
        self.session_id: str = session_id
        self.conversation_id: str = chat_verlauf._get_or_create_conversation(conversation_id)
        self.mode: str = mode  # "voice_chat", "car_call" oder "telephony"
        self.car_mode: bool = bool(car_mode) or (mode == "car_call")
        self.websuche_an: bool = False       # Schalter „Web“ der Oberfläche, kommt mit jeder Verbindung (#875)
        self.caller_id: Optional[str] = caller_id
        self.state: VoiceSessionState = (
            VoiceSessionState.RINGING if mode == "telephony" else VoiceSessionState.IDLE
        )
        self.vad_sensitivity: float = vad_sensitivity
        self.silence_threshold_ms: int = silence_threshold_ms
        self.created_at: float = time.monotonic()
        self.last_activity: float = self.created_at

        # Statistiken & Metriken
        self.barge_in_count: int = 0
        self.packets_received: int = 0
        self.packets_sent: int = 0
        self.events_log: List[Dict[str, Any]] = []

        # Vollduplex-Pipeline an jede VoiceSession anbinden
        self.pipeline: FullDuplexVoicePipeline = FullDuplexVoicePipeline(self)

        self._record_event("created", f"Mode: {mode}, Caller: {caller_id}")

    def _record_event(self, event_type: str, details: str = "") -> None:
        self.events_log.append({
            "timestamp": time.monotonic() - self.created_at,
            "type": event_type,
            "details": details,
            "state": self.state.value,
        })
        if len(self.events_log) > 50:
            self.events_log.pop(0)

    def transition(self, new_state: VoiceSessionState, reason: str = "") -> bool:
        """Fuehrt einen Zustandsuebergang durch, wenn dieser zulaessig ist."""
        self.last_activity = time.monotonic()
        alt = self.state

        # Unzulaessige Uebergaenge aus HANGUP verhindern
        if alt == VoiceSessionState.HANGUP and new_state != VoiceSessionState.HANGUP:
            logger.warning(
                "Ungueltiger Uebergang fuer Session %s von %s nach %s",
                self.session_id, alt.value, new_state.value,
            )
            return False

        self.state = new_state
        self._record_event("transition", f"{alt.value} -> {new_state.value} ({reason})")
        logger.info(
            "VoiceSession %s: %s -> %s [%s]",
            self.session_id, alt.value, new_state.value, reason,
        )
        return True

    def interrupt(self) -> bool:
        """Löst sofortigen Barge-In aus: Agent stoppt Sprache, geht zurueck in LISTENING."""
        self.last_activity = time.monotonic()
        self.barge_in_count += 1
        self._record_event("barge_in", f"Abbruch bei Count {self.barge_in_count}")
        self.state = VoiceSessionState.INTERRUPTED
        logger.info("VoiceSession %s: Barge-In ausgeloest (Unterbrechung)", self.session_id)
        # Sofort in LISTENING fuer neue Worte ueberfuehren
        self.state = VoiceSessionState.LISTENING
        return True

    def handle_audio_chunk(self, chunk: bytes) -> Dict[str, Any]:
        """Empfaengt einen Audioblock (PCM / Opus), prueft Lautstaerke und aktualisiert Zustand."""
        self.last_activity = time.monotonic()
        self.packets_received += 1

        # Automatische Ueberfuehrung von IDLE oder CONNECTED nach LISTENING bei Audiodaten
        if self.state in (VoiceSessionState.IDLE, VoiceSessionState.CONNECTED):
            self.transition(VoiceSessionState.LISTENING, "audio_input_started")

        return {
            "session_id": self.session_id,
            "state": self.state.value,
            "bytes_received": len(chunk),
            "total_packets": self.packets_received,
        }

    def handle_telephony_event(self, event_type: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Reagiert auf Telefonie-Ereignisse (call.start, call.speech, call.dtmf, call.end)."""
        self.last_activity = time.monotonic()
        self._record_event("telephony_event", f"{event_type}: {payload}")

        if event_type == "call.start":
            self.transition(VoiceSessionState.CONNECTED, "call_answered")
        elif event_type == "call.speech":
            if self.state == VoiceSessionState.SPEAKING:
                self.interrupt()
            else:
                self.transition(VoiceSessionState.LISTENING, "caller_speaking")
        elif event_type == "call.end":
            self.transition(VoiceSessionState.HANGUP, "remote_hangup")
        elif event_type == "call.dtmf":
            self._record_event("dtmf", str(payload.get("digit", "")))

        return {
            "session_id": self.session_id,
            "state": self.state.value,
            "event": event_type,
            "handled": True,
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "session_id": self.session_id,
            "mode": self.mode,
            "car_mode": self.car_mode,
            "turn_count": len(self.pipeline.conversation_history) // 2,
            "caller_id": self.caller_id,
            "state": self.state.value,
            "vad_sensitivity": self.vad_sensitivity,
            "silence_threshold_ms": self.silence_threshold_ms,
            "barge_in_count": self.barge_in_count,
            "packets_received": self.packets_received,
            "packets_sent": self.packets_sent,
            "uptime_seconds": round(time.monotonic() - self.created_at, 2),
            "idle_seconds": round(time.monotonic() - self.last_activity, 2),
            "recent_events": self.events_log[-10:],
        }


class VoiceSessionManager:
    """Verwaltet alle aktiven Voice- und Telefon-Sessions."""

    def __init__(self) -> None:
        self._sessions: Dict[str, VoiceSession] = {}

    def create_session(
        self,
        session_id: Optional[str] = None,
        mode: str = "voice_chat",
        caller_id: Optional[str] = None,
        vad_sensitivity: float = 0.5,
        silence_threshold_ms: int = STANDARD_STILLE_MS,
        car_mode: bool = False,
        conversation_id: Optional[str] = None,
    ) -> VoiceSession:
        """Erzeugt und registriert eine neue Voice- oder Telefon-Session."""
        sid = session_id or f"voice_{uuid.uuid4().hex[:12]}"
        session = VoiceSession(
            session_id=sid,
            mode=mode,
            caller_id=caller_id,
            vad_sensitivity=vad_sensitivity,
            silence_threshold_ms=silence_threshold_ms,
            car_mode=car_mode,
            conversation_id=conversation_id,
        )
        self._sessions[sid] = session
        logger.info("Neue VoiceSession registriert: %s (Mode: %s)", sid, mode)
        return session

    def get_session(self, session_id: str) -> Optional[VoiceSession]:
        return self._sessions.get(session_id)

    def close_session(self, session_id: str, reason: str = "normal_close") -> bool:
        session = self._sessions.get(session_id)
        if not session:
            return False
        session.transition(VoiceSessionState.HANGUP, reason)
        del self._sessions[session_id]
        logger.info("VoiceSession %s geschlossen und entfernt (%s)", session_id, reason)
        return True

    def cleanup_expired(self, max_idle_seconds: int = 1800) -> int:
        """Raeumt inaktive Sitzungen auf."""
        jetzt = time.monotonic()
        abgelaufen = [
            sid for sid, sess in self._sessions.items()
            if (jetzt - sess.last_activity) > max_idle_seconds
            or sess.state == VoiceSessionState.HANGUP
        ]
        for sid in abgelaufen:
            self._sessions.pop(sid, None)
        if abgelaufen:
            logger.info("%d abgelaufene VoiceSessions bereinigt", len(abgelaufen))
        return len(abgelaufen)

    def list_active(self) -> List[Dict[str, Any]]:
        return [sess.to_dict() for sess in self._sessions.values()]


# Globaler Singleton-Manager
voice_session_manager = VoiceSessionManager()
