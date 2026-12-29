# 29.12.2026: FastAPI und python-dotenv aktualisiert (#806)

- `fastapi` von 0.111.0 auf 0.168.5, damit auch das darunterliegende Starlette. Für die alte Starlette-Version 0.37.2 führt
  PyPI mehrere gemeldete Sicherheitslücken, für die neue FastAPI-Version keine.
- `python-dotenv` mindestens 1.2.4.
- `uvicorn` bleibt bei 0.29.0. Das Anheben braucht eine Probe am Handy und läuft als #142.

**Warum die automatische Prüfung rot war:** Neue FastAPI-Versionen führen eingehängte Bereiche in `app.routes` als ein Element.
Tests und der Selbsttest der App suchten dort nach einzelnen Pfaden und fanden nichts. Der Selbsttest hätte deshalb gemeldet,
Spracherkennung und Vorlesen fehlten, obwohl beides läuft.

**Behoben:** `backend/app/routen.py` holt die Routen über die öffentliche Funktion `iter_route_contexts` von FastAPI. Mit
älteren Versionen geht es weiter wie bisher.

**Schutz belegt:** `backend/tests/test_schutz_wirkt.py` ruft jede geschützte Route ohne Schlüssel auf und verlangt eine
Ablehnung, auch für die Sprachverbindung. Vorher war nur die Verdrahtung geprüft.

**Am Handy:** Der Kreispfeil aktualisiert nur den Code, nicht die Pakete. Dort läuft die installierte FastAPI-Version weiter,
bis sie von Hand oder beim Wiederherstellen neu installiert wird. Der Code passt zu beiden Versionen.
