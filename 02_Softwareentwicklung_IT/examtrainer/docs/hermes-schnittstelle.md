# Hermes-Schnittstelle und Dateivertrag

Der ExamTrainer läuft vollständig lokal im Browser ohne Server- oder Cloud-Pflicht und ohne automatische Übertragung von Daten. Die Anbindung an Hermes erfolgt ausschließlich über zwei dokumentierte, lokal exportier- und importierbare JSON-Dateiformate.

## 1. Schutzregeln (verbindlich)

1. **Keine Originalprüfungsfragen und keine Prüfungsdumps.** Aufgaben werden mit KI aus Lernmaterial erstellt und als solche gekennzeichnet (`pruefstand.herkunft === "ki-erstellt"`; der Altwert `"eigenformulierung"` wird weiter angenommen und gleich behandelt). Die App zeigt sie als „KI-erstellt“.
2. **Offizielle Quellenpflicht.** Jede Frage braucht mindestens eine offizielle Quelle unter `https://learn.microsoft.com/`, `https://docs.microsoft.com/` oder `https://azure.microsoft.com/` inklusive Abrufdatum (`YYYY-MM-DD`).
3. **Nur freigegebene Fragen in der App.** Der Import akzeptiert standardmäßig nur Fragen mit `pruefstand.status === "freigegeben"` und dokumentierter Gegenprüfung (`prueferModell` + `prueferFamilie`).
4. **Atomarer Import & Duplikatschutz.** Ist ein Fragenpaket ungültig oder enthält doppelte IDs, lehnt die App den Import mit konkreten Fehlermeldungen ab; bestehende Fragen und der gespeicherte Lernstand bleiben unverändert.

## 2. Eingang: Fragenpaket von Hermes (`fragenpaket.schema.json`)

Das vollständige JSON-Schema liegt in [`schema/fragenpaket.schema.json`](../schema/fragenpaket.schema.json).

Minimales Beispiel (Einzelauswahl):

```json
{
  "schemaVersion": "1.0",
  "paketId": "ai200-basis-2026-12",
  "titel": "AI-200 Basispaket",
  "pruefung": "AI-200",
  "erstelltAm": "2026-12-07T14:00:00Z",
  "bereiche": [
    { "id": "architektur", "name": "Design AI Solutions", "gewicht": "30–35 %" }
  ],
  "fragen": [
    {
      "id": "ai200-arch-0001",
      "pruefung": "AI-200",
      "bereich": "Design AI Solutions",
      "teilziel": "Select grounding architectures",
      "kompetenz": "rag-grounding",
      "schwierigkeit": "mittel",
      "form": "einzel",
      "fehlermuster": ["signalwort"],
      "text": {
        "de": "Ein Team plant eine unternehmensinterne Suche über aktuelle PDF-Handbücher...",
        "en": "A team plans an internal enterprise search over up-to-date PDF manuals..."
      },
      "frage": {
        "de": "Welcher Ansatz eignet sich am besten?",
        "en": "Which approach is most suitable?"
      },
      "signalwoerter": {
        "de": ["aktuelle PDF-Handbücher"],
        "en": ["up-to-date PDF manuals"]
      },
      "optionen": [
        {
          "key": "A",
          "de": "Retrieval-Augmented Generation (RAG) mit Azure AI Search",
          "en": "Retrieval-Augmented Generation (RAG) with Azure AI Search",
          "richtig": true,
          "erklaerung": {
            "de": "RAG bindet aktuelle Dokumente ohne erneutes Modelltraining ein.",
            "en": "RAG grounds answers on up-to-date documents without retraining."
          }
        },
        {
          "key": "B",
          "de": "Fine-Tuning des Basismodells",
          "en": "Fine-tuning the base model",
          "richtig": false,
          "erklaerung": {
            "de": "Fine-Tuning passt Stil/Verhalten an, ersetzt aber keine aktuelle Wissensquelle.",
            "en": "Fine-tuning adjusts style/behavior rather than serving dynamic knowledge."
          }
        }
      ],
      "merksatz": {
        "de": "Aktuelles Fachwissen → RAG; Stil und Format → Fine-Tuning.",
        "en": "Current domain knowledge → RAG; style and formatting → fine-tuning."
      },
      "quellen": [
        {
          "titel": "Retrieval Augmented Generation (RAG) in Azure AI Search",
          "url": "https://learn.microsoft.com/en-us/azure/search/retrieval-augmented-generation-overview",
          "abgerufenAm": "2026-12-07"
        }
      ],
      "pruefstand": {
        "status": "freigegeben",
        "herkunft": "ki-erstellt",
        "erstellerModell": "autor-v1",
        "prueferModell": "gegenpruefer-v1",
        "prueferFamilie": "andere-familie",
        "geprueftAm": "2026-12-07",
        "befund": "Quelle und Eindeutigkeit bestätigt"
      }
    }
  ]
}
```

### Unterstützte Aufgabenformen (`form`)

| `form` | Beschreibung | Spezifische Felder |
|---|---|---|
| `einzel` | Einzelauswahl | `optionen[]` (genau 1× `richtig: true`) |
| `mehrfach` | Mehrfachauswahl | `optionen[]` (≥ 2× `richtig: true`), optional `auswahlAnzahl` |
| `raster` | Ja/Nein-Matrix | `aussagen[]` (`id`, `de`, `en`, `richtig`, `erklaerung`) |
| `serie` | Ja/Nein-Serie ohne Zurück | `optionen[]` (Ja/Nein), `serieId`, `seriePosition`, `serieGesamt` |
| `dropdown` | Code- oder Konfigurationslücken | `codeVorlage` (`{{0}}`, `{{1}}`), `luecken[]` |
| `zuordnung` | Zuordnung (Drag & Drop / Tippen) | `zuordnungQuellen[]`, `zuordnungZiele[]` |
| `reihenfolge` | Richtige Schrittfolge | `schritte[]` (in korrekter Soll-Reihenfolge) |
| `fallstudie` | Aufgabe zu einer Fallstudie | `fallstudieId` + `optionen[]` (oder `auswahlAnzahl` für Mehrfach) |

