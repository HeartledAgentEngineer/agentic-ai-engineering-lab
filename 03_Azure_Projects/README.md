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
│   ├── api_common.py             # Entra-JWT-Prüfung, Fehler→HTTP, /healthz ohne Geheimnisse
│   ├── client_auth.py            # Entra-Anmeldung der Clients (MSAL), kein Schlüssel im Client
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

Durchgezogene Pfeile sind im Code umgesetzt und getestet, gestrichelte sind das Zielbild in Azure
(Code vorbereitet, in Azure noch nicht eingerichtet — siehe „Was ist wie geprüft").

```mermaid
flowchart LR
    subgraph PC["Windows-PC"]
        C1["TypeFree-Client<br/>Mikrofon · Hotkey"]
        C2["ReadFree-Client<br/>Text"]
        C3["shotReader-Client<br/>Zwischenablage"]
        MSAL["client_auth (MSAL)<br/>Token-Cache, kein Schlüssel"]
    end
    subgraph Entra["Microsoft Entra ID"]
        REG["App-Registrierungen<br/>API: Scope Werkzeuge.Nutzen<br/>öffentlicher Client"]
    end
    subgraph ACA["Server: lokal (uvicorn) · Ziel: Azure Container Apps"]
        S1["TypeFree :8101<br/>transcribe · dictate · smooth"]
        S2["ReadFree :8102<br/>speak · stimmen"]
        S3["shotReader :8103<br/>ocr · ocr-und-vorlesen"]
        AUTH["api_common<br/>JWT-Prüfung: Signatur, iss, aud, exp, scp"]
        CORE["shared_core<br/>DefaultAzureCredential"]
        MI(["Managed Identity"])
    end
    subgraph Azure["Azure KI-Dienste (RG_AI_Portfolio_Free, swedencentral)"]
        SP["Speech F0<br/>STT + Neural TTS/SSML"]
        VI["Vision F0<br/>Image Analysis Read"]
        FO["Foundry S0<br/>DeepSeek-V4.1-Flash"]
    end
    EXT["OpenRouter / GitHub Models<br/>Ausweichkette Glättung"]

    C1 & C2 & C3 --> MSAL
    MSAL -.->|"Anmeldung (OAuth 2.0)"| REG
    C1 -->|"HTTPS + Bearer-JWT"| S1
    C2 -->|"HTTPS + Bearer-JWT"| S2
    C3 -->|"HTTPS + Bearer-JWT"| S3
    S1 & S2 & S3 --> AUTH
    AUTH -.->|"Signierschlüssel (JWKS)"| REG
    S1 & S2 & S3 --> CORE
    CORE -->|"lokal: az login"| FO
    CORE -.->|"Container Apps: Managed Identity"| MI
    MI -.->|"RBAC: Cognitive Services User"| SP & VI & FO
    CORE -->|"heute: AZURE_SPEECH/VISION_AUTH_MODE=key<br/>(F0 ohne Subdomain)"| SP & VI
    CORE -->|"nur Glättung, Rückfall"| EXT
```

**So ist es gedacht:** Kein Client und kein Container trägt einen Azure-Schlüssel. Der Nutzer
meldet sich über Entra ID an; der Server prüft dessen Token und spricht selbst mit seiner eigenen
Identität (lokal die `az login`-Anmeldung, in Container Apps die Managed Identity) mit den
KI-Diensten, freigeschaltet über die Azure-Rolle „Cognitive Services User" (RBAC = Rechte über
Rollen statt Schlüssel).

**Warum Server + Client?** Das ist das Enterprise-Muster: Die Clients tragen **keine**
Azure-Schlüssel, die Server kapseln die Cloud-Zugriffe und lassen sich als Container ausrollen;
die Authentifizierung liegt an einer Stelle (Standard Entra ID über
`DefaultAzureCredential`/Managed Identity, Schlüssel nur im Schlüsselmodus: `AZURE_<DIENST>_AUTH_MODE=key`
oder global `AZURE_AUTH_MODE=key`). Zwischen Client und Server gilt
ebenfalls Entra ID: Der Client meldet den Nutzer per MSAL an, der Server prüft das Token.

### Foundry im Demo-Betrieb

Im Abo angelegt: `foundry-portfolio-sw` (AIServices, S0, swedencentral) mit dem Deployment
`DeepSeek-V4.1-Flash` (SKU `GlobalStandard`, Modellversion 2026-09-10, laut Katalog Preview
mit Inferenz-Ende 15.12.2026). Der Zugriff läuft **ohne Schlüssel** über
`DefaultAzureCredential` (hier: die `az login`-Anmeldung; im Betrieb Managed Identity).
`LLM_PROVIDER=azure_foundry` in der `.env` schaltet ihn als ersten Glättungsweg; scheitert er,
greift die Kette auf OpenRouter zurück, seit 28.12.2026 mit
`deepseek/deepseek-v4.1-flash-1214` (Fassung vom 14.12.2026). Belegt am 10.11.2026: Glättung über
`azure_foundry / DeepSeek-V4.1-Flash`, Kosten pro Aufruf Bruchteile eines Cents.

