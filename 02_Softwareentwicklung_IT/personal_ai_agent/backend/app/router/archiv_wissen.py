"""
Router: Wissensspeicher — Zeitachse, Original-Nachlesen, Bewusstsein.

  GET /api/archiv/wissen/statistik    Anzahl Gespräche/Nachrichten je Quelle,
                                      Zeitraum, Themen-Häufigkeit
  GET /api/archiv/wissen/chronik      älteste/neueste Gespräche mit Datum+Thema
  GET /api/archiv/wissen/frage        Hybridsuche, Treffer zeitlich sortiert
  GET /api/archiv/wissen/original     Originaltext einer Fundstelle + Kontext
  GET /api/archiv/wissen/ueberblick   Prompt-Baustein „was mein Agent weiß"
  GET /api/archiv/wissen/anlass-vorschlaege  Rein lesende Anlass-Vorschlaege (#635)
  GET /api/archiv/wissen/graph/status        Kennzahlen des SQLite-Beziehungsgraphs (#814)
  GET /api/archiv/wissen/graph/suchen        1-/2-Hop-Suche im Beziehungsgraph (#814)
  GET /api/archiv/wissen/erkenntnisse        Gezielter Abruf/Liste von Erkenntnissen (#698)
  POST /api/archiv/wissen/erkenntnisse/vorschlagen  Vorschlaege lokal ableiten (nur Zahlen, #698)
  POST /api/archiv/wissen/erkenntnisse/entscheiden  Vorschlag bestaetigen/verwerfen (#698)

Diese Datei ist absichtlich **neu und separat** von ``router/archiv.py``
(dort stehen ``/status`` und ``/suche``): Der Haupt-Agent hängt sie mit einer
Zeile in ``app/main.py`` ein, ohne dass zwei Stränge dieselbe Datei anfassen.

Einhängen in ``app/main.py``::

    from app.router import ..., archiv_wissen        # Import ergänzen
    app.include_router(archiv_wissen.router)         # neben den anderen

Sicherheit: Nur lesend. Die Archivinhalte bleiben auf dem Gerät; nach außen
geht höchstens die Suchfrage zur Einbettung (siehe ``archiv_suche.py``).
"""

from __future__ import annotations

import logging
from typing import Any, Dict

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services.archiv_suche import ArchivSuche, archiv_suche

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/archiv/wissen", tags=["archiv-wissen"])


def _dienst(service: Any = None) -> ArchivSuche:
    """Der Archiv-Dienst — in Tests durch eine Attrappe ersetzbar.

    Bewusst ein Argument statt eines Modul-Imports im Rumpf: So kann der
    Testclient einen winzigen Index im ``tmp_path`` unterjubeln, ohne dass
    das echte Archiv angefasst wird.
    """
    return service or archiv_suche


# Bewusst `def` statt `async def`: SQLite und die Vektorrechnung blockieren.
# Als Coroutine würden sie den Event-Loop und damit laufende Chat-Streams
# aufhalten; synchron schiebt FastAPI sie in einen Threadpool.
@router.get("/statistik")
def statistik() -> Dict[str, Any]:
    """Was steckt im Wissensspeicher — Zahlen je Quelle, Zeitraum, Themen."""
    return _dienst().statistik()


@router.get("/chronik")
def chronik(
    richtung: str = Query(default="alt", pattern="^(alt|neu)$"),
    limit: int = Query(default=10, ge=1, le=200),
) -> Dict[str, Any]:
    """Die ältesten oder die neuesten Gespräche — Datum, Quelle, Thema."""
    return _dienst().chronik(richtung=richtung, limit=limit)


@router.get("/frage")
def frage(
    q: str = Query(..., min_length=2, description="Frage oder Stichwort"),
    top_k: int = Query(default=5, ge=1, le=20),
    modus: str = Query(default="hybrid", pattern="^(hybrid|volltext|vektor)$"),
) -> Dict[str, Any]:
    """Hybrid suchen und die Treffer **zeitlich sortiert** zurückgeben.

    Das Ergebnis trägt immer ``sicher``/``grund``; bei ``sicher: false``
    steht eine fertige ``rueckfrage`` an Sebastian darin statt einer
    behaupteten Antwort. Jeder Treffer trägt einen ``zeiger`` ins Original.
    """
    return _dienst().hybrid(q, top_k=top_k, modus=modus)


@router.get("/original")
def original(
    chat_kennung: str = Query(..., min_length=1, description="conversation_id aus dem Zeiger"),
    ordinal: int = Query(..., ge=0, description="Nachrichten-Ordinal aus dem Zeiger"),
    kontext: int = Query(default=1, ge=0, le=10, description="Nachrichten davor/danach"),
) -> Dict[str, Any]:
    """Den **unveränderten** Originaltext der Fundstelle nachlesen.

    Stufe 2 der Suche: Der Treffer zeigt *wo*, hier steht *was* — gekürzt
    wird nichts.
    """
    return _dienst().original(chat_kennung=chat_kennung, ordinal=ordinal, kontext=kontext)


