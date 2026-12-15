# Roadmap & Spezifikation: Anlässe, Fotos & Personenverwaltung

**Projekt:** `02_Softwareentwicklung_IT/personal_ai_agent`  
**Datum:** 2026-11-07  
**Status:** Verbindliches Anforderungsdokument (persistent erfasst auf Wunsch von Sebastian)

---

## 1. Übersicht & Zielsetzung

Dieses Dokument fixiert alle Anforderungen und Ausbaustufen für das Foto-, Personen- und Anlass-System des Personal AI Agents. Es dient als persistente Referenz, damit keine Wünsche oder Details verloren gehen.

---

## 2. Modul 1: Video-Standbilder & Bilddetails

### 1.1 Video-Standbilder bei Personen
- **Problem:** Manche Personen sind vor allem oder ausschließlich in Videoaufnahmen festgehalten (extrahierte Standbilder). Aktuell fehlt die nahtlose Anzeige und der Bezug zum Originalvideo.
- **Anforderung:**
  - Standbilder aus Videos werden in der Personenübersicht wie reguläre Fotos mit klarem Video-Indikator (z. B. kleines Play-Symbol `▶️`) dargestellt.
  - Ein Klick auf das Bild oder einen Aktionslink springt direkt zum Quellvideo (inklusive Übergabe des Zeitstempels des Frames).

### 1.2 Bilddetails & Metadaten-Einblendung
- **Anforderung:** An jedem Bild (im Vollbild, in der Galerie und in der Personenansicht) lassen sich die Bilddetails einblenden:
  - **Aufnahmedatum und Uhrzeit:** Exakt aus den EXIF-Daten oder dem Datei-Zeitstempel.
  - **Ort & Geotag:** Geografische Koordinaten sowie aufgelöste Ortsnamen (z. B. Fluss Steinau, Straße in Sahms, Brücke in Büchen).
  - **Kamera- & Quelldatei-Info:** Dateiname, Pfad, Auflösung.

### 1.3 Quervernetzung Person ↔ Anlass
- Von jedem Bild in der Personenansicht führt ein direkter 1-Klick-Absprung zum zugehörigen Anlass (Event), in dem das Foto aufgenommen wurde.

---

## 3. Modul 2: Anlässe-Management (Events & Sub-Events)

### 2.1 Filter & Sortierung
- Filter- und Sortierfunktion für die Anlässe-Liste:
  - Sortierung nach **Anzahl der Bilder** (Anlässe mit den meisten Bildern zuerst).
  - Sortierung nach **Datum** (neueste zuerst bzw. älteste zuerst).
  - Filter nach **Ort** oder **Kategorie**.

### 2.2 Verschieben & Verlegen von Bildern
- Mehrfachauswahl von Bildern innerhalb eines Anlasses.
- Aktion „In anderen Anlass verlegen“: Bilder können aus Anlass A ausgewählt und in einen bestehenden oder neu angelegten Anlass B verschoben werden.

### 2.3 Anlässe löschen & als „Unwichtig“ archivieren
- **Löschen:** Anlass komplett entfernen (Bilder verbleiben im allgemeinen Bestand oder werden freigegeben).
- **Als „Unwichtig“ markieren:** Eigene Kategorie / virtueller Ordner „Unwichtig / Archiv“. Markierte Anlässe stören nicht mehr die Hauptübersicht, bleiben aber im Hintergrund durchsuchbar.

### 2.4 Zusammenführen & Unteranlässe (Sub-Events)
- **Zusammenführen von Anlässen:** Mehrere Einzeltage (z. B. Tag 1, Tag 2, Tag 3 eines Urlaubs) können zu einem gemeinsamen Hauptanlass („Sommerurlaub 2026“) verschmolzen werden.
- **Unteranlässe (Hierarchie):**
  - Innerhalb eines Hauptanlasses (z. B. „Urlaub Italien“) können ausgewählte Bilder als Unterevent („Stadtausflug Florenz“) abgelegt werden.
  - In der Benutzeroberfläche bleibt der Kontext erhalten (Hauptanlass mit Unterpunkten).
