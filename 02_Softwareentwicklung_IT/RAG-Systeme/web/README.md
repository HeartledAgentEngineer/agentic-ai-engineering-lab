# RAG-Weboberfläche (Next.js)

Fragenoberfläche für den RAG-Wissensassistenten: Frage eingeben, Antwort mit
klickbaren Quellenangaben `[n]` erhalten. Die Antworten kommen vom FastAPI-Backend
(`../main.py`), das die LangChain-Kette (Claude, Mistral als Ersatz) nutzt.

## Voraussetzungen

- Node.js 22.12 oder neuer (entwickelt und getestet mit Node 24)
- Laufendes Backend (`uvicorn main:app` im Projektordner, Standard-Port 8000)

## Start

```bash
npm install
cp .env.example .env.local   # nur nötig, wenn das Backend woanders läuft
npm run dev
```

Danach http://localhost:3000 öffnen und eine Frage stellen.

## Konfiguration

| Variable | Standard | Bedeutung |
|---|---|---|
| `NEXT_PUBLIC_RAG_API` | `http://localhost:8000` | Adresse des FastAPI-Backends |

Im Frontend liegen keine Schlüssel. Relative Backend-Pfade (`/files/…`,
`/view-doc/…`) werden mit `NEXT_PUBLIC_RAG_API` zu vollständigen Links ergänzt.

## Prüfbefehle

```bash
npm run lint       # ESLint
npm run typecheck  # TypeScript ohne Ausgabe
npm test           # Vitest (Zitat-Parser und URL-Helfer)
npm run build      # Produktionsbau
```

## Aufbau

- `app/page.tsx` — Fragenformular, Antwort mit klickbaren Zitaten, Quellenliste
- `app/page.module.css` — Stile der Oberfläche
- `lib/citations.ts` — zerlegt Antworttext in Textteile und Zitatverweise (rein, getestet)
- `lib/api.ts` — Aufruf von `POST /chat`, Auflösen relativer Backend-URLs
- `lib/citations.test.ts` — Tests für den Zitat-Parser (Vitest)
- `lib/api.test.ts` — Tests für den URL-Helfer (Vitest)

## Grenzen

- Die Einbettungen (`mistral-embed`) und die OCR (`mistral-ocr-latest`) laufen
  weiterhin über Mistral; die Antwortkette allein nutzt Claude mit Mistral als Ersatz.
- Für echte Antworten muss das Postgres-Backend (Supabase) erreichbar sein und
  die Einbettungs-DB gefüllt sein.
