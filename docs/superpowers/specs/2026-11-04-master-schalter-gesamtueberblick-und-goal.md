# Master-Schalter: Gesamtüberblick und messbarer Goal-Vorschlag

Stand: 04.11.2026, Erweiterung 3. Ergebnis einer technischen Bestandsaufnahme, kein Implementierungs- oder Gesamtabnahmebericht. Der Nutzer hat das neu formulierte Gesamt-Goal ausdrücklich aktiviert und **OrbitDesk** als englischen Anzeigenamen gewählt. Für die Unterbrechung des Codex-Laufs wurde Hermes auf seinen Wunsch vorübergehend Master; das ändert nicht die langfristig gewünschte Besetzung. Kein zweites Goal wurde automatisch angelegt; das früher gelöschte Goal wird nicht wiederhergestellt.

## 1. Gewünschtes Ergebnis und Rollen

Der Master-Schalter soll mehrere Softwareprojekte als übersichtliche Steuerzentrale orchestrieren. Sebastian arbeitet mit dem Thinker GPT-6.1 Sol in der Codex-App. Umsetzung und unabhängige Prüfung sollen an Hermes delegiert werden: GPT-6 Luna über Foundry als Worker, DeepSeek V4.1 Flash über Foundry als Reviewer. Das sind die jüngsten Nutzerentscheidungen; ältere Vorschläge, Sol zusätzlich als Hermes-Hauptmodell zu betreiben, gelten dafür nicht mehr.

Werkzeug, Modellfamilie, Deployment und Kostenweg sind getrennte Eigenschaften. Eine Route über Hermes macht aus einem GPT-Modell keine andere Modellfamilie. Bestehende Regeln gegen einen stillen kostenpflichtigen Ersatz eines nativen Codex-Workers bleiben bestehen; der ausdrücklich gewünschte Foundry-Worker ist ein eigener gewählter Ausführungsweg.

Benutzbarkeit bedeutet: je Thema sofort erkennen, wer arbeitet, pausiert oder wartet und worauf; wer als Nächstes übernimmt; welche Modelle tatsächlich laufen; welche Automatik aktiv ist; welche Änderung nur vorgemerkt oder bereits wirksam ist. Rollenmatrix und Regeln müssen einsehbar und kontrolliert änderbar sein.

## 2. Belege aus dieser Bestandsaufnahme

