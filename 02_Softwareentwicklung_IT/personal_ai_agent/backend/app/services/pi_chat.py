"""Expliziter Pi-Auftrag im Coding-Faden, ohne PC, Archiv oder Chatkontext."""
import asyncio
import os
from pathlib import Path

from app.config import settings

SKRIPT = Path(__file__).resolve().parents[3] / "termux" / "pi-fix.sh"
LIMIT = 1800


async def antwort(request):
    teile = request.message.strip().split(maxsplit=1)
    if request.conversation_id != "conv_code" or not teile or teile[0] != "/pi":
        return None
    if len(teile) < 2:
        return "Mit /pi und einem technischen Auftrag erhältst du einen Patchvorschlag. Nur Code ohne private Daten angeben."
    if request.files or request.no_retention or request.ziel == "pc":
        return "Pi nicht gestartet. Anhänge, PC-Ziel oder erzwungene Speicherungssperre sind für diesen Weg nicht unterstützt."
    modell = settings.pi_fix_model.strip()
    if not modell:
        return "Pi ist nicht eingerichtet. PI_FIX_MODEL in Termux festlegen. Kein Ersatzmodell gestartet."
    if not settings.openrouter_api_key.strip():
        return "Pi ist nicht eingerichtet. OpenRouter-Zugang fehlt."
    env = {k: os.environ[k] for k in ("PATH", "PREFIX", "TMPDIR", "LANG", "SYSTEMROOT", "WINDIR") if k in os.environ}
    env.update(PI_FIX_MODEL=modell, OPENROUTER_API_KEY=settings.openrouter_api_key)
    try:
        prozess = await asyncio.create_subprocess_exec(
            "bash", str(SKRIPT), stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
            start_new_session=True, env=env,
        )
        try:
            ausgabe, _ = await asyncio.wait_for(prozess.communicate(teile[1].encode()), 120)
        except (asyncio.TimeoutError, asyncio.CancelledError):
            import signal
            from contextlib import suppress
            with suppress(ProcessLookupError):
                os.killpg(prozess.pid, signal.SIGKILL)
            await prozess.wait()
            raise
    except asyncio.TimeoutError:
        return "Pi wurde nach 120 Sekunden beendet."
    except (OSError, NotImplementedError, ValueError):
        return "Pi konnte in Termux nicht gestartet werden."
    text = ausgabe.decode("utf-8", errors="replace").strip()
    if prozess.returncode or not text:
        return "Pi lieferte keinen Vorschlag. Bitte Installation und Modell prüfen."
    ende = "\n… (gekürzt)" if len(text) > LIMIT else ""
    return "Pi · Vorschlag, nicht angewendet\n\n" + text[:LIMIT] + ende
