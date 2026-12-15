# shared_core — Azure Free Core (gemeinsame Logik des Azure-Portfolios)

Zentrale Azure-Schicht für die drei Apps dieses Ordners — **TypeFree**, **ReadFree** und den
**shotReader**. In Alltagssprache: Damit können die Werkzeuge über Microsoft Azure
sprechen hören (Diktat → Text), Text vorlesen (Text → Stimme) und Text aus Bildern lesen
(Screenshot → Text) — **auf den kostenlosen F0-Tarifen, ohne Azure-Kosten**. Der Aufbau folgt
den Mustern der AI-102/AI-103-Zertifizierung (Enterprise-Authentifizierung, SSML, Image
Analysis Read, Foundry-Modelle) und ist Teil der Bewerbungsmappe.

Die drei FastAPI-Server dieses Ordners importieren dieses Modul; die Clients sprechen nur mit
ihren Servern.

## Bausteine

| Baustein | Azure-Dienst (F0) |
|---|---|
| `transcribe_audio_azure` | Azure AI Speech — Speech to Text, de-DE (Datei oder Mikrofon) |
| `speak_text_azure_ssml` | Azure AI Speech — Neural TTS mit SSML (Vorgabe: `de-DE-ConradNeural`) |
| `extract_text_from_image_azure` | Azure AI Vision — Image Analysis, Read (OCR) |
| `smooth_dictation_text` | GitHub Models (kostenlos) / OpenRouter / Azure Foundry |
| `bootstrap_azure_f0.py` | legt die F0-Ressourcen idempotent an und schreibt die `.env` |
| `api_common.py` | Entra-JWT-Prüfung (Client → Server), Fehler→HTTP, `/healthz` ohne Geheimnisse |
| `client_auth.py` | Entra-Anmeldung der Clients über MSAL (nur `msal`, kein Azure-SDK) |

## Architektur & Entscheidungen

- **Nur F0 (plus optional Foundry).** Angelegt im Abo: Ressourcengruppe
  `RG_AI_Portfolio_Free` in `swedencentral` mit `typefree-speech-f0` (SpeechServices F0)
  und `screenshot-vision-f0` (ComputerVision F0). `bootstrap_azure_f0.py` ist idempotent:
  vorhandene F0-Ressourcen werden wiederverwendet, nie doppelt angelegt.
- **Auth-Weiche (`choose_auth_mode`, `get_credential`).** Standard ist **Entra ID**
  über `DefaultAzureCredential` (lokal `az login`, in Container Apps Managed Identity) —
  auch wenn ein Schlüssel in der `.env` steht (seit 16.11.2026; vorher hatte im Modus
  `auto` der Schlüssel Vorrang). Der Schlüssel gilt **nur** bei ausdrücklichem
  Schlüsselmodus: `AZURE_<DIENST>_AUTH_MODE=key` (Dienst = `SPEECH`, `VISION`, `FOUNDRY`; hat
  Vorrang) oder global `AZURE_AUTH_MODE=key`. `auto` ist ein Alias für `entra`.
  **Einschränkung:** Speech und Vision nehmen Entra-Tokens nur mit eigener Subdomain der
  Ressource an; die beiden F0-Ressourcen haben (Stand 16.11.2026) keine. Bis das in Azure
  nachgezogen ist, braucht ein Live-Lauf gegen Speech/Vision den Schlüsselmodus — gezielt je Dienst
  über `AZURE_SPEECH_AUTH_MODE=key` / `AZURE_VISION_AUTH_MODE=key` (Vorrang vor `AZURE_AUTH_MODE`),
  so bleibt Foundry bei Entra. `test_smoke.py --schluessel` setzt diese beiden und — falls
  `AZURE_FOUNDRY_AUTH_MODE` weder in der Umgebung noch in der `.env` steht —
  `AZURE_FOUNDRY_AUTH_MODE=entra`, damit ein globales `AZURE_AUTH_MODE=key` Foundry nicht umschaltet.