- `git pull --ff-only` im gemeinsamen Repo: Exit 0, bereits aktuell. Fremde lokale Änderungen bestehen, unter anderem in CHANGELOG und Neustartskript. Sie wurden nicht übernommen, gestagt oder überschrieben.
- Projektversion in `02_Softwareentwicklung_IT/master-schalter/pyproject.toml`: 0.5.1. Vorhanden sind CLI- und Windows-GUI-Einstiegspunkte. Das allein belegt keine fertige Release-Pipeline.
- `uebersicht_tabelle.py`: Canvas weiterhin ohne Hintergrundfarbe; vorhandener dunkler Stil bietet FLAECHE `#262624`. Die weiße freie Fläche ist noch zu korrigieren.
- `uebersicht.py` und `signale.py`: Gemini-Karte vorhanden, aber Rohdaten-Ausnahmen können `Argon: OK` ergeben. Ohne echte Messung werden Initialwerte mit 0 Prozent/Verfügbarkeit erzeugt. Diese Anzeige ist noch zu korrigieren; Live-Messquelle bleibt nachzuweisen.
- `_uebergabe_direkt_starten` verwendet inzwischen `um.Ergebnis`, `vorgang.id` und den Hintergrundaufruf. Die früheren drei Typ-/Aufruffehler sind im aktuellen Code nicht mehr vorhanden. Der Aufruf übergibt weiterhin keine alten/neuen Chatreferenzen; das passt nicht zum sicheren Wartevertrag. Die Zustellung ist damit nicht nachgewiesen.
- Warte-/Nachweisfelder existieren bereits in `assistent_vorgaenge.Vorgang`. Die Integration und tatsächlichen Fehlerwege müssen gegen den aktuellen Hauptstand geprüft werden; vorhandene Felder sind kein Beleg einer funktionierenden Übergabe.
- `modi.py` bindet Hermes-Worker noch an `deepseek/deepseek-v4.1-flash`; die neue Foundry-Luna-Zuordnung passt noch nicht in diesen Vertrag. Auch Kostenbeschriftungen nennen Hermes pauschal als OpenRouter. Kein Foundry-Treffer in der geprüften Master-Schalter-Quelle.
- Hermes-Hauptanbieter wurde per offizieller CLI als `azure-foundry`, Hauptmodell als `DeepSeek-V4.1-Flash` gelesen. Subagenten standen beim letzten Lesen auf `openrouter / deepseek/deepseek-v4.1-flash`.
- **Tatsächlich geändert und zurückgelesen:** `auxiliary.review.provider = azure-foundry`, `auxiliary.review.model = DeepSeek-V4.1-Flash`. Beide offiziellen Schreibbefehle sowie der anschließende Vergleich der Rücklesewerte waren erfolgreich; Abschluss `REVIEW_READBACK_OK`, Exit 0. Dies konfiguriert den Hermes-Review-Slot, belegt aber weder einen erfolgreichen Modellaufruf noch die Automatisierung unseres gesamten Prüfarbeitsablaufs. Hermes-Hauptmodell, Worker und Fallbacks wurden nicht geändert.
- Ein eigener lesender Hermes-Auftrag zur Bestätigung des genauen Luna-Deployments blieb mehr als acht Minuten ohne Ergebnis oder Nutzungsdatei. Ausschließlich sein zuvor eindeutig identifizierter eigener Prozessbaum wurde beendet; der ursprüngliche Aufruf endete anschließend mit Exit 1. Kosten dieses erfolglosen Auftrags sind mangels Nutzungsbeleg unbekannt, nicht null.
- **Nachtrag 04.11., Azure-Verwaltungsauskunft:** `gpt-6-luna` ist als Deployment und Modell in Version `2026-09-22` mit SKU `GlobalStandard` und Bereitstellungsstatus `Succeeded` gelistet. Der Verwaltungsnachweis belegt weder einen erfolgreichen Inferenzaufruf noch Quoten, tatsächliche Kosten oder den Hermes-Workerweg. Es wurde kein Ersatzmodell gewählt.
- **Vorübergehende Übernahme:** `masterwechsel uebergeben master-schalter hermes` setzte die Rolle lokal auf `hermes`; das anschließende Profil und die Besitzmarke bestätigen das. Ohne Zielchat blieb der Vorgang auf `rolle_gesetzt`, ohne Zustellung und ohne Empfangs-ACK. Das Themenprofil zeigt weiterhin `worker=claude`; die gewünschte Foundry-Luna-Route ist damit nicht eingerichtet oder gestartet.
- Die ältere isolierte Arbeitskopie `work/stufe4-abnahme-fixes` enthält weiterhin nicht committete technische Änderungen und Tests. Vor Übernahme mit dem inzwischen weiterentwickelten Hauptstand vergleichen; kein pauschales Kopieren oder Zurücksetzen.
- Unter `.github/workflows` wurden `typefree.yml` und `document-automation.yml` gefunden; keine dedizierte Master-Schalter-Pipeline. GUI-Startskripte/Einstiegspunkte sind von einem versionierten, getesteten Release zu unterscheiden.
- In dieser Bestandsaufnahme wurden keine Projektsuiten und keine erfolgreichen Live-Worker-/Review-/Übergabetests ausgeführt. Historische Zahlen sind keine aktuelle Freigabe.

## 3. Passende Orchestrierung

Microsoft unterscheidet sequenzielle Abläufe, parallele Arbeit, Hand-off, Group Chat und Magentic. Dabei koordiniert bei Magentic ein Manager dynamisch spezialisierte Agenten. Ein passendes Design muss nicht alle Aufgaben im gleichen Muster ausführen.

| Muster | Vorgesehener Einsatz | Feste Grenze |
|---|---|---|
| Sequenziell | Plan → Planprüfung → Umsetzung → Tests → Ergebnisprüfung → Auslieferung | Abhängige Schritte warten auf belegten Abschluss |
| Parallel | Überschneidungsfreie Code-/Test-/Rechercheaufträge | Zunächst insgesamt zwei gleichzeitige Modellaufrufe; schreibende Arbeit isolieren |
| Hand-off | Echter Wechsel der zuständigen Sitzung/des Masters | Zustellung, Annahme, Übergabepaket und aktueller Besitzer müssen belegt sein |
| Group Chat / Architekturrat | Begrenzte Diskussion einer schwierigen Entscheidung | Maximal zwei Beratungsrunden im Startprofil, danach Entscheidung oder begründete Eskalation |
| Magentic | Ziel in Aufgaben zerlegen und Fortschritt dynamisch koordinieren | Persistentes Aufgabenbuch, Abhängigkeiten, Kosten-/Zeitgrenzen und Erkennung von Stillstand |

