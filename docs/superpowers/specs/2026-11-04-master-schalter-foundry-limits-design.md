# Master-Schalter: dunkle Fläche, ehrliche Gemini-Limits und Foundry-Zusatzkapazität

Stand: 04.11.2026. Technischer Entwurf aus dem aktuellen Nutzerauftrag. Noch keine Implementierungs- oder Ergebnisfreigabe. Das frühere Chat-Goal wurde vom Nutzer gelöscht und wird nicht neu angelegt.

## Auftrag und Reihenfolge

Der Nutzer möchte die große weiße Fläche der Übersicht dunkelgrau im vorhandenen App-Stil sehen, die erschöpften Gemini-Limits oben erkennen und zusätzliche über Hermes erreichbare Foundry-Modelle in den Workflow aufnehmen. Genannter Budgetrahmen: 170 EUR bis 25.11.2026. Auf die Rückfrage zu Tokens pro Minute antwortete er: 200000–250000. Diese Angabe ist eine Spanne, keine verifizierte konkrete Deployment-Quote; RPM und gemeinsame oder getrennte Quoten sind noch unbekannt.

Je Antwort eine Änderung, danach Rückmeldung abwarten. Reihenfolge: (1) begrenzter Darstellungsfix; (2) Gemini-Messvertrag und Anzeige; (3) Foundry-Adapter und begrenzter Testbetrieb. Diese Schritte erhalten jeweils eigene Implementierungspläne und Gegenprüfung. Keine automatische Änderung der Master-/Worker-Rollen durch diesen Entwurf.

## Verifizierter Ausgangsstand

Projektpfade relativ zu `02_Softwareentwicklung_IT/master-schalter/`:

- `src/master_schalter/uebersicht_tabelle.py`: `ThemenTabelle.__init__` erzeugt `tk.Canvas` ohne `background`. Der unbedeckte Bereich unter wenigen Zeilen nutzt dadurch die helle Tk-Standardfarbe. Der bestehende Stil definiert `FLAECHE = #262624`, `GRUND = #1f1e1d`.
- `src/master_schalter/uebersicht.py`: Drei obere Karten für Claude, Codex und Gemini existieren bereits. `snapshot_anwenden` liest zusätzlich selbst Gemini-Rohdaten; fehlende Argon-Werte und Ausnahmen können als `Argon: OK` erscheinen.
- `src/master_schalter/signale.py`: `gemini_initialisieren_wenn_noetig` schreibt ohne Messung 0 Prozent und Verfügbarkeitsbehauptungen. `gemini_lesen` kann als Lese-Nebenwirkung diese Datei erzeugen und ersetzt ungültige/fehlende Prozentwerte durch 0. Die Existenz einer Serverdatei wird als Anlass für einen verfügbaren Anfangsstand verwendet.
- `src/master_schalter/uebersicht_modell.py`: `aufnehmen` bindet Gemini an den Snapshot an. Fehler können den Gemini-Eintrag ganz entfallen lassen. Die Lageentscheidung verwendet bislang Claude/Codex; das ist keine Gemini-Verfügbarkeitsentscheidung.
- `src/master_schalter/modelle.py`: Der geprüfte Werkzeugkatalog unterstützt derzeit Claude/Codex. Eine Suche in Projektquelle und Tests fand keine Foundry-/Azure-Anbindung.
- Projekt-Prüfbefehl laut README: aus dem Projektverzeichnis `.venv/Scripts/python.exe -m pytest -q`. In dieser Untersuchung noch nicht ausgeführt. Historische Testergebnisse sind keine Freigabe für diese Änderungen.

Git wurde vor der Untersuchung mit `git pull --ff-only` synchronisiert: bereits aktuell. Viele fremde Änderungen sind vorhanden; insbesondere bestehende Änderungen in CHANGELOG und neustart.ps1 dürfen nicht übernommen oder überschrieben werden. Kein Issue zum neuen Umfang wurde in der aktuellen Liste offener Issues gefunden. Dieser Entwurf beansprucht kein bestehendes Issue und enthält keine fremden Chatdaten.

## 1. Dunkle Tabellenfläche

Entscheidung des Entwurfs: Canvas-Hintergrund explizit an `uebersicht_stil.FLAECHE` binden. Bestehende Farben und Tkinter beibehalten; kein Frameworkwechsel und keine Schriftinstallation.

Abnahme: echtes eigenes Tk-Testfenster mit null, einer und mehreren synthetischen Themenzeilen sowie nach Größenänderung. Unbedeckte Canvas-Fläche hat aufgelöst dieselbe RGB-Farbe wie FLAECHE; Scrollen, Dropdowns und Zeilenbindung funktionieren weiter. Eine reine Prüfung einer neu eingeführten Konstante genügt nicht. Quelle, sinnvolle Regression und zugehöriger Dokumentationsabschnitt bilden eine Änderung.

