# OrbitDesk – Projekt-Goal vom 05.11.2026

OrbitDesk ist der bestätigte Anzeigename. Die Aufgaben P0–P5 und Kriterien M1–M13 aus [dem Gesamtüberblick](2026-11-04-master-schalter-gesamtueberblick-und-goal.md) bleiben Teil des Umfangs. Die folgenden Befunde ersetzen ältere Statusangaben.

## Kopierbarer Zieltext

> Oberste Freigaberegel für jeden Umsetzungsschritt: Eine andere Modellfamilie prüft den Plan vor der Umsetzung und das Ergebnis vor der Freigabe. Beim Plan zählt der Vergleich mit dem Planersteller, beim Ergebnis der Vergleich mit Planersteller und allen beteiligten Ausführern. Maßgeblich sind die belegten Modelle der tatsächlichen Läufe. Bei Limits und Ausfällen gilt dieselbe Regel. Fehlt eine belegte unabhängige Prüfung, bleibt die Freigabe offen.
>
> Entwickle den bisherigen Master-Schalter als OrbitDesk zu einer verlässlichen Steuerzentrale für mehrere Coding-Projekte. Verwalte pro Projekt ein dauerhaftes, versioniertes Goal mit Abnahmekriterien, Entscheidungen, offenen Aufgaben und belegtem Fortschritt. Zeige gewünschte Rollen, tatsächliche Zuständigkeit, laufende Arbeit, Wartegründe und den nächsten Schritt.
>
> Halte den Workflow bei manuellen Wechseln, Limits, Ausfällen, Rückkehr eines Agenten und Neustarts stabil. Übertrage das vollständige Goal und seinen Fortschritt an den nächsten Agenten. Weise Zustellung und Übernahme getrennt nach. Verhindere doppelte Aufträge und setze am letzten bestätigten Stand fort. Unterstütze Codex, Hermes und Antigravity im Rahmen nachgewiesener Routen. Zeige die tatsächlich verwendeten Modelle und die Gründe für blockierte oder geänderte Routen.
>
> Verbinde den bestehenden Code-Chat des Personal AI Agent über MCP mit OrbitDesk. Nutze denselben Projektzustand für Textabfragen, Spracheingabe und gesprochene Antworten. Ermögliche bestätigte Goal- und Auftragsänderungen im Personal AI Agent und im OrbitDesk-Frontend. Zeige Foundry- und OpenRouter-Kosten pro tatsächlichem Modell, Auftrag und Projekt mit Preisquelle, Schätzstatus und wirksamen Budgetgrenzen.
>
> Erfülle P0–P5 und M1–M13 des Gesamtüberblicks sowie die Abnahme in docs/superpowers/specs/2026-11-05-orbitdesk-goal.md. Belege den Ablauf mit echten, reproduzierbaren Durchläufen und unabhängiger Ergebnisprüfung.

## Aktueller Stand

- Übersicht, Themenmatrix, Kontingentanzeige, Wechselassistent und Windows-Einstiegspunkte sind im gemeinsamen Quellstand vorhanden. Version 0.5.1. Der Fenstertitel lautet noch „Master-Schalter – Übersicht“. Der dunkle Tabellenhintergrund liegt als lokale Änderung vor.
- Der Hermes-Arbeitszweig hermes/orbitdesk-mcp-p1a enthält lokal Server und Test. Der isolierte Protokolltest am 05.11. bestätigte initialize und tools/list. tools/call für status_summary antwortet mit -32601. Der fachliche Statusaufruf fehlt.
- Personal AI Agent enthält Spracherkennung, Browser-Sprachausgabe und einen PC-Hermes-Gateway-Client. Der kombinierte Chat-/MCP-/Sprachweg ist noch offen. Der vorhandene Antwort-Poller ruft erneut Chat-Inferenz auf. Für Auftragsstatus braucht es einen lesenden Statusweg.
- Foundry-Arbeit über Hermes, zurückgekehrte Antigravity-Zuständigkeiten und GPT-6.1 im Personal AI Agent sind vom Nutzer gemeldete Laufzeitstände. Exakte Modellkennungen und Zuständigkeiten je Projekt werden über bereinigte Ist-Daten belegt. Die vereinbarte Thinker-/Worker-/Reviewer-Besetzung ist der Ausgangspunkt für bewusst gewählte Änderungen.

## Kostensteuerung und Foundry-Verbrauch

Sebastian meldet am 06.11.2026 rund 150 Euro bereits verbraucht über Azure Foundry und einen anschließenden Wechsel auf DeepSeek V4.1 Flash. Die Modell- und Auftragsverteilung sowie der abgerechnete Betrag sind noch anhand der verfügbaren Abrechnungsdaten zu prüfen.