**Empfehlung:** Koordinator mit persistentem Aufgabenbuch; sequenzielle Qualitätsstationen; Parallelität für unabhängige Aufgaben; Hand-off für echte Zuständigkeitswechsel; Architekturrat ausdrücklich bei Bedarf. Kein vorsorglicher Frameworkwechsel. Erst vorhandene Hermes-/Master-Schalter-Funktionen wiederverwenden und Integrationslücken belegen.

Hermes-Mixture-of-Agents ist eine mögliche beratende Ausführung eines Architekturrats. Ein Aggregator führt Werkzeuge aus, Referenzen beraten. Das ersetzt keine eigenständige Ergebnisprüfung mit tatsächlichem Quellstand und Testbelegen. Anfangs ein Referenzmodell, Beratung einmal pro Nutzerauftrag; keine unbegrenzte Schleife. Das allein realisiert noch keinen moderierten Group-Chat-Workflow.

## 4. Vollständige Aufgabenliste und Reihenfolge

### P0 – Tragfähige Backend- und Transportbasis

- [ ] Foundry-Routen vollständig belegen: Das GPT-6-Luna-Deployment ist über die Azure-Verwaltungsliste bestätigt (siehe Nachtrag); ein tatsächlicher Workeraufruf, RPM und gemeinsame/getrennte Quotenpools bleiben offen. Keine Umbenennung oder Modellsubstitution; 200000–250000 TPM sind bislang Nutzerangabe.
- [ ] Ursache des ergebnislosen Hermes-CLI-Auftrags untersuchen. Harte beobachtbare Frist, terminalen Status und bereinigten Fehler statt unbegrenzter stiller Prozesse herstellen. Bei unklarem Zustand nicht blind erneut senden.
- [ ] Reviewer-Einstellung in einer neuen Hermes-Sitzung wirksam prüfen. Worker anschließend über offizielle Hermes-Schnittstelle konfigurieren; Rückleseprüfung und Rückweg sichern. Unterstützte Hilfsmodell-Slots einzeln zuordnen, Fähigkeiten prüfen; Bildanalyse benötigt ein bildfähiges Modell.
- [ ] Master-Schalter-Rollenvertrag für Werkzeug + Modell + Deployment + Kostenweg anpassen; pauschale OpenRouter-Beschriftungen ersetzen. Thinker in der App bleibt erhalten.
- [ ] Codex→Hermes-Auftrag, Hermes-Empfang, Ergebnis→Codex und eigenes Empfangs-ACK technisch belegen. Konfiguration oder laufende Arbeit allein sind kein ACK. Kein Desktop-Klickbot als Transport.
- [ ] Je Thema passende vorhandene Hermes-Partner prüfen oder kontrolliert neu anlegen/verknüpfen. Alte Chats erst nach gesicherter Übernahme und geprüfter exakter Zuordnung archivieren. Private Zuordnungen bleiben bei Hermes. Fehlende Paare sichtbar melden.
- [ ] Sichere UI-Abgabe mit Von-/Nach-Chat, wartendem alten Master, Übergabeprotokoll, Abbruch und Recovery vollständig anbinden. Unterbrechen ist eine eigene ausdrücklich unterstützte Aktion.

### P1 – Ehrliche, gut bedienbare Steuerzentrale

- [ ] Dunkle freie Tabellenfläche; große skalierbare Themenansicht und lesbare Dropdowns.
- [ ] Master, Reviewer, Worker, Modell, Arbeitsweise und Auto-Freigabe pro Thema direkt bearbeiten. Änderungen erst vormerken, gesammelt prüfen/bestätigen; Zurücksetzen und fremde Änderungen erhalten. Keine Wirkung allein durch Auswahl.
- [ ] `Automatisch` und `Workflow` um tatsächlich aufgelöste Rollen/Modelle ergänzen. Sollwahl und tatsächlich gestartete Ausführung getrennt zeigen.
- [ ] Matrix-/Workflowdialog auf vollständige Rollen- und Modellzuordnung prüfen und konsolidieren; vorhandene Funktionen nicht erneut erfinden. Vorlagen Sparsam, Standardentwicklung und Architekturrat.
- [ ] Gemini-Verbrauch, Rest und Reset nur aus belegter Quelle. Fehlende/kaputte/alte Messungen sichtbar unbekannt; keine durch Lesen erzeugten Nullwerte. Tatsächliche Quotenfenster verwenden.
- [ ] Je Thema nachvollziehbar: arbeitet, wartet auf wen/was, pausiert, Fehler, erledigt; nächster Schritt und Automatikzustand. Geöffnete Dialoge dürfen Aktualisierung und Bedienung anderer Themen nicht blockieren.
- [ ] Eigene programmatische GUI-Teststelle für echte Widgets und Dialoge mit isolierten Testdaten; stabile Bereichskennungen statt Desktop-Fernsteuerung.

