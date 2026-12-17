# typeFREE — Azure Edition

Diktat-Service und Windows-Client: Mikrofon → Server → Azure AI Speech (F0) → optionale
Glättung → Text, optional direkt ins aktive Fenster eingefügt.

## Server starten

```bash
cd 03_Azure_Projects
./.venv/Scripts/python.exe -m uvicorn TypeFree.server.main:app --port 8101
```

Endpunkte: `GET /healthz` · `POST /api/v1/transcribe` (nur STT) · `POST /api/v1/dictate`
(STT + Glättung) · `POST /api/v1/smooth` (nur Glättung). Interaktive Doku: `http://127.0.0.1:8101/docs`.

## Client benutzen

```bash
./.venv/Scripts/python.exe TypeFree/client/app.py --datei probe.wav
./.venv/Scripts/python.exe TypeFree/client/app.py --mikrofon --sekunden 8
./.venv/Scripts/python.exe TypeFree/client/app.py --mikrofon --hotkey "alt+a" --einfuegen
```

- `--datei` ist der getestete Demo-Weg; Mikrofon/Hotkey brauchen `sounddevice`/`keyboard`
  (stehen in `shared_core/requirements_azure.txt`) und sollten am Gerät einmal geprüft werden.
- `--einfuegen` legt den Text in die Zwischenablage und sendet Strg+V (Auto-Paste).
- `--token` sendet einen Bearer-Token, wenn der Server `PORTFOLIO_API_TOKEN` gesetzt hat.

## Als Container

```bash
docker build -f TypeFree/server/Dockerfile -t typefree-azure .
docker run --rm -p 8101:8000 --env-file shared_core/.env typefree-azure
```