## Sicherheit & Identität

- **Azure-Zugang nur im Server, standardmäßig per Entra ID.** `DefaultAzureCredential`:
  lokal die `az login`-Anmeldung, in Azure Container Apps die Managed Identity — kein
  Schlüssel nötig. Ein Schlüssel aus `shared_core/.env` (gitignoriert) wird nur im
  ausdrücklichen Schlüsselmodus benutzt: `AZURE_<DIENST>_AUTH_MODE=key` (Dienst = `SPEECH`,
  `VISION`, `FOUNDRY`; hat Vorrang) oder global `AZURE_AUTH_MODE=key`.
- **Schlüssel-Rückfall vorerst nötig für Speech/Vision:** Die beiden F0-Ressourcen haben noch
  keine eigene Subdomain, ohne die Azure dort keine Entra-Tokens annimmt. Bis das (nach
  Freigabe) nachgezogen ist, läuft ein Live-Test von Speech/Vision nur im Schlüsselmodus, gezielt
  je Dienst mit `AZURE_SPEECH_AUTH_MODE=key` / `AZURE_VISION_AUTH_MODE=key` (Vorrang vor
  `AZURE_AUTH_MODE`; `test_smoke.py --schluessel` setzt beide und hält Foundry bei Entra, sofern
  `AZURE_FOUNDRY_AUTH_MODE` nicht ausdrücklich gesetzt ist). Foundry (`foundry-portfolio-sw`) hat die
  Subdomain und läuft schon schlüsselfrei; ein gesetztes `AZURE_FOUNDRY_KEY` bleibt ungenutzt, solange
  der Foundry-Modus (`AZURE_FOUNDRY_AUTH_MODE`, sonst `AZURE_AUTH_MODE`) nicht `key` ist; im
  Schlüsselmodus ist es Pflicht. Der Entra-Token wird außerhalb der Ereignisschleife geholt
  und threadsicher zwischengespeichert (eine Erneuerung, auch bei parallelen Anfragen).
- **Client → Server per Entra ID** (`shared_core/client_auth.py`, `api_common.require_entra_user`):
  Der Client hält keinen Schlüssel und kein Geheimnis. Er meldet den Nutzer mit MSAL an
  (zuerst still aus dem lokalen Token-Cache `%LOCALAPPDATA%\azure-portfolio\msal_cache.bin`,
  sonst interaktiv im Browser) und sendet `Authorization: Bearer <Zugriffstoken>`. Der Server
  prüft Signatur (Schlüssel des Mandanten, nur RS256), Aussteller (v2), Zielgruppe, Ablauf und
  die Berechtigung `Werkzeuge.Nutzen` (`scp` oder App-Rolle `roles`) → sonst 401/403; sind die
  Signierschlüssel von Entra nicht abrufbar, kommt 503. Erwartet werden **v2-Zugriffstokens**: Im
  Manifest der API-Registrierung muss `requestedAccessTokenVersion` auf `2` stehen.

  | Variable | Wo | Bedeutung |
  |---|---|---|
  | `ENTRA_TENANT_ID` | Server + Client | Verzeichnis-(Mandanten-)ID |
  | `ENTRA_API_AUDIENCE` | Server | erwartete Zielgruppe (`aud`) des Tokens |
  | `ENTRA_REQUIRED_SCOPE` | Server | Berechtigung, Standard `Werkzeuge.Nutzen` |
  | `ENTRA_CLIENT_ID` | Client | Anwendungs-ID der öffentlichen Client-Registrierung |
  | `ENTRA_API_SCOPE` | Client | voller Scope, z. B. `api://<api-id>/Werkzeuge.Nutzen` |
  | `AUTH_LOKAL_OFFEN` | Server | nur genau `1` öffnet die Endpunkte **ohne** Entra-Konfiguration (lokale Entwicklung), und nur für Anfragen von `127.0.0.1`/`::1`; andere Absender erhalten 403 |

  Ohne Entra-Konfiguration und ohne `AUTH_LOKAL_OFFEN=1` antworten alle Azure-Endpunkte mit 503
  (geschlossen als Standard). Ist Entra konfiguriert, gilt es immer — der Schalter wirkt dann nicht.
  `/healthz` zeigt den Modus (`client_auth`: `entra` | `lokal_offen` | `nicht_konfiguriert`).
  Fehlermeldungen der Anbieter (Azure, LLM) verlassen den Server nicht: Antworten und Logs nennen
  nur Fehlerklasse und HTTP-Status (z. B. `502 Azure-Aufruf fehlgeschlagen (LlmUnavailableError)`).
  Das gilt auch für SDK- und Anmeldefehler (z. B. scheiternde Entra-Anmeldung für Speech): Sie werden
  zu `502` mit Fehlerklasse statt `500` mit SDK-Text; das eigene Fehlerprotokoll von `azure-identity`
  ist stumm geschaltet. Meldungen zu ungültigen Einstellungen
  (`AZURE_AUTH_MODE`, `LLM_PROVIDER`) nennen den Wert nicht.
  Die Anmeldeprüfung läuft im Thread-Pool, ein langsamer Abruf der Signierschlüssel blockiert
  keine anderen Anfragen.
  **Stand:** Die App-Registrierung in Entra ist noch nicht angelegt (Azure-Änderung, wartet auf
  Freigabe); bis dahin ist die Anmeldung nur offline mit Attrappen belegt (`tests/test_auth.py`).