### P2 – Kontrollierte hybride Orchestrierung

- [ ] Persistente Aufträge mit Goal-Version, Aufgaben-ID, Abhängigkeiten, Anbieter-/Modellroute, Status, Ergebnis und Abnahmebeleg; Zustand nach Neustart wiederaufnehmen.
- [ ] Sequenzielle Qualitätsstationen und nachvollziehbare Worker-/Reviewer-Trennung umsetzen.
- [ ] Überschneidungsfreie Aufgaben parallel ausführen; gleichzeitige Aufrufe einschließlich Hilfsmodelle und Berater reservieren, nicht nur Subagenten zählen. Grenze eigener Prozesse gegenüber fremden Aufrufen offenlegen.
- [ ] Begrenzten Architekturrat/MoA als optionale Vorlage integrieren. Routenvorschläge aus Aufgabenbeschreibung erklären; Namen erteilen keine Berechtigungen. Plugins erst bei tatsächlichem Bedarf und kompatibler Version installieren.
- [ ] Vollständiges Goal samt akzeptierten Ergänzungen, Prüfkriterien und Fortschritt übergeben; hin und zurück gegen dieselbe Version und Inhaltsprüfung kontrollieren. Wiederholte Zustellung idempotent behandeln.
- [ ] Stillstand, Wiederholungen, maximale Laufzeit und Abbruch technisch erkennen. Einen optionalen kritischen Kontroll-Skill wie „Grill me“ nur nach Prüfung seiner tatsächlichen Verfügbarkeit und Rolle ergänzen; messbare Abnahme bleibt Pflicht.

### P3 – Kosten, Belege und Auslieferung

- [ ] Genannten 170-EUR-Rahmen bis 25.11.2026 auf tatsächlichen Rest, Ablaufzeit und Preis-/Währungsbasis prüfen. Kleines eigenes Live-Testbudget festlegen; keine implizite Freigabe, den gesamten Betrag zu verbrauchen.
- [ ] Kosten, Tokenverbrauch, Reservierungen, Kontext und Cache-Treffer als konfigurierbare Spalten/Zeitraumübersicht. Abo/API, gemeldete/geschätzte Kosten und unbekannte Werte unterscheiden. Keine unbewiesenen Nullen, Einsparungen oder Wechselkurse.
- [ ] Quellen aus altem Arbeitsstand gezielt konsolidieren; Hauptstand mit vollständigem Prüfbefehl und unabhängiger Ergebnisprüfung abnehmen. Code und Dokumentation zusammenhalten; keine fremden Änderungen stagen.
- [ ] Version/Commit anzeigen, Windows-Selbstaufruf, Startmenü, Autostart, Neustart und Rückweg praktisch prüfen. Release-Bau über eigene CI-Pipeline ergänzen, solange sie fehlt ehrlich kennzeichnen.
- [ ] Hermes-Kostenkontrolle als technisches Portfolio-Fallbeispiel mit tatsächlich gemessenen Ergebnissen dokumentieren. Persönliche Lebenslauftexte ausschließlich bei Hermes bearbeiten.

### P4 – Projekt-Goals und sprachfähiger Koordinator über MCP

