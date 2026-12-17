"""pruefer-nurlesen - Hermes darf als Pruefer nur lesen.

Quelle im Repo: ``02_Softwareentwicklung_IT/personal_ai_agent/tools/pruefkreis/
hermes_plugin/pruefer-nurlesen``; eingerichtet wird es mit
``pruefkreis.py einrichten`` (Kopie nach ``%LOCALAPPDATA%/hermes/plugins``).

Warum: ``hermes -z`` setzt ``HERMES_YOLO_MODE=1`` und nimmt die konfigurierten
Werkzeuge; einen Nur-Lese-Werkzeugsatz gibt es nicht (``file`` enthaelt
``write_file`` und ``patch``). Der Pruefkreis setzt beim Prueferlauf
``HERMES_PRUEFER_NURLESEN=1`` - nur dann sperrt dieser Haken.

Hermes ignoriert ein ``block`` OHNE ``message`` still
(``hermes_cli/plugins.py``: "A block directive requires a message") -
die Meldung ist deshalb Pflicht.
"""
import os
from typing import Any, Optional

VERSION = "1.0.0"
SCHALTER = "HERMES_PRUEFER_NURLESEN"
ERLAUBT = frozenset({"read_file", "search_files", "todo_list"})


def aktiv() -> bool:
    return os.environ.get(SCHALTER) == "1"


def vor_werkzeug(tool_name: str = "", **_kw: Any) -> Optional[dict]:
    """``pre_tool_call``: alles ausser der Erlaubnisliste sperren - nur im Prueferlauf."""
    try:
        if not aktiv() or tool_name in ERLAUBT:
            return None
        return {"action": "block",
                "message": f"Pruefer darf dieses Werkzeug nicht verwenden: {tool_name or '(ohne Namen)'}"
                           " - der Pruefkreis-Lauf ist nur lesend."}
    except Exception:  # nie werfen: im Zweifel sperren, mit Meldung
        return {"action": "block", "message": "Pruefer darf dieses Werkzeug nicht verwenden (Sperrfehler)."}


def register(ctx: Any) -> None:
    ctx.register_hook("pre_tool_call", vor_werkzeug)