@router.get("/ueberblick")
def ueberblick() -> Dict[str, Any]:
    """Der Baustein „was mein Agent weiß" — Quellen, Zeitraum, Regeln.

    Enthält bewusst keine Archivinhalte, nur Kennzahlen und die Nutzungsregel
    („vor der Web-Suche zuerst hier suchen"). Gedacht zum Einbau in den
    System-Prompt — Einbauort steht in ``docs/konzept-wissensspeicher.md``.
    """
    return _dienst().ueberblick()


@router.get("/anlass-vorschlaege")
def anlass_vorschlaege(
    abstand_tage: int = Query(default=1, ge=0, le=14, description="Max. Tagesabstand im selben Chat"),
    min_bilder: int = Query(default=1, ge=1, le=50, description="Mindestzahl Bilder je Vorschlag"),
    limit: int = Query(default=20, ge=1, le=100, description="Hoechstzahl Vorschlaege"),
    chat: str = Query(default="", description="Optionaler Filter auf Chat-Titel oder -Kennung"),
) -> Dict[str, Any]:
    """Rein lesende Anlass-Vorschlaege aus WhatsApp-Bildern & -Nachrichten (#635 Schritt 3).

    Legt keine Anlaesse an und veraendert keine bestehenden Daten.
    """
    from app.services.whatsapp_anlass_vorschlaege import anlass_vorschlaege_aus_chat

    return anlass_vorschlaege_aus_chat(
        _dienst().pfad,
        abstand_tage=abstand_tage,
        min_bilder=min_bilder,
        max_vorschlaege=limit,
        chat_filter=chat or None,
    )


@router.get("/graph/status")
def graph_status() -> Dict[str, Any]:
    """Kennzahlen des SQLite-Beziehungsgraphs (Knoten, aktive/ueberholte Kanten, #814 Teil 3)."""
    from app.services.beziehungen_graph import graph_status_lesen

    return graph_status_lesen(_dienst().pfad)


@router.get("/graph/suchen")
def graph_suchen(
    frage: str = Query(..., min_length=2, max_length=300, description="Frage oder Name eines Knotens"),
    max_tiefe: int = Query(default=2, ge=1, le=3, description="Maximale Hop-Tiefe (1-3)"),
    limit: int = Query(default=12, ge=1, le=30, description="Hoechstzahl Treffer"),
) -> Dict[str, Any]:
    """Rein lesende 1- bis 3-Hop-Suche im SQLite-Beziehungsgraph mit Pflicht-Fundstellen (#814 Teil 3)."""
    from app.services.beziehungen_graph import graph_suchen_lesen

    return graph_suchen_lesen(_dienst().pfad, frage, max_tiefe=max_tiefe, limit=limit)


class ErkenntnisEntscheidung(BaseModel):
    id: int = Field(..., ge=1)
    entscheidung: str = Field(..., pattern="^(bestaetigt|verworfen)$")


class ErkenntnisVorschlagAnfrage(BaseModel):
    limit: int = Field(default=30, ge=1, le=200)
    stichprobe: int | None = Field(default=None, ge=1, le=500)


@router.get("/erkenntnisse")
def erkenntnisse(
    frage: str = Query(default="", max_length=300, description="Optionale Suchfrage fuer gezielte Auswahl"),
    status: str = Query(default="bestaetigt", pattern="^(vorschlag|bestaetigt|verworfen)$"),
    limit: int = Query(default=5, ge=1, le=50),
) -> Dict[str, Any]:
    """Liest gezielt passende bestaetigte Erkenntnisse (mit ``frage``) oder listet nach Status (#698)."""
    from app.services.archiv_erkenntnisse import erkenntnisse_auflisten, passende_erkenntnisse_suchen

    if frage.strip():
        return passende_erkenntnisse_suchen(_dienst().pfad, frage, limit=limit, nur_bestaetigt=(status == "bestaetigt"))
    return erkenntnisse_auflisten(_dienst().pfad, status=status, limit=limit)


@router.post("/erkenntnisse/vorschlagen")
def erkenntnisse_vorschlagen_route(anfrage: ErkenntnisVorschlagAnfrage | None = None) -> Dict[str, Any]:
    """Leitet lokal Erkenntnis-Vorschlaege aus Nutzer-Nachrichten ab (nur Zaehlwerte, 0,00 USD, #698)."""
    from app.services.archiv_erkenntnisse import erkenntnisse_vorschlagen

    cfg = anfrage or ErkenntnisVorschlagAnfrage()
    return erkenntnisse_vorschlagen(_dienst().pfad, limit=cfg.limit, stichprobe=cfg.stichprobe)


@router.post("/erkenntnisse/entscheiden")
def erkenntnisse_entscheiden(anfrage: ErkenntnisEntscheidung) -> Dict[str, Any]:
    """Bestaetigt oder verwirft einen Erkenntnis-Vorschlag (kein hartes Loeschen, #698)."""
    from app.services.archiv_erkenntnisse import erkenntnis_entscheiden

    erg = erkenntnis_entscheiden(_dienst().pfad, anfrage.id, anfrage.entscheidung)
    if not erg.get("ok"):
        code = 404 if erg.get("grund") in ("nicht_gefunden", "ohne_daten") else 400
        raise HTTPException(status_code=code, detail=erg.get("grund") or "Entscheidung fehlgeschlagen.")
    return erg