- **LLM-Strategie mit Ausweichkette.** Reihenfolge: `LLM_PROVIDER` zuerst (Vorgabe
  `github_azure`), danach die übrigen konfigurierten Wege. Wege ohne Zugangsdaten
  werden übersprungen; ein unplausibel kurzes Ergebnis gilt als Fehlschlag und der
  nächste Weg übernimmt. Erst wenn alle scheitern, gibt es `LlmUnavailableError` —
  der Aufrufer behält dann den Rohtext (wie typeFREE es heute schon macht).
  - `github_azure`: GitHub Models, 0,00 €, braucht `GITHUB_TOKEN`.
    **Hinweis:** Der ursprünglich geplante Endpunkt `https://models.inference.ai.azure.com`
    ist abgelöst; Voreinstellung ist GitHub's aktueller Endpunkt
    `https://models.github.ai/inference` (überschreibbar per `GITHUB_MODELS_BASE_URL`).
  - `openrouter`: wie in typeFREE, inklusive `provider.zdr` (keine Endpunkte mit
    Datenspeicherung) und `reasoning: off` (Latenz).
  - `azure_foundry`: OpenAI-kompatible v1-Schnittstelle des Foundry-Kontos
    (`{AZURE_FOUNDRY_ENDPOINT}/openai/v1`) mit Bearer-Authentifizierung — standardmäßig ein
    zwischengespeicherter Entra-Token (`DefaultAzureCredential`, Erneuerung fünf Minuten vor
    Ablauf; außerhalb der Ereignisschleife geholt), `AZURE_FOUNDRY_KEY` nur und dann zwingend im
    Schlüsselmodus (`AZURE_FOUNDRY_AUTH_MODE=key`, sonst global `AZURE_AUTH_MODE=key`). Modell = Deployment-Name
    aus `AZURE_FOUNDRY_DEPLOYMENT`. Der klassische api-version-Pfad bedient diese
    Partner-Modelle (DeepSeek/Phi …) nicht. Im Portfolio angelegt: `foundry-portfolio-sw`
    mit Deployment `DeepSeek-V4.1-Flash` (SKU `GlobalStandard`); der schlüsselfreie Zugriff
    über die `az login`-Anmeldung ist am 10.11.2026 belegt.
- **SSML mit Escaping.** `build_ssml` erzeugt wohlgeformtes XML (Test parst es mit
  `xml.etree`); `&`, `<`, `>` im Text werden maskiert. Tempo (`rate`, z. B. `+20%`)
  und optional Tonhöhe (`pitch`, z. B. `-3Hz`) werden vor dem Senden geprüft.
- **Plausibilitätsregel der Glättung.** Ab 80 Zeichen Rohtext darf das Ergebnis nicht
  unter 60 % schrumpfen — sonst gilt es als abgeschnitten/entgleist und der nächste
  Weg wird versucht (übernommen aus typeFREE).

## AI-102 / AI-103 Zuordnung

| Baustein | Prüfungsziel (englisch, wie im Kurs) |
|---|---|
| `transcribe_audio_azure` | Implement a speech solution — speech to text (continuous recognition, de-DE, Datei und Mikrofon) |
| `speak_text_azure_ssml` | Implement a speech solution — text to speech, SSML (`SpeechSynthesizer`, `speak_ssml_async`) |
| `extract_text_from_image_azure` | Implement a computer vision solution — optical character recognition (`ImageAnalysisClient`, `VisualFeatures.READ`) |
| `smooth_dictation_text` | Implement generative AI solutions — Foundry/Serverless-Modelle, Keyless-Auth (`DefaultAzureCredential`) |
| `bootstrap_azure_f0.py` | Provision resources — Cognitive-Services-Konten per CLI, SKU-/Region-Wahl |

## Einrichtung (aus `03_Azure_Projects`)

```bash
# 1. Virtuelle Umgebung (Python 3.12) und Pakete
uv venv --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe -r shared_core/requirements_azure.txt -r requirements-dev.txt

# 2. Azure-Ressourcen: zuerst der reine Prüflauf (ändert nichts), dann der echte Lauf.
#    Voraussetzung: az login ist angemeldet.
./.venv/Scripts/python.exe shared_core/bootstrap_azure_f0.py --pruefen
./.venv/Scripts/python.exe shared_core/bootstrap_azure_f0.py

# 3. Smoke-Test gegen die echten Dienste (Exit 0 = alles grün); --mit-ton spielt hörbar ab.
#    Fehler zeigen nur die Fehlerklasse; --details zeigt zusätzlich die Meldung des Kerns (nur lokal).
#    Bei einem Speech-Abbruch enthält sie Abbruchgrund und das SDK-Feld error_details im Wortlaut;
#    andere SDK-/HTTP-Fehler sind schon im Kern auf Klasse + Status gekürzt.
#    --schluessel: Speech/Vision mit Schlüssel, weil die F0-Ressourcen (noch) keine eigene Subdomain
#    für Entra haben (siehe oben); Foundry bleibt schlüsselfrei, außer AZURE_FOUNDRY_AUTH_MODE ist
#    ausdrücklich gesetzt (Umgebung oder .env). Läuft gleich in Bash und PowerShell.
./.venv/Scripts/python.exe shared_core/test_smoke.py --schluessel
```

Der Bootstrap schreibt Schlüssel und Endpunkte in die `.env` **in diesem Ordner**
(per `**/.env` gitignoriert). Fremde Einträge wie `OPENROUTER_API_KEY` oder
`GITHUB_TOKEN` bleiben unangetastet — sie können von Hand ergänzt werden.