## 2. Gemini: Messung und Verfügbarkeit auseinanderhalten

Lesen erzeugt keine Kontingentdatei und erfindet keinen Anfangsverbrauch. Server erreichbar bedeutet nicht freie Modellquote. Fehlende, ungültige oder veraltete Messung wird `unbekannt`; alte Messung bleibt mit Datum und Warnung erkennbar. Echte gemeldete 0 Prozent bleiben von unbekannt unterscheidbar. Ein belegtes Limit darf durch einen Neustart nicht auf verfügbar zurückfallen.

Zentrale bereinigte Messdaten werden im Snapshot aufbereitet; die GUI liest keine zweite Rohdatenquelle und meldet bei Ausnahme kein `OK`. Anzeige umfasst Quelle, Modell oder nachgewiesenen Quotenpool, gemessenen Verbrauch/Rest, Reset und Messzeit. Die bestehenden 5h-/Wochenfenster dürfen einer Gemini-Quelle nicht ohne deren tatsächlichen Vertrag unterstellt werden. Manuell eingetragene Sperren sind als manuell markiert und von automatisch gemessenen Werten getrennt.

Vor Umsetzung: technische Messquelle/Hook bestimmen, ihre bereinigten Statusfelder und Zeit-/Reset-Semantik belegen. Sensible Originaldaten und Zugangsdaten prüft ausschließlich Hermes. Ohne belegte Live-Quelle wird ehrlicher unbekannter Stand ausgeliefert; eine fehlende Messintegration bleibt ausdrücklich offen.

Abnahme mit synthetischen Daten: fehlende/defekte/zu alte Datei, echter Nullwert, 100 Prozent bis zukünftigem Reset, modellbezogene statt globale Sperre, Neustart, Lesefehler und Isolation von Claude/Codex. Lesevorgänge erzeugen oder verändern keine Dateien. Unbekannt erlaubt keine automatische Einsatzentscheidung. Ein manueller Nutzerhinweis „erschöpft“ ist keine gemessene Prozentzahl.

## 3. Foundry über Hermes

Foundry ist ein eigener Abrechnungs- und Kapazitätspfad hinter Hermes, kein neues Abo und kein zusätzlicher Master allein durch den Adapter. Bestehende native Abo-Aufrufe werden nicht still auf bezahlte APIs umgeleitet. Der Nutzerauftrag erlaubt die Vorbereitung und einen begrenzten technischen Testbetrieb; er bedeutet nicht, das gesamte Guthaben zu verbrauchen.

Auswahl benötigt Werkzeug, Modell und Ausführungsweg. Deploymentkennung und Modellkennung getrennt speichern; nur tatsächlich verifizierte Deployments anbieten, keine Modellnamen aus dem Bild als bewiesene API-Berechtigung behandeln. Zuerst vorhandenen Hermes-Adapter und dessen technischen Konfigurationsvertrag untersuchen. Codex liest keine Schlüsseldateien, Originalbilder oder private Sitzungskonfiguration; Hermes liefert bereinigte Modell-/Quotenmetadaten und prüft Zugang und Datenschutzanforderungen.

Designvorschlag: vorzugsweise begrenzte Worker- und Reviewer-Aufträge über Foundry; bestehende Master bleiben wie gewählt. Werkzeug und Modellfamilie sind unterschiedliche Eigenschaften: Hermes mit einem GPT-Modell ist bei unabhängiger Prüfung weiterhin dieselbe Modellfamilie wie Codex/GPT. Auswahlregeln nach vorhandener Rollenmatrix einhalten und neue Modelle ausdrücklich zuordnen, keine stille Modellwahl.

Pro Quotenpool: bestätigte TPM, RPM, Kontext-/Ausgabelimit, Messzeit und Quelle. Die vom Nutzer genannte Spanne 200000–250000 TPM ist zunächst eine Nutzerangabe, kein automatischer paralleler Startwert. TPM sind Durchsatz, kein Geldbudget. Vor automatischer Einplanung müssen Modell-/Deployment- und Poolzuordnung bekannt sein. Warteschlange reserviert erwarteten Input einschließlich Verlauf und maximale Ausgabe, begrenzt Parallelität und beachtet Retry-After bei 429. Keine sofortigen unbegrenzten Wiederholungen und keine Mehrfachausführung eines unklar abgeschlossenen schreibenden Auftrags.