- OrbitDesk zeigt je Anbieter den Zeitraum, das verfügbare Budget, den nachgewiesenen Verbrauch und die verbleibende Summe. Für Foundry und OpenRouter sind Kontostand bzw. abgerechnete Kosten, lokale Schätzung und unbekannte Werte getrennt gekennzeichnet.
- Aufträge zeigen tatsächlich verwendeten Anbieter und Modell, Eingabe-, Ausgabe- und, soweit verfügbar, Cache-Tokens sowie Schätzung, Preisquelle und deren Stand. Projekte und Hilfs- oder Unteragenten sind zuordenbar, soweit verlässliche Daten vorliegen. Fehlende Zuordnung bleibt sichtbar.
- Vor einem kostenpflichtigen Start zeigt OrbitDesk den gewählten Kostenweg und prüft die konfigurierten Grenzen. Budgetreservierungen schützen parallele eigene Aufträge vor doppelter Vergabe. An einer erreichten Grenze wird kein weiterer eigener kostenpflichtiger Auftrag gestartet. Laufende Aufträge, Wartegrund und eine bestätigte Fortsetzung sind sichtbar.
- Die Übersicht ermöglicht konfigurierbare Warn- und Budgetgrenzen je Anbieter und Projekt sowie die Auswahl verfügbarer Modelle. Ein Modellwechsel und seine Auswirkung auf die voraussichtlichen Kosten werden vor Übernahme angezeigt. Unabhängige Plan- und Ergebnisprüfungen aus einer anderen Modellfamilie bleiben verpflichtend.
- Die Abnahme umfasst synthetisch einen bereits teilweise verbrauchten Foundry-Rahmen, gleichzeitige Aufträge, nachträgliche Abrechnungsdaten, unbekannte Preise, Datenverzug, abgelaufenes Budget und einen Modellwechsel. Sie zeigt außerdem, welche Kosten außerhalb der von OrbitDesk gesteuerten Aufträge entstehen können. Ein echter Abgleich benötigt gesondert belegte Abrechnungswerte.
## Lieferfolge

Grobe Schätzung in konzentrierten Arbeitstagen bei erreichbarem PC-Hermes-Zugang und verfügbarem Ausführer.

1. **Code-Chat-Pilot, etwa 1–3 Tage.** status_summary an bereinigten Projektstatus anbinden und im vorhandenen Code-Chat abfragen.
2. **Sprachabfragen, weitere etwa 1–3 Tage.** Bestehende Aufnahme und Sprachausgabe nutzen. Einen echten Handy-zu-PC-Durchlauf mit hörbarer Antwort prüfen.
3. **Bestätigte Steuerung.** Goal-Versionierung, sichere Übergabe, Wiederaufnahme, Budgets und Sprachaktionen in beiden Oberflächen abnehmen. Den Gesamtaufwand nach dem ersten echten Hand-off und der Routenprüfung neu schätzen.

## Abnahme

- Für 100 % der freigegebenen Umsetzungsschritte liegen Prüfbelege für Plan und Ergebnis vor. Die Belege nennen die tatsächlich eingesetzten Modelle und Modellfamilien, die Prüfroute, den geprüften Stand und das Urteil. Die Abnahmetests zeigen, dass gleiche Modellfamilie trotz Anbieterwechsel, eine unbelegte Modellfamilie und der Ausfall aller geeigneten Prüfer die Freigabe offen lassen. Eine Ersatzroute mit belegter anderer Modellfamilie kann die Prüfung erfolgreich abschließen.
- Zwei echte Codex→Hermes→Codex-Rundreisen gemäß M4 und ein nachgewiesener Wechsel zu oder von Antigravity. Je Übergabe stimmen Goal-Version, Kriterien, Entscheidungen, Fortschritt und offene Aufgaben überein. Empfang und Zuständigkeit sind belegt. Eine Wiederholung führt zu keiner doppelten Ausführung.
- Drei Testprojekte zeigen Sollrolle, Ist-Zuständigkeit, Auftrag, Wartegrund und nächsten Schritt. Lokale Zustandsänderungen erscheinen spätestens fünf Sekunden nach Eingang des Backend-Ereignisses. Nach Neustart bleibt der belegte Stand erhalten.
- Ein echter MCP-Statusaufruf liefert fachliche Daten an den bestehenden Code-Chat. Sechs Text-/Sprachszenarien gemäß M11 und ein tatsächlicher Handy-Durchlauf mit hörbarer Antwort bestehen. Das OrbitDesk-Frontend verwendet für Sprachaktionen denselben Backend-Vertrag.
- Kosten, Quoten und Aufrufgrenzen erfüllen M6, M8 und M12. Ein Statusabruf startet keine erneute Umsetzung. Budget- oder Quotenende wird als Wartezustand angezeigt.
- OrbitDesk ist der Anzeigename in App und Doku. Startbefehle, bestehende Projekte, Goals und MCP-Konfiguration bleiben nutzbar oder werden getestet migriert. Gesamtsuite, unabhängiges Review und Windows-Auslieferungsnachweis erfüllen M9.