- [ ] Projektbezogene Goals mit stabiler Kennung, Version, überprüfbaren Kriterien, Fortschritt, Abhängigkeiten und letzter belegter Änderung einführen. Übergeordnetes Goal mit den Teilzielen verbinden; keine Fortschrittsprozente allein aus einer Modellbehauptung. Projekt-Goals sind Backend-Datensätze und nicht automatisch native Goals beliebiger anderer Agentenprodukte.
- [ ] Bestehenden Personal-AI-Chat als zentrale Text-/Sprachoberfläche verwenden. Ein möglicher späterer Mini-Chat im Tray nutzt denselben Zustand; keine zweite unabhängig gepflegte Goal-Datenbank. Der Koordinator plant und fragt nach, überschreibt aber nicht still die gewählten Master der einzelnen Themen.
- [ ] Vorhandenen MCP-Plan `.hermes/plans/2026-11-02_master-schalter-mcp.md` berücksichtigen. Er beschreibt einen lokalen stdio-Server, ist aber kein Nachweis einer Implementierung: im geprüften Hauptstand wurde kein entsprechendes MCP-Modul gefunden. Bestehenden Arbeitszweig/Prüfstand vor Neubau abgleichen.
- [ ] Vorhandene Personal-AI-Bausteine technisch wiederverwenden: `backend/app/router/transcribe.py` besitzt den Sprachendpunkt; `frontend/app.js` enthält Browser-Sprachausgabe. `backend/app/services/hermes_gateway.py` spricht den PC-Hermes-API-Server an. Die tatsächliche Gerätekonfiguration wurde nicht gelesen; Erreichbarkeit und Audioausgabe sind noch zu testen.
- [ ] Architekturvorschlag: Personal-AI-Chat/Sprachaufnahme → bestehendes Backend → authentifizierter PC-Hermes-Zugang → lokaler MCP-Client/Server der Leitwarte → Projekt-Goals und Auftragszustände; Ergebnis zurück in denselben Chat, optional vorlesen. stdio ist lokal; es verbindet Handy und PC nicht selbst. Kein zusätzlicher ungeschützter MCP-Netzwerkport und keine Schlüssel im Frontend.
- [ ] MCP-Werkzeuge zum Status-/Goal-Lesen und zur Kostenübersicht sowie begrenzte Aktionen für Goal-Entwurf/-Bestätigung, Start, Pause und Wiederaufnahme definieren. Schema, Befugnisprüfung und Frist je Werkzeug; Änderungen wirken erst nach der für den Auftrag geltenden Freigabe. Bereits autorisierte Arbeit nicht bei jedem Teilschritt erneut bestätigen lassen. Spracherkennung allein ist keine Bestätigung einer mehrdeutigen Änderung.
- [ ] Vorhandene Projekt-Goaldaten sind maßgeblich; ein Chattext oder eine Sprachantwort ist nur ihre Erklärung. Sprach- und GUI-Änderungen benutzen denselben Mutationsvertrag, dieselben Versionsprüfungen und Warteschlangen. Bei geändertem Ist-Stand einen Entwurf erneut prüfen, nicht einen alten Sprachauftrag blind überschreiben lassen.
- [ ] Persönliche Gespräche und Audio bleiben im vorhandenen freigegebenen Hermes-/Personal-AI-Datenweg. Ein Codex-Code-Worker bekommt ausschließlich einen bereinigten technischen Auftrag. Private Goal-Inhalte bleiben bei Hermes; die Leitwarte hält nötigenfalls nur bereinigte technische Kriterien und eine lokale Referenz.
- [ ] Bestehenden `HermesGateway._start_antwort_poller` prüfen: er ruft wiederholt `_chat_completion_stream(auftrag)` und damit `/v1/chat/completions` auf. Das kann eine erneute Anfrage statt einer Statusabfrage sein; tatsächliche Mehrfachausführung/-abrechnung wurde nicht live nachgewiesen. Eine Abfrage des bestehenden Jobs darf keine neue Umsetzung anstoßen. Bei PC-Ausfall ehrlich offline/vorgemerkt statt zugestellt melden.

### P5 – Foundry-Kosten pro Modell und neuer Anzeigename

- [ ] Der Nutzer berichtet die Verwendung von Terra über Foundry. Daraus folgt keine automatische Änderung der Thinker-/Worker-Rollen. Modell- und Deploymentkennung sowie tatsächlichen Preis intern bei Hermes prüfen; keine konkrete Terra-Kennung oder Preise aus dem Namen raten.
- [ ] Kostenereignisse von Foundry für jedes tatsächlich benutzte Modell normalisieren, einschließlich Hauptmodell, Worker, Reviewer, Hilfsmodelle und MoA-Berater. Erfasst werden technische Aufrufkennung, Projekt-/Goal-Bezug, Route, Modell/Deployment, Zeit, Input-/Output-/Cache-Tokens, Preisquelle/-stand, Währung und Schätzstatus. Keine Prompts, Audioinhalte, Schlüssel oder Endpunkte in den Kostenfeed.
- [ ] Hermes-Kostenleiste und Leitwarte aus derselben bereinigten Berechnung speisen. Bestehende OpenRouter-Funktionen auf Wiederverwendung prüfen; dessen Tarife nicht auf Foundry übertragen. `hermes_cli/models_pricing.py` bietet Katalog-/Pricing-Helfer; deren Existenz beweist noch keine Foundry-Preisabdeckung.
- [ ] Für nachweislich tokenbasiert abgerechnete Deployments gilt bei Preisen je Million Tokens: `Schaetzung = ((Input - Cache) * Preis_Input + Cache * Preis_Cache + Output * Preis_Output) / 1000000`. Cached Tokens sind ein Teil der Eingabe, Reasoning-Tokens bei den entsprechenden Azure-Antworten ein Teil der Ausgabe; beides nicht nochmals addieren. Die konkreten Usage-Felder und Cache-Tarife pro verwendeter API prüfen. Andere Abrechnungsarten nicht mit einer erfundenen Tokenformel darstellen.
- [ ] Jede echte API-Anfrage genau einmal erfassen; Streaming-Zwischenstände ersetzen statt addieren. Unterschiedliche echte Retry-Aufrufe nicht als bloße Duplikate löschen. Abgebrochene/fehlgeschlagene Aufrufe können Verbrauch haben: fehlende Usage oder HTTP-Fehler bedeuten nicht automatisch Kosten null.
- [ ] Preisregister nach Deployment, Version, Region, Bereitstellungs-/Abrechnungsart und Währung führen. Preis ohne Quelle/Stand als unbestätigt markieren. Fehlender Tarif liefert „Schätzung nicht verfügbar“, keinen Nullpreis. EUR-Umrechnung nur mit dokumentiertem Kurs/Datum; Originalwährung erhalten.
- [ ] In Hermes und Leitwarte Session-/Auftrags-/Projekt-/Zeitraumkosten, tatsächliche Modellroute, Tokens/Cache, Preisstand und Budgetreservierungen zeigen. Lokale Schätzung, bestätigte Abrechnung und verfügbares Guthaben sind getrennte Größen. Späteren Abgleich mit Azure Cost Management ermöglichen; keine sofortige oder kontoweite Genauigkeit versprechen.
- [ ] Gewählten englischen Anzeigenamen **OrbitDesk** in Fenstertitel, Anzeige und Dokumentation umsetzen; keine Aussage über Marken-/Domainverfügbarkeit. Interne Paket-/Toolnamen und gespeicherte Themen nicht pauschal umbenennen. Kompatible Einstiege, Konfigurationsübernahme und Rückweg testen. Die Auswahl ist bestätigt, die Umbenennung noch nicht implementiert.