Budget: 170 EUR als Nutzerrahmen, nicht als verifizierter Restbetrag. Vor Teststart vorhandenen Verbrauch, Preisbasis, Währung und tatsächlichen Ablaufzeitpunkt prüfen. Ablauf am 25.11.2026 ist als Datum bekannt; genaue Uhrzeit und Zeitzone nicht raten. Anzeige unterscheidet gemeldete Kosten, Schätzung, offene Reservierungen und unbekannte Fremdnutzung. Eine lokale Grenze gilt nur für über diesen Adapter gestartete Aufträge; kein Versprechen eines kontoweiten Azure-Kostenstopps. Preise nicht schätzen, fehlenden EUR-Wechselkurs nicht erfinden. Bei nicht belastbarer Kostenobergrenze keine automatische kostenpflichtige Planung.

Vor dem ersten Live-Test separat genaues kleines Testbudget, Modell und maximale Ausgabe festlegen. Technische synthetische Aufgaben verwenden. Ablauf/Budget/429/Netzausfall/ungültiges Deployment zunächst offline mit injiziertem Transport und Uhr testen. Ein echter erfolgreicher API-Aufruf belegt Erreichbarkeit dieses Modells, nicht die Qualität einer autonomen Übergabe oder die Verfügbarkeit anderer Modelle.

## Umsetzung und Auslieferung

Vor Codeänderungen: aktuellen Besitzer und Profil frisch lesen, Worker/Prüfer nach Matrix und verfügbarem Profil wählen, aktuellen technischen Plan unabhängig prüfen lassen, GitHub-Issue/Branch nach Workspace-Regeln verwenden. Der neue manuelle Auftrag wird nicht durch alte Auto-Kennungen ersetzt; eine fehlende automatische Versandfreigabe bleibt eine eigene Grenze. Dieser Entwurf ändert keine Besitzerdatei.

Je Schritt: sinnvoller Regressionstest, gezielter Lauf, vollständiger Projekt-Prüfbefehl, unabhängige Ergebnisprüfung und gemeinsame codegenaue Dokumentation. Prüfläufe über den vorgesehenen Tester. Keine Selbstfreigabe des Ausführers. Keine fremden Änderungen stagen; keine manuelle EXE ausliefern, wenn eine Projekt-Release-Pipeline existiert. Kein erfolgreicher Build oder Live-Test wird in diesem Entwurf behauptet.

## Offene Entscheidungen und Belege

- Vorhandener Hermes-Foundry-Adapter und bereinigte Deploymentliste; technische Quelle der TPM/RPM je Pool.
- Bereinigte Gemini-Live-Messquelle, echte Fenster und Reset-Semantik.
- Tatsächlicher Rest des genannten Guthabens, Ablaufzeitpunkt, Preis-/Währungsdaten und kleines Start-Testbudget.
- Vor Umsetzung des ersten Schritts Rückmeldung zum Entwurf gemäß Regel „pro Antwort eine Änderung“.

Primärquelle zu Foundry-Quoten: https://learn.microsoft.com/en-us/azure/foundry/foundry-models/quotas-limits?view=foundry (abgerufen 04.11.2026). Technische Quoten hängen vom Modell, Bereitstellungstyp und regionalen Kontingentpool ab; keine individuellen Portalwerte aus dieser Dokumentation ableiten.

## Ergänzung: benannte Agentenrouten und Mixture of Agents

Neuer Nutzerhinweis vom 04.11.: Hermes-Einstellungen zu Fallback-Modellen, Subagenten-Routing und Mixture of Agents sollen als Vorbild dienen. Dies ergänzt das Design; keine Installation oder aktive Hermes-Einstellung wurde vorgenommen.

### Drei getrennte Funktionen

- Ersatzroute: Nur bei einem definierten Ausfall, nicht als zusätzliche Stimme. Reihenfolge und zulässige Fehlergründe explizit; Berechtigungsfehler nicht durch einen anderen Anbieter umgehen. Mehrdeutig abgeschlossene Werkzeugaktionen nicht erneut ausführen. Keine stille Kosten- oder Datenschutzänderung. Native Codex-Code-Worker behalten das Verbot eines bezahlten API-Fallbacks.
- Subagenten: Getrennte Aufträge mit eigenem Kontext, Ergebnis und Prüfkriterium. Für Umsetzen, Tests und unabhängige Prüfung; bestehende Rollenmatrix gilt weiter. Gemeinsamer Arbeitsbaum ist keine Schreibisolation. Schreibende Aufträge brauchen getrennte Arbeitsbereiche oder ausdrücklich überschneidungsfreie Dateiumfänge.
- Mixture of Agents (MoA): Mehrere Referenzmodelle beraten, der Aggregator ist das handelnde Modell und führt die Werkzeugschleife aus. Dessen Anbieter trägt die Kosten seiner Schleife, hinzu kommen Referenzaufrufe. Vorgesehen ist explizit `fanout: user_turn`, keine Beratung bei jedem Werkzeugschritt. Anfangs ein Referenzmodell. Referenzhinweise sind keine unabhängige Ergebnisfreigabe: Sie erhalten nicht automatisch vollständige Toolbelege. Kein rekursives MoA. Die installierte Version und die tatsächliche Voreinstellung sind vor Aktivierung zu prüfen.