- `/healthz` liefert nur Booleans und Modusnamen — niemals Schlüssel.
- Kein Secret im Image: Die Dockerfiles kopieren nur Code; Werte kommen per `--env-file`.

## Schnellstart (lokal, ohne Docker)

```bash
cd 03_Azure_Projects

# einmalig: venv + Pakete + F0-Ressourcen + .env
uv venv --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe -r shared_core/requirements_azure.txt -r requirements-dev.txt
# requirements_azure.txt legt pydantic>=2.7 fest (Eingabeprüfung im TypeFree-Server)
# Anmeldung: Entra ID über die eigene az-Anmeldung (Standard); der Bootstrap braucht sie schon
az login
./.venv/Scripts/python.exe shared_core/bootstrap_azure_f0.py --pruefen    # nur zeigen
./.venv/Scripts/python.exe shared_core/bootstrap_azure_f0.py             # anlegen + .env

# vorerst nötig für Speech/Vision (F0 noch ohne eigene Subdomain, s. „Sicherheit & Identität"):
#   PowerShell: $env:AZURE_SPEECH_AUTH_MODE = "key"; $env:AZURE_VISION_AUTH_MODE = "key"
#   (je Dienst, damit Foundry schlüsselfrei bleibt; nicht das globale AZURE_AUTH_MODE)
# Client → Server: mit Entra-App-Registrierung ENTRA_* setzen (s. „Sicherheit & Identität");
# ohne Registrierung nur lokal ausdrücklich öffnen:
#   PowerShell: $env:AUTH_LOKAL_OFFEN = "1"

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

docker run --rm -p 127.0.0.1:8101:8000 --env-file shared_core/.env typefree-azure
docker run --rm -p 127.0.0.1:8102:8000 --env-file shared_core/.env readfree-azure
docker run --rm -p 127.0.0.1:8103:8000 --env-file shared_core/.env shotreader-azure
```

Die Ports sind nur an `127.0.0.1` gebunden. Im Container greift `AUTH_LOKAL_OFFEN=1` nicht, weil
Anfragen über die Docker-Brücke und nicht von Loopback kommen — Container brauchen die
Entra-Konfiguration.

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
| `./.venv/Scripts/python.exe -m pytest tests -q` | Offline mit Attrappen, **Netzsperre** für alle Tests (nur Loopback erlaubt, `tests/conftest.py`): siehe Aufteilung unten |
| `./.venv/Scripts/python.exe shared_core/test_smoke.py --schluessel` | Live: Pakete, `.env`, OCR am Testbild, Sprachausgabe, LLM-Glättung (echte Azure-Dienste); Schlüsselmodus, solange die F0-Ressourcen keine eigene Subdomain für Entra haben |

**CI:** GitHub Actions `.github/workflows/azure-free.yml` führt dieselben Offline-Tests bei jedem
Pull Request und jedem Push auf `main` aus, sobald sich `03_Azure_Projects/**`,
`02_Softwareentwicklung_IT/azure_free_core/**` oder die Workflow-Datei ändert (Windows, Python 3.12).
Der Lauf hat **keinen** Azure-Zugang: keine Secrets, kein `az login`; die Netzsperre der Tests lässt
nur Loopback zu.

Aufteilung der Offline-Tests:

| Datei | Inhalt |
|---|---|
| `tests/test_typefree.py` | Diktat-Server (Transkript, Glättung, Rohtext-Rückfall, 422/503) und Client (WAV senden, Token-Kopf, Serverfehler) |
| `tests/test_readfree.py` | Vorlese-Server (WAV, Tempo-Prüfung, Stimmenliste) und Client (Text senden, WAV speichern, Fehlerwege) |
| `tests/test_shotreader.py` | OCR-Server (Text, kein Text → kein Audio, OCR + Vorlesen) und Client (Bild senden, Audio speichern) |
| `tests/test_auth.py` | Entra-Anmeldung: JWT-Prüfung, Nebeneingang `AUTH_LOKAL_OFFEN`, MSAL-Client |
| `tests/test_azure_free_core.py`, `tests/test_bootstrap_azure_f0.py` | SDK-Modul (SSML, OCR-Zeilen, Provider-Kette, Auth-Weiche) und Bootstrap-Idempotenz |
| `tests/test_gemeinsam.py` | `/healthz` aller drei Server, Netzsperre greift |