## 5. Aktives Gesamt-Goal und seine messbare Konkretisierung

Vom Nutzer aktivierter Zieltext:

> Baue den Master-Schalter zu einer transparenten, bedienbaren und kostenbegrenzten Steuerzentrale für mehrere Softwareprojekte aus. Nutze die vereinbarte Thinker-/Worker-/Reviewer-Besetzung und erfülle die Aufgaben sowie Abnahmekriterien des verlinkten Überblicks. Belege den vollständigen Ablauf durch echte Ausführungen und nachvollziehbare Ergebnisse.

Konkretisierung einschließlich der nachfolgenden Nutzerergänzungen:

Baue den Master-Schalter zu einer transparenten, bedienbaren und kostenbegrenzten Steuerzentrale für mehrere parallele Softwareprojekte aus. GPT-6.1 Sol in der Codex-App bleibt Thinker; Hermes führt die Umsetzung mit dem exakt bestätigten GPT-6-Luna-Deployment über Foundry aus und prüft unabhängig mit DeepSeek V4.1 Flash über Foundry. Nutze einen persistenten Koordinator mit sequenziellen Qualitätsstationen, isolierter paralleler Arbeit, belegten Hand-offs und einem optionalen begrenzten Architekturrat. Erfülle die Aufgaben P0 bis P5 und die Abnahmekriterien M1 bis M13 dieses Dokuments. Konfigurationswerte, Unit-Tests oder gestartete Prozesse allein gelten nicht als erfolgreiche Ende-zu-Ende-Ausführung. Fehlende Modellverfügbarkeit oder Messquellen bleiben ausdrückliche Blocker; keine stillen Ersatzmodelle, erfundenen Kontingente oder Empfangsbestätigungen. Projektbezogene Goals werden aus dem bestehenden Personal-AI-Chat per Text und Sprache über eine belegte MCP-Verbindung koordiniert. Foundry-Kosten einschließlich Terra werden modellgenau geschätzt und konsistent in Hermes und Leitwarte angezeigt; der bestätigte neue Anzeigename erhält bestehende Aufrufe und Daten.

### Messbare Abnahmekriterien

