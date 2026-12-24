# 03 — Azure Projects: die drei Sprachwerkzeuge als Enterprise-Azure-Architektur

In Alltagssprache: Hier liegen dieselben drei Werkzeuge wie in `02` — **typeFREE** (diktieren),
**readFREE** (vorlesen), **shotReader** (Bild lesen und vorlesen) — aber nicht als ein
Programm auf dem PC, sondern als **Azure-App mit eigenem Server und eigenem Client**. Das ist die
Mappe-Version fürs Zeigen im Unternehmen: dieselbe Idee, aber sauber getrennt in Clients ohne
Geheimnisse und Container-Server, die mit Microsoft Azure sprechen.

Alles läuft auf den **kostenlosen F0-Tarifen** (Speech, Vision). Nur der Glättungs-LLM ist
austauschbar: Azure Foundry (S0, Cent-Beträge), GitHub Models (kostenlos) oder OpenRouter.

## Struktur

```text
03_Azure_Projects/
├── shared_core/                  # Gemeinsame Logik: SDK-Modul, F0-Bootstrap, FastAPI-Helfer
│   ├── bootstrap_azure_f0.py     # idempotent: Speech F0 + Vision F0 anlegen, .env schreiben
│   ├── azure_free_core.py        # STT, TTS mit SSML, OCR (Read), LLM-Glättung mit Ausweichkette
│   ├── api_common.py             # Token-Schutz, Fehler→HTTP, /healthz ohne Geheimnisse
│   ├── test_smoke.py             # Live-Selbsttest gegen die echten Azure-Dienste
│   └── requirements_azure.txt
├── TypeFree/
│   ├── server/                   # FastAPI-Container: /api/v1/transcribe, /dictate, /smooth
│   └── client/                   # Windows-Client: Mikrofon/Hotkey, Auto-Paste
├── ReadFree/
│   ├── server/                   # FastAPI-Container: /api/v1/speak (WAV), /stimmen
│   └── client/                   # Client: Text → Server → Vorlesen
├── shotReader/
│   ├── server/                   # FastAPI-Container: /api/v1/ocr, /ocr-und-vorlesen
│   └── client/                   # Client: Zwischenablage/Bild → Server → Vorlesen
└── tests/                        # Offline-Tests (shared_core + alle drei Server)
```

## Architektur

```mermaid
flowchart LR
    subgraph PC["Windows-PC (lokal)"]
        C1["TypeFree-Client<br/>Mikrofon · Hotkey"]
        C2["ReadFree-Client<br/>Text"]
        C3["Screenshot-Client<br/>Zwischenablage"]
        subgraph Server["FastAPI-Server (lokal oder Container)"]
            S1["TypeFree :8101<br/>transcribe · dictate · smooth"]
            S2["ReadFree :8102<br/>speak · stimmen"]
            S3["Screenshot :8103<br/>ocr · ocr-und-vorlesen"]
        end
        SH["shared_core<br/>SDK · Auth · Bootstrap"]
    end
    subgraph Azure["Microsoft Azure (F0 = 0 EUR)"]
        SP["Azure AI Speech F0<br/>STT + Neural TTS/SSML"]
        VI["Azure AI Vision F0<br/>Image Analysis Read"]
        FO["Azure Foundry S0 (optional)<br/>DeepSeek · nur Cent-Beträge"]
    end
    C1 -->|HTTP| S1
    C2 -->|HTTP| S2
    C3 -->|HTTP| S3
    S1 --> SH
    S2 --> SH
    S3 --> SH
    SH --> SP
    SH --> VI
    SH -->|nur Glättung| FO
```

**Warum Server + Client?** Das ist das Enterprise-Muster: Die Clients tragen **keine**
Azure-Schlüssel, die Server kapseln die Cloud-Zugriffe und lassen sich als Container ausrollen;
die Authentifizierung liegt an einer Stelle (`AZURE_AUTH_MODE=key|entra` →
`DefaultAzureCredential`/Managed Identity). Für einen echten SaaS-Betrieb käme zwischen Client
und Server noch eine Entra-App-Registrierung statt des Demo-Tokens.

### Foundry im Demo-Betrieb

Im Abo angelegt: `foundry-portfolio-sw` (AIServices, S0, swedencentral) mit dem Deployment
`DeepSeek-V4.1-Flash` (SKU `GlobalStandard`, Modellversion 2026-09-10, laut Katalog Preview
mit Inferenz-Ende 15.12.2026). Der Zugriff läuft **ohne Schlüssel** über
`DefaultAzureCredential` (hier: die `az login`-Anmeldung; im Betrieb Managed Identity).
`LLM_PROVIDER=azure_foundry` in der `.env` schaltet ihn als ersten Glättungsweg; scheitert er,
greift die Kette auf OpenRouter zurück. Belegt am 10.11.2026: Glättung über
`azure_foundry / DeepSeek-V4.1-Flash`, Kosten pro Aufruf Bruchteile eines Cents.

## Sicherheit & Identität

- **Azure-Zugang nur im Server.** Lokal per Schlüssel aus `shared_core/.env` (gitignoriert),
  im Enterprise-Betrieb schlüsselfrei über `DefaultAzureCredential` (Managed Identity bzw.
  `az login`). Erzwungen per `AZURE_AUTH_MODE=entra`.