- **Proaktive KI-Vorschläge:** Beim Betrachten eines Anlasses schlägt der Agent passende Zusammenführungen oder Verknüpfungen vor: *„Möchtest du diese 3 Tage zu einem gemeinsamen Urlaub zusammenführen?“*.

---

## 4. Modul 3: Personen-Erkennung, Serienbilder & Nachlernen

### 3.1 Bereinigung verpixelter & zu kleiner Gesichter
- Filterung von Mini-Gesichtsfeldern (< 40x40 Pixel oder unscharfe / verpixelte Erkennungen) im Zentroide- und Zuordnungsprozess, um Fehlzuordnungen zu vermeiden.

### 3.2 Serienbild-Abgleich (Gruppenbilder)
- Wenn auf einem Gruppenfoto alle oder mehrere Personen manuell benannt wurden:
  - Automatische Erkennung zeitlich naher Serienbilder (gleicher Anlass, Zeitabstand wenige Sekunden bis Minuten, ähnliche Komposition).
  - Prüffunktion / Vorschlag: *„Möchtest du die Namen für die weiteren 3 ähnlichen Gruppenfotos übernehmen?“*.
  - Ermöglicht 1-Klick-Bestätigung statt wiederholter manueller Eingabe.

### 3.3 Nachlernen über Lebensabschnitte (Phasen-Zentroide)
- **Problem:** Gesichter verändern sich über die Jahre (Kindheit, Jugend, Erwachsenenalter). Ein einziger globaler Mittelwert führt zu Verwechslungen oder Nicht-Erkennung.
- **Lösung:**
  - Berechnung dynamischer Phasen-Zentroide (Cluster je Lebensabschnitt / Dekade / Jahresbereich) für alle bereits benannten Personen.
  - Neuberechnung der offenen, noch unbenannten Gruppen gegen die aktualisierten Phasen-Zentroide.
  - Auflösung fehlerhafter Mischgruppen und Neusortierung mit hoher Treffsicherheit.
  - Bessere Vorschläge bei offenen Personen, die direkt benannt werden können.

---

## 5. Modul 4: Fenster- & Tab-Management, OrbitDesk-Leitwarte & Live-Voice

### 4.1 Tab-Leiste statt halb offener Sheets
- **Problem:** Aktuell öffnen sich Module (Erzählen, Gruppen, Chat-Verlauf, Modelle etc.) als halb offene Unteransichten (Bottom-Sheets) mit Schließen-Kreuz (`X`). Das wirkt unruhig und bricht den Arbeitsfluss.
- **Anforderung:**
  - Offene Programmteile/Module werden oben als **Tabs / Buttons** in einer gemeinsamen Leiste geführt:
    1. `💬 Chat`
    2. `📖 Erzählen`
    3. `👥 Gruppen`
    4. `📅 Alltag`
    5. `🪐 Orbit` (Leitwarte)
  - Nahtloser Wechsel zwischen geöffneten Ansichten per Klick auf die Tabs.
  - Vollwertige Fenster-/Tab-Verwaltung statt verdeckender Sheet-Overlays.
  - **Status (2026-11-08):** Umgesetzt & verifiziert (Paket 3a, Hermes Runde 21 FREI). Header-Tab-Leiste (`modul-tab-bar`) mit 5 Tabs (`chat`, `erzaehlen`, `gruppen`, `alltag`, `orbit`), vollem Zustandserhalt beim Umschalten (`hidden`-Toggle), Schließen via `✕`/Backdrop und isolierter Escape-Steuerung für Orbit. 48/48 Node-Tests und pytest Frontend-Suite grün.

### 4.2 Schwebender Live-Voice-Modus (Floating Overlay)
- Der Live-Voice-Modus schwebt über allen Programmteilen und Ansichten.
- Erlaubt die durchgehende, freihändige Steuerung und Sprachinteraktion in jedem Tab, ohne dass die Sprachsteuerung an ein bestimmtes Fenster gebunden ist.