| ID | Nachweis für erreicht |
|---|---|
| M1 Backend und Modelle | Thinker-, Worker- und Reviewerrouten sind eindeutig; Backend-Rücklesen stimmt mit Soll überein. Für Worker und Reviewer je ein erfolgreicher begrenzter technischer Live-Auftrag mit tatsächlicher Anbieter-/Modellkennung. Exaktes GPT-6-Luna-Deployment belegt; Sitzung übernimmt konfigurierte Werte. |
| M2 Zehn normale Ende-zu-Ende-Läufe | Drei sequenzielle Läufe, drei parallele Szenarien mit je zwei unabhängigen Teilaufgaben, zwei vollständige Codex→Hermes→Codex-Runden und zwei begrenzte Architekturrat-Szenarien erfolgreich. Ausführung in drei isolierten synthetischen Testprojekten, ohne private Projektinhalte. |
| M3 Prüfbare Ergebnisse | Jeder der zehn Läufe hat Aufgaben-ID, Zeitpunkte, tatsächliche Route, Eingabe-/Ergebnisversion, Prüfkriterium und belegtes Endergebnis. Codeaufträge liefern Quelländerung, passende Tests, Dokumentation und frisches unabhängiges Review; kein Lauf bestätigt seine eigene Gesamtfreigabe. |
| M4 Sicherer Goal-Transport | Beide Rundreisen erhalten vollständiges Goal, akzeptierte Ergänzungen und Fortschritt. Version und deterministischer Inhaltsfingerabdruck stimmen vor/nach Übertragung; jede Richtung hat tatsächlichen Empfangsbeleg und eindeutigen Besitzer. Keine verlorene oder doppelt ausgeführte Teilaufgabe. |
| M5 Acht Fehlerfälle | Je ein reproduzierbarer Nachweis für 429, Timeout, fehlendes Deployment, erschöpftes Budget, abgelaufenes Guthaben, Prozessabbruch mit Neustart, defekten Zustandsdatensatz und Abbruch eines laufenden Auftrags. Jeder Fall endet eindeutig blockiert/abgebrochen/wiederaufgenommen; keine Erfolgsmeldung ohne Beleg und keine automatische Wiederholung unklar abgeschlossener Schreibaktionen. |
| M6 Grenzen wirksam | Im Test höchstens zwei gleichzeitig laufende eigene Modellaufrufe, einschließlich Hilfsmodelle und MoA-Referenzen. Budgetreservierung vor Start; keine eigenen bezahlten Starts bei ausgeschöpftem/abgelaufenem Budget. Für jeden getesteten Auftrag gilt eine dokumentierte endliche Frist; eigene Prozesse enden spätestens zehn Sekunden nach Fristablauf oder zeigen einen konkreten Bereinigungsfehler. |
| M7 Bedienung | Programmatische Bedienung erreicht alle vorhandenen interaktiven GUI-Bereiche. Je Thema sämtliche Rollen-/Modellfelder, Matrix, Automatik, Entwurf, Bestätigen, Verwerfen und Übergabe geprüft. Lokale Backend-Statusänderungen erscheinen spätestens fünf Sekunden nach Ereigniseingang in der Übersicht. Dunkle Fläche bleibt bei null/einer/vielen Zeilen und Größenänderung erhalten; keine blockierte GUI während laufender Arbeit. |
| M8 Messungen und Kosten | Fehlende, defekte und veraltete Messung, echter Nullwert, erschöpftes Limit und zukünftiger Reset werden getrennt korrekt angezeigt. Gemini-Livequelle und deren echte Fenster nachgewiesen. Alle zehn Läufe haben Token-/Kostenbelege oder ausdrücklich unbekannte Angaben; unbekannte Kosten zählen nicht als null. Globale Kostenbegrenzung nicht behaupten, wenn nur eigene Aufträge kontrolliert sind. |
| M9 Auslieferung | Vollständiger Projekt-Prüfbefehl liefert am finalen Quellstand Exit 0, alle blockierenden unabhängigen Reviewbefunde sind geschlossen. Versioniertes Windows-Paket über grünen Release-Bau; installierter Startmenü-/Tray-/Autostart- und Rückwegtest dokumentiert. Code, Dokumentation und technische Portfolio-Belege passen zum ausgelieferten Stand. |
| M10 Transparenz und Datenschutz | Übersicht zeigt für alle drei Testprojekte aktuelle Rolle, tatsächlichen Auftrag, Warten/Pause/Fehler, nächsten Schritt und Automatik. Protokolle enthalten keine Schlüssel oder privaten Originalinhalte; sensible Daten/Zuordnungen bleiben bei Hermes. Rücksetzbare Konfigurationsänderungen und bestätigter Ist-Stand sind dokumentiert. |
| M11 Projekt-Goals, MCP und Sprache | Zusätzlich zum bisherigen Korpus sechs Szenarien jeweils per Text und Sprache mit synthetischen Daten prüfen: Projektübersicht abfragen, Wartegrund erklären, Goal mit Prüfkriterium anlegen, Goal-Kriterium versioniert ändern, Projekt geordnet pausieren, nächsten belegten Schritt erklären und auf Wunsch vorlesen. Dieselben Goals/Zustände erscheinen im Personal-AI-Chat und der Leitwarte; bestätigte Änderung erst im richtigen Thema wirksam. Mindestens ein echter Handy→Backend→PC-Hermes→MCP→Leitwarte→Chat-Durchlauf mit Sprachaufnahme und hörbarer Antwort; Kosten dieses Durchlaufs erfassen. Zusätzlich PC offline, mehrdeutiger Themenname, veralteter Änderungsentwurf und wiederholte Statusabfrage testen: keine unbeabsichtigte Mutation, kein neuer Arbeitsauftrag allein durch Polling, keine falsche Zustellmeldung. |
| M12 Modellgenaue Foundry-Kosten | Ein reproduzierbarer Korpus aus zehn Kostenfällen: normales Usage, Cache-Anteil, enthaltene Reasoning-Ausgabe, Streaming-Duplikat, echter separat berechneter Retry, Modellwechsel, unbekannter Preis, abweichende Währung, fehlende Usage nach Fehler, rückgemeldeter Abrechnungsabgleich. Synthetische Tarife eindeutig als Testpreise markieren. Ein Rechenfall Input=10000, Cache=4000, Output=2000 und Preise 10/2/30 pro Million in derselben Testwährung ergibt exakt 0,128; bereits enthaltene Reasoning-Tokens ändern dieses Ergebnis nicht. Für mindestens einen echten Foundry-Terra-Aufruf Preisquelle und gemessene Usage belegen; Hermes-Leiste und Leitwarte zeigen innerhalb der dokumentierten Rundung dieselbe Schätzung. Unbekannte Preise/Kosten bleiben unbekannt. |
| M13 Name und Kompatibilität | Vom Nutzer gewählter englischer Anzeigename ist in Oberfläche und Dokumentation konsistent. Bestehende Startbefehle, gespeicherte Themen/Goals, MCP-Konfiguration und Rückweg bleiben funktionsfähig oder erhalten eine getestete Migration. Der Name wird nicht ohne Nutzerwahl festgeschrieben. |