**Stand 09.12.2026:** `pytest` **145 grün** (Exit 0). **Stand 10.11.2026 (Hermes):** Live-Test über alle drei Server grün —
STT (TTS-WAV wortgenau erkannt), Diktat mit Glättung über `azure_foundry / DeepSeek-V4.1-Flash`,
ReadFree-WAV 70.520 Bytes, OCR „Hallo Azure FO" plus Vorlesen (65.246 Bytes Audio).

## Was ist wie geprüft (ehrliche Angabe, Stand 16.11.2026)

| Baustein | Offline mit Attrappen (`pytest`) | Live lokal | In Azure betrieben |
|---|---|---|---|
| Speech-to-Text (TypeFree) | ja | ja, 10.11. (Hermes), per Schlüssel | nein |
| Neural TTS mit SSML (ReadFree, shotReader) | ja | ja, 10./11.11. (Hermes), per Schlüssel | nein |
| OCR Image Analysis Read (shotReader) | ja | ja, 10./11.11. (Hermes), per Schlüssel | nein |
| Glättung über Foundry, keyless (`az login`) | ja | ja, 10.11. (Hermes) | nein (Aufruf aus dem PC) |
| Ausweichkette OpenRouter / GitHub Models | ja | OpenRouter ja (10.11.), GitHub Models nicht (kein `GITHUB_TOKEN`) | – |
| Server → Speech/Vision per Entra ID | ja (Auth-Weiche) | **nein** — F0-Ressourcen ohne eigene Subdomain; bis dahin **Schlüssel-Rückfall je Dienst (`AZURE_SPEECH_AUTH_MODE`/`AZURE_VISION_AUTH_MODE=key`) nötig** | nein |
| Client → Server per Entra ID (MSAL + JWT-Prüfung) | ja (RSA-Testschlüssel, JWKS- und MSAL-Attrappen) | **nein** — App-Registrierung noch nicht angelegt | nein |
| Managed Identity + RBAC | – (nur über `DefaultAzureCredential` vorgesehen) | – | **nein**, nicht eingerichtet |
| Docker-Images | – | **nein**, Docker fehlt auf dem PC | – |
| Azure Container Apps (Deploy) | – | – | **nein**, nicht ausgerollt |
| Clients: Datei-Modus | ja | ja (Hermes, 10./11.11.) | – |
| TypeFree-Client: Mikrofon, Hotkey, Auto-Paste | nein | nein | – |
| Architekturbild (Mermaid) | Syntax mit `mermaid@11.4.1` geprüft (`PARSE_OK`) | GitHub-Darstellung nicht visuell geprüft | – |

Die Live-Läufe vom 10./11.11. stammen aus Hermes' Arbeitsstand, also **vor** der Umstellung auf
Entra als Standard und vor der Entra-Prüfung zwischen Client und Server. Ein Live-Lauf mit dem
neuen Stand steht noch aus. Er braucht entweder den Schlüssel-Rückfall und `AUTH_LOKAL_OFFEN=1`
oder zuerst die Azure-Änderungen (Subdomain, Rolle, App-Registrierung), die eine eigene Freigabe
brauchen.

## AI-102 / AI-103 Zuordnung

| Baustein | Prüfungsziel |
|---|---|
| TypeFree-Server | Implement a speech solution (speech to text, continuous recognition, de-DE) |
| ReadFree-Server | Implement a speech solution (neural TTS, SSML prosody) |
| shotReader-Server | Implement a computer vision solution (Image Analysis Read/OCR) |
| shared_core | Implement generative AI solutions (Foundry/Serverless, keyless `DefaultAzureCredential`), provision resources (CLI, SKU/region) |
| FastAPI-Schicht | Design a solution architecture (service separation, auth, health checks, containerisierbarkeit) |

## Offene Punkte

- Docker-Build auf einem Rechner mit Docker verifizieren (hier nicht möglich).
- Entra-App-Registrierung anlegen (API mit Scope `Werkzeuge.Nutzen` + öffentlicher Client) und
  die Anmeldung gegen den echten Mandanten prüfen — Code und Offline-Tests stehen, Azure-Seite
  wartet auf Freigabe.
- Mikrofon- und Hotkey-Modus des TypeFree-Clients am Gerät prüfen (hier nur Datei-Modus belegt).
- Die privaten Werkzeuge in `02` bzw. `hermes\werkzeuge` auf `shared_core` umstellen.