## Nutzung

```python
import asyncio
from shared_core import azure_free_core as core

core.load_env()                                     # .env in shared_core laden

text = core.transcribe_audio_azure("diktat.wav")    # Datei → Text (STT, de-DE)
satz = core.transcribe_audio_azure(use_default_microphone=True)   # ein Sprechbeitrag

core.speak_text_azure_ssml("Hallo, ich lese vor.", rate="+10%")   # hört man sofort
audio = core.speak_text_azure_ssml("Hallo", play=False)           # oder als Bytes

text = core.extract_text_from_image_azure(bild_bytes)             # Clipboard-Bild → Text

ergebnis = asyncio.run(core.smooth_dictation_text("ähm, also, der Test läuft"))
print(ergebnis.text, ergebnis.provider, ergebnis.model)
```

## Prüfbefehle (Stand 10.11.2026)

| Befehl (aus `03_Azure_Projects`) | Deckt ab |
|---|---|
| `./.venv/Scripts/python.exe -m pytest tests -q` | Offline: SSML/XML und Escaping, OCR-Zeilenbau, STT-Parameterprüfung, Provider-Reihenfolge/-Verfügbarkeit, Plausibilitätsregel, Auth-Weiche, `.env`-Update-Logik sowie alle drei Server über `TestClient` |
| `./.venv/Scripts/python.exe shared_core/test_smoke.py --schluessel` | Live: Pakete, `.env`, OCR am Testbild „Hallo Azure F0", deutsche Sprachausgabe, LLM-Glättung (Schlüsselmodus, siehe Einschränkung oben) |

## Kosten und Grenzen (ehrlich)

F0 ist kostenlos, aber begrenzt (Microsoft-Tarifseite, Stand geprüft 10.11.2026):

- **Speech F0:** 5 Audio-Stunden Erkennung pro Monat; 0,5 Mio. Neural-TTS-Zeichen pro Monat.
- **Vision F0 (Image Analysis, inkl. Read/OCR):** 5.000 Transaktionen pro Monat, 20 pro Minute.
- Die F0-Grenzen sind **nicht anhebbar**; ein automatisches Upgrade auf S0 gibt es nicht.
- **Azure Foundry (optional, S0):** kein Freikontingent. Ein Glättungs-Test kostet Bruchteile
  eines Cents; jede Diktat-Glättung über Foundry ebenso. Für den Dauerbetrieb bleibt
  OpenRouter der günstige Weg, Foundry ist der Enterprise-/Demoweg.

## Rückweg (alles rücknehmbar)

```bash
az cognitiveservices account delete -n typefree-speech-f0 -g RG_AI_Portfolio_Free
az cognitiveservices account delete -n screenshot-vision-f0 -g RG_AI_Portfolio_Free
az group delete -n RG_AI_Portfolio_Free --yes
```

Danach die Azure-Einträge aus der lokalen `.env` entfernen. F0 kennt keine Grundgebühr,
es läuft nichts kostenpflichtig weiter.

## Bekannte Fallen

- **`az` ist unter Windows ein Batch-Shim (`az.cmd`).** Ein Python-`subprocess` ohne Shell
  findet ihn nicht (kein `.exe`-Treffer) — `bootstrap_azure_f0.py` löst den Pfad deshalb
  über `shutil.which("az")` auf (belegt 10.11.2026).
- **GitHub Models braucht seinen eigenen Token** (`GITHUB_TOKEN`) in der `.env`. Ohne ihn
  überspringt die Glättung diesen Weg und nimmt OpenRouter, sofern `OPENROUTER_API_KEY`
  gesetzt ist.
- **Schlüssel gehören nur in die lokale `.env`** (per `**/.env` gitignoriert). Bootstrap,
  Server und Smoke-Test zeigen nie Werte an; der Bootstrap lässt fremde Einträge unberührt.
- **Partner-Modelle auf Foundry nur über den v1-Pfad.** Die klassische api-version-Route
  beantwortet DeepSeek/Phi-Deployments nicht — deshalb baut das Modul
  `{endpoint}/openai/v1` als Basis-URL.

## Offene Punkte

- Die privaten Werkzeuge in `02_Softwareentwicklung_IT/typeFREE` bzw.
  `hermes\werkzeuge` (readFREE, shotReader) auf dieses Modul umstellen.
- `GITHUB_TOKEN` in die `.env` eintragen, wenn der kostenlose GitHub-Models-Weg vor dem
  OpenRouter-Weg greifen soll (solange fehlt, springt OpenRouter ein).
- Prompt-Duplikat: `SMOOTHING_INSTRUCTION` ist derzeit eine Kopie aus typeFREE und wird
  bei der Integration vereinheitlicht.