### Vorgeschlagene Arbeitsweisen

| Vorlage | Verhalten | Startgrenzen als Designvorschlag |
|---|---|---|
| Sparsam | Ein günstiger qualifizierter Ausführer, separater Reviewer nach Matrix | Kein MoA; insgesamt höchstens zwei gleichzeitige Modellaufrufe |
| Standardentwicklung | Plan, abgegrenzte Umsetzung, gezielte Tests, frische unabhängige Prüfung | Anfangs höchstens zwei gleichzeitig laufende Aufrufe; Reviewer wartet auf fertigen Quellstand |
| Architekturrat | Ein handelnder Planer plus eine beratende andere Modellfamilie für eine schwierige Entscheidung; danach normale Umsetzung und Ergebnisprüfung | MoA nur ausdrücklich für die gewählte Aufgabe; Referenz und Aggregator teilen das Gesamtbudget |

Die Begrenzung zählt Hauptagenten, Kinder, Hilfsmodelle und MoA-Referenzen gemeinsam, soweit der eigene Adapter sie steuert. Ein Limit nur für Subagenten genügt nicht. Andere Hermes-Prozesse sind ohne zentrale Reservierung nicht mitbegrenzt; diese Grenze muss sichtbar bleiben. Runde, Laufzeit, maximale Ausgabe und Kosten sind getrennte Grenzen. Die im Nutzerbild sichtbaren 250 Runden und zehn parallelen Subagenten werden nicht ungeprüft als Startprofil übernommen. Konkrete Runden-/Zeitwerte folgen dem begrenzten Aufgabentyp und dem verifizierten Hermes-Konfigurationsvertrag, keine erfundenen Schlüssel.

### Rollen und Auswahlvorschläge

Benannte Routen mit knappen Aufgabenbeschreibungen: `implementierer` für Codeänderungen, `tester` für reproduzierbare Prüfläufe, `reviewer` für unabhängige technische Prüfung, `architektur` für begründete Entwurfsentscheidungen. Modell-/Deploymentkennung, Anbieter, Modellfamilie, Fähigkeiten, Kostenpfad und Grenzen sind explizite Metadaten; Titel allein beweisen keine Eignung. Zunächst Modellrouten; eigene Profilrouten nur, wenn tatsächlich andere Werkzeuge oder getrennte Berechtigungen gebraucht werden.

Hermes darf aus diesen freigegebenen Routen anhand des Auftrags einen begründeten Vorschlag machen. Ein Projekt- oder Agentenname allein aktiviert keine Berechtigung, erzeugt keine neue Route und schreibt keine Konfiguration um. Vorgeschlagen, gespeichert, tatsächlich gestartet und bestätigt sind unterschiedliche UI-Zustände. Werkzeugnamen oder Routenwechsel beweisen keine andere Modellfamilie.

Nach aktueller offizieller Dokumentation erfordern Modell- und Profilrouten das Plugin Advanced Delegation; sie sind alternative Modi, nicht zugleich aktiv. Versionskompatibilität vor einer Installation prüfen. Keine Installation als Nebenwirkung einer Auswahl im Master-Schalter.

### Zuständigkeit der Einstellungen

Designvorschlag: Master-Schalter verwaltet gewünschte Rollen-/Workflowvorlage je Thema; Hermes führt über seine unterstützten Konfigurationsschnittstellen aus. Nach Anwenden wird bereinigter Ist-Stand zurückgelesen. Fremde Änderungen in Hermes zeigen eine Abweichung, statt beim nächsten Refresh still überschrieben zu werden. Geheimnisse bleiben bei Hermes; der Master-Schalter speichert nur Referenzen und technische Metadaten. Neue Themen erhalten einen Vorschlag, bestehende werden nicht rückwirkend umgestellt.

Abnahme vor Aktivierung: ungültige/unbekannte Route, fehlendes Plugin, nicht unterstützte Version, unerreichbarer Anbieter, Quotenerschöpfung, Budgetreservierung über alle eigenen Aufrufarten, unterbrochener schreibender Auftrag und manuell geänderte Hermes-Konfiguration. MoA mit ausgefallenem Referenzmodell zeigt reduzierte Beratung; Aggregator-Ausfall gilt nicht als erfolgreicher Lauf. Produktive Aktivierung bleibt ein nachfolgender separat geprüfter Schritt.

Technische Primärquellen (04.11.2026):
- https://github.com/NousResearch/hermes-agent/blob/main/website/docs/user-guide/features/mixture-of-agents.md
- https://github.com/NousResearch/hermes-official-plugins/blob/main/advanced-delegation/README.md
- https://github.com/NousResearch/hermes-agent/blob/main/website/docs/user-guide/features/delegation.md