### Kompatibilität mit älteren Hermes-v2-Paketen

Beim Neuimport und beim Lesen eines bereits gespeicherten Hermes-v2-Caches prüft der ExamTrainer die normalisierten Fragen rein im Arbeitsspeicher auf ältere, eingebettete Fallstudienblöcke. Ein Block wird nur übernommen, wenn alle ausgefüllten Sprachfassungen mit einer eigenständigen nummerierten Zeile `Fallstudie N: Titel` bzw. `Case Study N: Title` beginnen, die Nummern übereinstimmen und jede zugehörige Frage eine eigenständige Hotspot-Frage-Zeile enthält. Ein gemeinsamer Block wird nur geteilt, wenn seine wiederholten Vorspänne je gemeinsamer Sprache übereinstimmen. Fehlende Abschnitte, uneinheitliche Nummern und widersprüchliche Vorspänne bleiben unverändert.

Übersicht (`Overview`/`Übersicht`), Umgebung (`Environment`/`Existing Environment`/`Umgebung`/`Bestehende Umgebung`) und Anforderungen (`Requirements`/`Anforderungen`) werden den vorhandenen drei Tabs zugeordnet. Text davor und unbekannte Abschnitte bleiben im aktuellen Tab. Code-Fences sind von Erkennung ausgenommen. Explizite Fallstudienverknüpfungen haben Vorrang; automatisch erzeugte IDs enthalten eine bereinigte Paketkennung und weichen deterministisch bei Kollisionen aus. Der Cache wird durch diese Leseaufbereitung nicht geändert.

Im Fallstudienpanel werden nur Markdown-Überschriften mit ein bis drei `#` und anschließendem Leerzeichen formatiert. Inhalt wird escaped; Code-Fences bleiben unverarbeitet, `####` und `#ohne Abstand` bleiben wörtlich. Alte Standardanweisungen werden je Aufgabenform nur bei exakter Übereinstimmung angepasst. Individuelle Texte, Beinahe-Treffer und bereits per `PATCH` veredelte Fragen bleiben erhalten.

## 3. Rückkanal: Export an Hermes (`examtrainer-rueckkanal-v1`)

Über **„Rückkanal-Paket für Hermes exportieren“** erzeugt die App eine lokale JSON-Datei ohne persönliche Daten:

```json
{
  "schemaVersion": "1.0",
  "typ": "examtrainer-rueckkanal",
  "exportiertAm": "2026-12-07T15:00:00.000Z",
  "pruefung": "AI-103",
  "gemeldeteFragen": [
    {
      "frageId": "ai103-agents-0001",
      "grund": "unklare_formulierung",
      "notiz": "Hinweis zur Abgrenzung von Bing Grounding vs. File Search",
      "gemeldetAm": "2026-12-07T14:50:00.000Z"
    }
  ],
  "trainerErklaerungen": [
    {
      "frageId": "ai103-agents-0001",
      "kompetenz": "foundry-agent-tools",
      "teilziel": "Select tools for Foundry agents",
      "erklaerung": "Eigene Zusammenfassung des Lernenden...",
      "abgehakteKernpunkte": [0, 1, 2],
      "gespeichertAm": "2026-12-07T14:55:00.000Z"
    }
  ],
  "fehlermusterStatistik": {
    "halbe_treffer": 3,
    "signalwort": 2
  }
}
```

Gemeldete Fragen werden lokal sofort als **gesperrt** markiert und erst wieder aktiv, wenn sie manuell entsperrt oder über ein aktualisiertes Fragenpaket ersetzt werden.

## 4. Lokale KI-Agenten-API & lokaler Paket-Store (`127.0.0.1:4173`)

Solange der lokale Server (`npm start`) läuft, stellt er zusätzlich diese rein lokalen Endpunkte bereit:

| Methode & Pfad | Funktion |
|---|---|
| `GET /api/status` | Serverstatus, aktives Profil, Modus und Anzahl lokaler Pakete |
| `GET /api/current` | Aktuell geöffnete Frage als JSON (im Prüfungsmodus ohne Lösungs-Spoiler) |
| `GET /api/current.md` | Aktuell geöffnete Frage direkt als lesbares Markdown für KI-Agenten |
| `POST /api/current` | Live-Abgleich aus dem Browser-Frontend |
| `GET /api/packs` | Liste aller lokal gespeicherten Pakete (`~/.examtrainer/packs/`) |
| `GET /api/packs/:packId` | Normalisierte Fragen eines lokalen Pakets |
| `POST /api/packs/import-dir` | Importiert einen lokalen Hermes-v2-Ordner (`fragen_paket.json` + `images/` + SHA-256 gegen `uebergabe.json`) |
| `PATCH /api/packs/:packId/questions/:questionId` | Speichert On-Demand-Übersetzungen (DE) oder aus Bildern extrahierte interaktive Felder dauerhaft im lokalen Paket-Cache |
| `DELETE /api/packs/:packId` | Löscht ein lokal importiertes Paket vollständig |
| `GET /api/packs/:packId/assets/*` | Liefert Paket-Bilder mit Traversal- und Symlink-Schutz aus |
