# shotReader — Azure Edition

OCR- und Vorlese-Service mit Client: Screenshot aus der Zwischenablage (oder Bilddatei) →
Server → Azure AI Vision Read (F0) → Text → Azure Neural TTS (F0) → WAV.

## Server starten

```bash
cd 03_Azure_Projects
./.venv/Scripts/python.exe -m uvicorn shotReader.server.main:app --port 8103
```

Endpunkte: `GET /healthz` · `POST /api/v1/ocr` (nur Text) ·
`POST /api/v1/ocr-und-vorlesen` (Text + Audio als Base64-WAV).
Interaktive Doku: `http://127.0.0.1:8103/docs`.

## Client benutzen

```bash
./.venv/Scripts/python.exe shotReader/client/app.py --bild screenshot.png
./.venv/Scripts/python.exe shotReader/client/app.py            # Bild aus der Zwischenablage
./.venv/Scripts/python.exe shotReader/client/app.py --bild b.png --nicht-abspielen
```

Das Bild verlässt das eigene Netzwerk nicht direkt — es geht an den lokalen Server, der mit
seinen eigenen Azure-Zugangsdaten arbeitet.

## Als Container

```bash
docker build -f shotReader/server/Dockerfile -t shotreader-azure .
docker run --rm -p 127.0.0.1:8103:8000 --env-file shared_core/.env shotreader-azure
```

## Anmeldung

Der Client hält keinen Schlüssel. Mit `ENTRA_TENANT_ID`, `ENTRA_CLIENT_ID` und `ENTRA_API_SCOPE`
meldet er dich per Entra ID (MSAL) an und sendet das Token an den Server; der Server prüft es und
spricht selbst über `DefaultAzureCredential` mit Azure. Ohne diese Werte geht es nur gegen einen
lokal geöffneten Server (`AUTH_LOKAL_OFFEN=1`). Details und Prüfstand: [`../README.md`](../README.md),
Abschnitte „Sicherheit & Identität" und „Was ist wie geprüft".