- **Optionaler Demo-Token** zwischen Client und Server: `PORTFOLIO_API_TOKEN` in der `.env`;
  ohne gesetzten Wert ist der Schutz aus (lokaler Einzelplatz). Clients senden `--token`.
- `/healthz` liefert nur Booleans und Modusnamen — niemals Schlüssel.
- Kein Secret im Image: Die Dockerfiles kopieren nur Code; Werte kommen per `--env-file`.

## Schnellstart (lokal, ohne Docker)

```bash
cd 03_Azure_Projects

# einmalig: venv + Pakete + F0-Ressourcen + .env
uv venv --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe -r shared_core/requirements_azure.txt -r requirements-dev.txt
./.venv/Scripts/python.exe shared_core/bootstrap_azure_f0.py --pruefen    # nur zeigen
./.venv/Scripts/python.exe shared_core/bootstrap_azure_f0.py             # anlegen + .env

# die drei Server (je ein eigenes Fenster)
./.venv/Scripts/python.exe -m uvicorn TypeFree.server.main:app --port 8101
./.venv/Scripts/python.exe -m uvicorn ReadFree.server.main:app --port 8102
./.venv/Scripts/python.exe -m uvicorn shotReader.server.main:app --port 8103

# Clients ausprobieren
./.venv/Scripts/python.exe TypeFree/client/app.py --datei probe.wav
./.venv/Scripts/python.exe ReadFree/client/app.py "Hallo, ich lese vor."
./.venv/Scripts/python.exe shotReader/client/app.py --bild screenshot.png
```

## Docker (Container-Betrieb)

Build-Kontext ist immer dieser Ordner:

```bash
docker build -f TypeFree/server/Dockerfile -t typefree-azure .
docker build -f ReadFree/server/Dockerfile -t readfree-azure .
docker build -f shotReader/server/Dockerfile -t shotreader-azure .

docker run --rm -p 8101:8000 --env-file shared_core/.env typefree-azure
docker run --rm -p 8102:8000 --env-file shared_core/.env readfree-azure
docker run --rm -p 8103:8000 --env-file shared_core/.env shotreader-azure
```

**Ehrlich zum Stand:** Auf diesem PC ist Docker nicht installiert — die Dockerfiles liegen fertig
bei, ein Build wurde hier **nicht** ausgeführt. Lokal verifiziert ist der uvicorn-Weg (siehe
Prüfbefehle).

## Kosten und Grenzen (F0)

| Dienst | F0-Kontingent pro Monat |
|---|---|
| Azure AI Speech — Erkennung | 5 Audio-Stunden |
| Azure AI Speech — Neural TTS | 0,5 Mio. Zeichen |
| Azure AI Vision — Image Analysis Read | 5.000 Transaktionen (20/Minute) |
| Azure Foundry (optional, S0) | kein Freikontingent — Abrechnung je Token (DeepSeek-Test: Bruchteile eines Cents) |

F0-Grenzen sind nicht anhebbar; ein automatisches Upgrade auf S0 gibt es nicht. Details und der
Rückweg stehen in [`shared_core/README.md`](shared_core/README.md).

## Prüfbefehle (Stand 10.11.2026)

| Befehl (aus `03_Azure_Projects`) | Deckt ab |
|---|---|
| `./.venv/Scripts/python.exe -m pytest tests -q` | Offline: SSML/XML, OCR-Zeilenbau, Provider-Reihenfolge, `.env`-Update-Logik, alle drei Server über `TestClient` (Statuscodes, Token-Schutz, Antwortformen) |
| `./.venv/Scripts/python.exe shared_core/test_smoke.py` | Live: Pakete, `.env`, OCR am Testbild, Sprachausgabe, LLM-Glättung (echte Azure-Dienste) |

**Stand 10.11.2026:** `pytest` **42 grün** (Exit 0); Live-Test über alle drei Server grün —
STT (TTS-WAV wortgenau erkannt), Diktat mit Glättung über `azure_foundry / DeepSeek-V4.1-Flash`,
ReadFree-WAV 70.520 Bytes, OCR „Hallo Azure FO" plus Vorlesen (65.246 Bytes Audio).

## AI-102 / AI-103 Zuordnung

| Baustein | Prüfungsziel |
|---|---|
| TypeFree-Server | Implement a speech solution (speech to text, continuous recognition, de-DE) |
| ReadFree-Server | Implement a speech solution (neural TTS, SSML prosody) |
| Screenshot-Server | Implement a computer vision solution (Image Analysis Read/OCR) |
| shared_core | Implement generative AI solutions (Foundry/Serverless, keyless `DefaultAzureCredential`), provision resources (CLI, SKU/region) |
| FastAPI-Schicht | Design a solution architecture (service separation, auth, health checks, containerisierbarkeit) |

## Offene Punkte

- Docker-Build auf einem Rechner mit Docker verifizieren (hier nicht möglich).
- Echtes Client↔Server-SSO über eine Entra-App-Registrierung (JWT-Prüfung im Server) — heute
  Demo-Token; der Azure-Weg selbst ist bereits keyless-fähig.
- Mikrofon- und Hotkey-Modus des TypeFree-Clients am Gerät prüfen (hier nur Datei-Modus belegt).
- Die privaten Werkzeuge in `02` bzw. `hermes\werkzeuge` auf `shared_core` umstellen.
