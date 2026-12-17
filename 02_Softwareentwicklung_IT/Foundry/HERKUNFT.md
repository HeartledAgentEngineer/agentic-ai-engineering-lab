# Herkunft dieses Ordners

Dieser Ordner ist eine **Kopie** von `03_Azure_Projects` aus dem Arbeitsbaum
`.hermes/wt-azure-free-core` (Branch `feat/azure-foundry-portfolio`), angelegt am
10.11.2026, damit die drei Azure-Apps direkt im Workspace sichtbar sind —
auf Sebastians Vorgabe hin unter `02_Softwareentwicklung_IT`.

- **Inhalt:** die drei Werkzeuge als Azure-Versionen — **TypeFree** (diktieren),
  **ReadFree** (vorlesen), **shotReader** (Bild lesen und vorlesen) —
  jeweils mit `server/` (FastAPI-Container) und `client/`, dazu `shared_core/`
  (gemeinsames Azure-Free-Core-Modul: Speech F0, Vision F0, LLM-Glättung)
  und `tests/` (Offline-Tests).
- **Original:** `.hermes/wt-azure-free-core/03_Azure_Projects/` — dort weiterschreiben,
  diese Kopie ist zum Ansehen/Durchklicken.
- **Nicht mitkopiert:** `shared_core/.env` (enthält Zugangsdaten; bleibt absichtlich
  nur am Originalplatz und lässt sich über `shared_core/bootstrap_azure_f0.py` neu
  erzeugen) sowie `.venv` und Caches.
- **Tests (im Original mit venv):** `./.venv/Scripts/python.exe -m pytest tests -q`