### 4.3 Coding-Bereich als OrbitDesk-Leitwarte
- Der Coding- und Entwicklungsbereich wird zur zentralen **Leitwarte** ausgebaut.
- Feste Einbindung der OrbitDesk-Übersicht (Systemstatus, Agentenaktivität, Workflows).

---

## 6. Modul 5: Biografisches Foto-Wissen & Geschichten-Perspektiven

### 5.1 Fotografen-Heuristik (Biografisches Wissen vor 2013/2014)
- **Biografischer Fakt:** Sebastian hat sein erstes eigenes Smartphone (Sony Xperia T) erst zum Geburtstag 2013 oder 2014 bekommen.
- **Heuristik:**
  - Alle Fotos vor 2013/2014 können nicht von Sebastian mit dem Smartphone stammen.
  - Sie wurden höchstwahrscheinlich von **Papa** oder **Mama** fotografiert (Familienkamera / Elternhandy).
  - Bei der KI-Heuristik „Wer hat das Foto gemacht?“:
    - Ist Mama auf dem Bild -> Fotograf war höchstwahrscheinlich Papa.
    - Ist Papa auf dem Bild -> Fotografin war höchstwahrscheinlich Mama.
    - Sind beide nicht auf dem Bild -> Papa oder Mama.

### 5.2 Geschichten-Perspektiven & Rollen-Klarheit (`geschichte_erzaehlen_ki.py`)
- **Problem 1 (Rollenverwechslung):** Bei einem Anlass von 2011, auf dem Sebastian nicht abgebildet ist (sondern z. B. sein kleiner Bruder Daniel), formulierte die KI in der „Ich-Form“ die Geschichte aus der Sicht des Bruders (*„Ich, Daniel...“*).
- **Feste Regel:**
  - Der Nutzer / Erzähler ist **immer Sebastian**. Das „Ich“ ist ausnahmslos Sebastian.
  - Wenn Sebastian auf einem Bild **nicht** erkannt wurde, darf die KI bei „Ich-Form“ niemals die Identität einer anderen Person (z. B. Daniel) annehmen! Sie formuliert stattdessen aus Sebastians Sicht als Bruder/Sohn/Familienmitglied über die abgebildeten Personen (*„Auf diesen Fotos von 2011 sieht man meinen kleinen Bruder Daniel... Ich war damals...“*).
- **Problem 2 (Hölzerne Namensnennung):** Wenn Vor- und Nachname eingepflegt wurden, formulierte die KI steif: *„...wurde Vorname Nachname genannt“*.
  - Regel: In Erzählungen werden Personen natürlich genannt (Vorname oder familiäre Rolle wie *„mein Bruder Daniel“*), keine bürokratischen Vollnamen-Wiederholungen und keine Floskeln wie *„wurde genannt“*.
- **Perspektiven-Auswahl im UI:**
  - `Ich-Form (Sebastian blickt zurück)` – Standard
  - `Erzähler-Form (Neutral / 3. Person)`
  - Optional: *„Aus Sicht der abgebildeten Person (z. B. Daniel)“* (nur bei ausdrücklicher Wahl)

---

## 7. Modul 6: Personen-Register & Namenssynchronisation (Bild-Editor ↔ Katalog)

### 6.1 Vollständige Aggregation aller Namensquellen im Personen-Katalog
- **Problem:** Werden Gesichter im Erzählmodus oder Bild-Editor benannt (Hand-Gesichter oder Bild-Korrekturen), landen diese in `bild_korrekturen.json`. Der Personen-Katalog (`/api/gruppen/personen`) las bisher jedoch nur aus `bestaetigte_namen.json` (Quiz-Gruppen) und `zugeordnete_gesichter.json`.
- **Folge:** Neu über Anlässe/Bilder benannte Personen tauchen im Personen-Katalog gar nicht auf (*„Person existiert nicht“*).
- **Lösung:**
  - `gruppen_quiz.personen()` muss zwingend alle Quellen zusammenführen:
    1. `bestaetigte_namen.json` (Gruppen aus dem Quiz)
    2. `zugeordnete_gesichter.json` (manuelle Einzelzuordnungen)
    3. `bild_korrekturen.json` (im Erzählen & Bild-Editor benannte Gesichter)
  - Jede benannte Person erscheint sofort und lückenlos im Personen-Katalog (`👥 Gruppen` / Personenliste).
  - Profil, Beziehung und Notizen können sofort gepflegt werden.

