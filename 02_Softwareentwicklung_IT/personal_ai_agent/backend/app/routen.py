"""Alle Routen einer App, unabhängig von der FastAPI-Version (Issue #806).

Neuere FastAPI-Versionen führen eingehängte Router als ein Element in ``app.routes``. Wer dort nur Pfade sucht, findet
nichts mehr. ``iter_route_contexts`` ist der öffentliche Weg zu den einzelnen Routen samt geerbtem Schutz.
"""
from fastapi.routing import APIRoute


def alle_routen(app) -> list:
    try:
        from fastapi.routing import iter_route_contexts
    except ImportError:                          # ältere Versionen führen die Routen flach
        return list(app.routes)
    return list(iter_route_contexts(app.routes))


def ist_api_route(route) -> bool:
    return isinstance(getattr(route, "original_route", route), APIRoute)
