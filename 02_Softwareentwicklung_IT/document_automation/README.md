# Document Automation — Bewerbungsmappen-Pipeline (Node.js)

## Was

Lokale Node.js-Pipeline für Bewerbungsunterlagen: erzeugt einen tabellarischen
Lebenslauf als Word-Dokument, rendert Anschreiben und Lebenslauf aus
HTML-Vorlagen zu A4-PDFs und fügt sie zusammen mit Zeugnis-PDFs zu einer
einzigen Bewerbungsmappe zusammen. Alles läuft auf dem eigenen Rechner —
es werden keine Daten an externe Dienste übertragen.

Im Portfolio dient das Projekt als Demonstrator für deklarative
Dokumentengenerierung und PDF-Verarbeitung; alle versionierten Dateien
enthalten neutrale Musterdaten („Max Mustermann“).

## Architektur

```
Daten im Skript ──▶ build_cv.js ───▶ output/muster_lebenslauf.docx      (docx / OpenXML)
HTML-Vorlagen ────▶ build_pdf.js ──▶ output/muster_lebenslauf.pdf
                                     output/muster_anschreiben.pdf      (Puppeteer / Headless Chrome)
Zeugnis-PDFs ─────▶ merge_pdfs.js ─▶ output/muster_bewerbungsmappe.pdf  (pdf-lib)
```

- **`build_cv.js` — deklarativer Word-Generator.** Der komplette Lebenslauf
  (Kontakt, Berufserfahrung, Ausbildung, Skills) ist als Datenstruktur mit
  Hilfsfunktionen im Skript definiert. Layout: zweiseitige A4-Tabelle mit
  farbiger Sidebar, Maße in DXA (OpenXML-Einheit, 1440 = 1 Zoll). Die
  Farbwerte sind mit `cv_preview.html` synchron gehalten, damit DOCX- und
  PDF-Fassung identisch aussehen.
- **`build_pdf.js` — HTML-zu-PDF-Renderer.** Lädt `cv_preview.html` und
  `anschreiben_muster.html` in Headless Chrome und druckt sie als A4-PDF
  (`printBackground` für Flächenfarben, `preferCSSPageSize` übernimmt die
  `@page`-Regel aus dem CSS). Die Gestaltung liegt vollständig im CSS.
- **`merge_pdfs.js` — Mappen-Zusammenführung.** Kopiert die Seiten aller
  Teil-PDFs in der für deutsche Bewerbungen üblichen Reihenfolge
  (Anschreiben → Lebenslauf → höchster Abschluss → Arbeitszeugnisse →
  Zertifikate) in ein Gesamt-PDF. Fehlende Dateien brechen den Lauf mit
  einer klaren Fehlermeldung ab.

## Entscheidungen

- **Lokale Skripte statt n8n-Cloud-Workflow.** Die erste Konzeption sah
  einen n8n-Workflow vor. Die Ablösung durch drei lokale Node.js-Skripte
  hat drei Gründe: keine laufenden Serverkosten, keine Übertragung von
  Bewerberdaten an Dritte und keine Abhängigkeit von einer
  No-Code-Plattform — die Pipeline läuft überall, wo Node.js installiert ist.
- **Deklaratives Layout statt manueller Word-Formatierung.** Schriften,
  Farben und Abstände sind im Code bzw. CSS definiert. Änderungen sind
  reproduzierbar und versionierbar; das Layout-Verrutschen beim manuellen
  Editieren in Word entfällt.
- **Trennung von Vorlagen und persönlichen Daten.** Versioniert sind nur
  Code und Muster-Vorlagen. Echte Dokumente bleiben lokal: Die zentrale
  `.gitignore` des Repos schließt für diesen Ordner `output/`, `*.docx`
  und `*.pdf` vom Tracking aus.

## Setup

Voraussetzung: Node.js ab Version 22.12 (Puppeteer 25).

```bash
npm ci             # genau die Stände aus package-lock.json (docx, puppeteer, pdf-lib, ESLint)
npm run build:cv   # → output/muster_lebenslauf.docx
npm run build:pdf  # → output/muster_lebenslauf.pdf + output/muster_anschreiben.pdf
npm run merge      # → output/muster_bewerbungsmappe.pdf
```

Hinweis zu `npm run merge`: Im Projektordner müssen drei Zeugnis-PDFs
liegen (`muster_bachelorzeugnis.pdf`, `muster_arbeitszeugnis.pdf`,
`muster_zertifikat.pdf`) — sie sind bewusst nicht versioniert. Für eigene
Unterlagen die Dateinamen im `files`-Array von `merge_pdfs.js` anpassen.


## Datengetriebener Generator (seit 02.11.2026)

Daten, Prüfung, Darstellung und Ausgabe sind getrennt; das ist die Fassung im öffentlichen Portfolio:

```
data/beispiel_person.json ─▶ src/cv_model.js ─▶ src/render_html.js ─▶ build.js ─▶ output/lebenslauf.html / .pdf
   (erfundene Person)         prüft Pflichtfelder,  maskiert jeden Wert     Puppeteer erst hier geladen
                              Datumsformat JJJJ-MM  (kein Markup aus Daten)
```

- `node build.js [daten.json] [--nur-html]` · Exit 0 = erzeugt, 1 = Daten ungültig, 2 = Aufruf-/Druckfehler.
- Prüfbefehl: `npm run check` = `npm run lint` (ESLint 9, empfohlene Regeln, nur Code: `*.js`, `src/`, `test/` — `data/` und HTML-Muster nie) und `npm test` (node:test, kein Browser) — 0 Lint-Befunde, 10 Tests.
- Behoben (10.11.2026, Issue #28): Puppeteer 21 → 25.16.0; `npm audit` meldet 0 Lücken. Puppeteer 25 braucht Node ≥ 22.12, deshalb `engines` und die CI (`document-automation.yml`) auf Node 22. `build.js` und `build_pdf.js` nutzen nur `launch`, `newPage`, `setContent`/`goto` und `pdf` — in Version 25 unverändert; der echte PDF-Druck bleibt eine Prüfung von Hand.
- Behoben (01.12.2026, Issue #222): `cross-spawn` (transitiv über ESLint) 7.0.6 → 7.1.2, Dependabot-Meldung 15 (kritisch: Command Injection unter Windows beim Start von `.bat`/`.cmd`); geändert ist nur der Eintrag in `package-lock.json`, `package.json` bleibt unverändert.
- Behoben (05.12.2026, Issue #236): `ws` (transitiv über puppeteer-core) 8.22.2 → 8.23.1, Dependabot-Meldung 17 (hoch: Speichererschöpfung als Denial of Service durch unbegrenzte automatische Pong-Antworten, GHSA-37g9-w4hg-h9qr); geändert ist nur der Eintrag in `package-lock.json`, `package.json` bleibt unverändert.
- CI (19.11.2026): `document-automation.yml` startet bei jedem Pull Request; der Job `changes` entscheidet, ob Lint und Tests nötig sind, und der Sammel-Check `document_automation ok` meldet immer ein Ergebnis (taugt als Pflicht-Check für `main`).
- `build_cv.js`, `build_pdf.js` und die HTML-Vorlagen bleiben als ältere Fassung in der Werkstatt.