---

## 8. Modul 7: Aufnahmedatum-Korrektur & Zeit-Tags (Einzelbild & Stapel-Übertrag)

### 7.1 Anzeige des Aufnahmedatums
- **Anforderung:** An jedem Bild wird das Aufnahmedatum (Tag, Monat, Jahr, Uhrzeit) gut lesbar angezeigt (z. B. `📅 15. Juli 2011, 14:30 Uhr`).
- Visuelle Kennzeichnung, ob das Datum aus den Original-EXIF-Daten stammt oder nachträglich manuell korrigiert wurde.

### 7.2 Manuelle Datumskorrektur am Einzelbild
- **Problem:** Manche Kameras hatten verstellte Datumsangaben (z. B. falsches Jahr 2002 statt 2012 oder 2011).
- **Lösung:** Direkt am Bild kann über ein Eingabefeld / Datepicker das Aufnahmedatum bzw. das Aufnahmejahr korrigiert werden.

### 7.3 Stapel-Übertrag auf gesamten Anlass / Gruppe (Batch-Zeit-Tag)
- **Anforderung:** Wenn ein ganzer Anlass oder eine Gruppe von Bildern falsch datiert ist (z. B. ganzer Urlaub steht auf 2002 statt 2012):
  - Knopf im Anlass: *„Aufnahmedatum auf alle Bilder dieses Anlasses übertragen“*.
  - **Modus 1 (Neues Basisdatum):** Alle Bilder erhalten das gewählte Datum.
  - **Modus 2 (Jahresverschiebung):** Nur das Jahr wird korrigiert (z. B. +10 Jahre von 2002 auf 2012), die relativen Tages- und Uhrzeitabstände der Bilder untereinander bleiben exakt erhalten!
- **Auswirkung:** Die Bilder sortieren sich nach dem Speichern automatisch in die richtige chronologische Reihenfolge und in den passenden Anlass ein.

---

## 9. Umsetzungs-Reihenfolge

| Paket | Thema | Priorität |
|---|---|---|
| **Paket 1** | Schlaf-Grafik (Hypnogramm & Kacheln) im Alltagsprotokoll | **Erledigt & gepusht** |
| **Paket 2** | Chat-Sprachaufnahme reparieren (Microphone-Drop & Polishing) | **Erledigt & verifiziert** |
| **Paket 3a**| UI/UX Tab-Leiste für 5 Module (`Chat`, `Erzählen`, `Gruppen`, `Alltag`, `Orbit`) | **Erledigt & verifiziert (Hermes Runde 21 FREI)** |
| **Paket 3b**| Schwebender Live-Voice-Modus (Floating Overlay über allen Tabs) | Hoch |
| **Paket 4** | Personen-Katalog Fix (Bild-Korrekturen anzeigen) & Geschichten-Prompt (Ich-Form / Namen) | Hoch |
| **Paket 5** | Aufnahmedatum-Anzeige, manuelle Datumskorrektur & Stapel-Übertrag auf Anlässe | **Erledigt (Hermes, 08.11.2026 — Code+Tests+Doku; Geräteabnahme offen)** |
| **Paket 6** | Bilddetails, Geotag-Anzeige & Video-Standbild-Absprung | Mittel-Hoch |
| **Paket 7** | Anlässe: Sortierung nach Bildanzahl, Verlegen & Unwichtig-Ordner | Mittel-Hoch |
| **Paket 8** | Anlässe: Zusammenführen & Unteranlässe mit Vorschlägen | Mittel |
| **Paket 9** | Personen: Phasen-Zentroide Nachlernen, Filter & Serienbild-Abgleich | Mittel |
| **Paket 10**| OrbitDesk-Leitwarte im Coding-Bereich | Mittel |
