# readFREE — Azure Edition

Vorlese-Service und Client: Text → Server → Azure Neural TTS (F0) mit SSML → WAV, direkt
abgespielt oder als Datei gespeichert.

## Server starten

```bash
cd 03_Azure_Projects
./.venv/Scripts/python.exe -m uvicorn ReadFree.server.main:app --port 8102
```

Endpunkte: `GET /healthz` · `GET /api/v1/stimmen` · `POST /api/v1/speak` (liefert `audio/wav`).
Interaktive Doku: `http://127.0.0.1:8102/docs`.

## Client benutzen

```bash
./.venv/Scripts/python.exe ReadFree/client/app.py "Hallo, ich lese vor."
./.venv/Scripts/python.exe ReadFree/client/app.py --datei text.txt --tempo +15%
./.venv/Scripts/python.exe ReadFree/client/app.py "Test" --nicht-abspielen --ausgabe probe.wav
```

Stimmen: `de-DE-ConradNeural` (Vorgabe), `de-DE-KillianNeural`,
`de-DE-FlorianMultilingualNeural`, `de-AT-JonasNeural`, `de-CH-JanNeural`.
Tempo als SSML-Wert (`+15%`, `-10%`), Tonhöhe optional (`+2Hz`).

## Als Container

```bash
docker build -f ReadFree/server/Dockerfile -t readfree-azure .
docker run --rm -p 127.0.0.1:8102:8000 --env-file shared_core/.env readfree-azure
```

## Anmeldung

Der Client hält keinen Schlüssel. Mit `ENTRA_TENANT_ID`, `ENTRA_CLIENT_ID` und `ENTRA_API_SCOPE`
meldet er dich per Entra ID (MSAL) an und sendet das Token an den Server; der Server prüft es und
spricht selbst über `DefaultAzureCredential` mit Azure. Ohne diese Werte geht es nur gegen einen
lokal geöffneten Server (`AUTH_LOKAL_OFFEN=1`). Details und Prüfstand: [`../README.md`](../README.md),
Abschnitte „Sicherheit & Identität" und „Was ist wie geprüft".