Die drei Testprojekte und zehn ursprünglichen Läufe bilden weiterhin den Kernkorpus; M11 und M12 kommen zusätzlich hinzu. Sie ersetzen weder die vollständige Projektsuite noch die offene Funktionsliste. Die Änderung eines Abnahmekriteriums ist eine bewusste neue Zielentscheidung, keine automatische Anpassung an schon fertigen Code. Bei Änderungen am Personal AI Agent dessen Backend-/Frontend-Prüfbefehle ebenfalls frisch ausführen; private Daten prüft ausschließlich Hermes.

## 6. Nächster konkreter Umsetzungsschritt

Das Azure-Deployment für Foundry-Luna ist benannt, aber der tatsächliche Aufruf und der Rollenvertrag sind noch offen. Einen verlässlich begrenzten Hermes-Zugang herstellen und den bereits gespeicherten Reviewer in einer neuen Sitzung prüfen. Erst danach Workerauftrag und Ergebnisrückweg als echten kleinen Durchlauf abnehmen. Die UI-Korrekturen können separat vorbereitet werden. Keine Backend-Umstellung allein durch diese Bestandsaufnahme.

## Quellen und Grenzen

- Vorhandener technischer Entwurf: `2026-11-04-master-schalter-foundry-limits-design.md`. Dieser Überblick ergänzt ihn und aktualisiert insbesondere die Rollenentscheidung und den tatsächlich gesetzten Review-Slot.
- Microsoft-Muster: https://learn.microsoft.com/en-us/agent-framework/workflows/orchestrations/
- Architektur und Abwägungen: https://learn.microsoft.com/en-us/azure/architecture/ai-ml/guide/ai-agent-design-patterns
- Hermes-MoA: https://github.com/NousResearch/hermes-agent/blob/main/website/docs/user-guide/features/mixture-of-agents.md
- MCP-Werkzeugvertrag: https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/specification/2025-11-25/server/tools.mdx
- Foundry-Kosten und Abrechnungsabgleich: https://learn.microsoft.com/en-us/azure/foundry/concepts/manage-costs
- Usage-basierte Kostenschätzung: https://learn.microsoft.com/en-us/azure/foundry/agents/concepts/agent-optimizer-costs
- Azure-Reasoning-/Usage-Felder: https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/reasoning
- Konkrete Kursunterlagen des Nutzers wurden nicht gelesen. Keine Behauptung, alle seine AI-103-Inhalte geprüft zu haben. Empfehlungen und Zahlen M1–M13 sind das konkretisierte Projektziel, keine zugesicherten Produkteigenschaften der Hersteller. Neben der einzeln belegten Review-Slot-Konfiguration und der vorübergehenden lokalen Mastersetzung bleiben Umsetzung und Ende-zu-Ende-Nachweise offen.
