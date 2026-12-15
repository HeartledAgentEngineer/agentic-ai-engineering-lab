# Rollen, Prüfung und Datenschutz

Langfassung, wörtlich aus der früheren `AGENTS.md` übernommen (Stand 15.12.2026, vor dem Aufräumen). Die geltende
Kurzregel steht in `AGENTS.md`; bei Widerspruch gilt `AGENTS.md`. Datierte Anlässe sind Verlauf,
keine zusätzliche Regel.

Die Kaskaden-Matrix selbst steht nur in `AGENTS.md` (ein Test in OrbitDesk vergleicht sie dort).

- **Thinker denkt, Worker arbeiten:** Umsetzung läuft über Subagenten bzw. Ausführer mit dem
  günstigeren Worker-Modell, nicht auf der höchsten Stufe. Der Thinker plant und nimmt ab.
- **Oberstes Prüfgebot (Sebastian, 05.11.2026; gestuft 08.12.2026):** Gilt nach
  den drei Risikostufen unter `## Risikostufen & Anti-Overthinking`:
  Stufe 1 ohne Prüfkreis; Stufe 2 als höchstens 1-Runden-Blocker-Ergebnisprüfung
  am fertigen Code; Stufe 3 voll mit Plan- und Ergebnisprüfung. Wo eine
  Fremdprüfung stattfindet, erfolgt sie in einem frischen Kontext mit einem
  Modell aus einer anderen Familie als die Urheber des jeweiligen
  Prüfgegenstands (für die Ergebnisprüfung gegenüber Thinker und Ausführer) —
  in allen Kontingentlagen.
- Die Modellfamilie folgt dem tatsächlich verwendeten Modell. Ein anderer
  Anbieter, ein anderes Abo, ein anderer Agent oder ein neuer Kontext allein
  ändern sie nicht. Verfügbare freigegebene Routen über Abos und APIs prüfen.
  Fehlt eine belegte passende Modellfamilie, bleibt die Freigabe offen.
- **Kosten:** Im Prüfprotokoll stehen der tatsächliche Kostenweg und die
  bekannten Kosten der genutzten Route. Bei fehlenden Abrechnungsdaten werden
  die Kosten als unbekannt ausgewiesen.
- **Sensibel:** Ob etwas sensibel oder sicherheitskritisch ist, entscheidet der Thinker und
  schreibt die Einordnung in den Plan. Die Matrix gilt nur für Code; Sensibles siehe unten.
- **Keine stille Wahl** eines Modells außerhalb der Matrix.
- **Automatische Übergabe Claude → Codex: freigegeben (Sebastian 15.10.2026, v0.3.0).**
  Gilt nur für aktivierte Themen-Paare, nur bei frischer Messung an der Schwelle, ein Vorgang je
  Limitfenster; der Rückweg Codex → Claude bleibt manuell. Der abgebende Master hält die laufende
  Übergabe-Datei `.hermes/uebergabe/laufend/<thema>.md` technisch aktuell (Kopfzeile
  `Übergabebereit: ja|nein · <ISO-Zeit> · <HEAD-Kurzform>`) und prüft vor jedem neuen Schritt
  `<thema>.master`.
- **Prüfwerkzeuge und Ersatzrouten:** Vor jeder Freigabe die tatsächlich genutzte
  Modellfamilie aus dem Prüfbeleg abgleichen. Ein automatischer Fallback muss
  dieselbe Familienregel erfüllen. Ein Lauf mit unbekannter oder gleicher
  Modellfamilie gilt als technischer Hinweis und liefert keine Freigabe.

**Alles Sensible bleibt IMMER bei Hermes**, unabhängig davon, wer Master, Planer,
Ausführer oder Prüfer ist. Persönliche Texte, Lebenslaufdaten, Chats, Kontakte,
echte Kennungen, private Pfade, Zugangsschlüssel, Bildinhalte sowie persönliche
Beschreibungen und Vektoren verarbeitet ausschließlich Hermes über den vom Nutzer
freigegebenen Zugang mit Retention-Ausschluss. Codex und Claude Code bearbeiten
Code, Tests, technische Beschreibungen und Architektur. Eine Master- oder
Prüferrolle erteilt ihnen keine zusätzliche Berechtigung für sensible Inhalte.
Benötigte Datenprüfungen laufen bei Hermes; die technischen Agenten erhalten nur
bereinigte Anforderungen und Belege.
Gilt für die Entwicklungs-Agenten. Zur Laufzeit darf Sebastians Agent auf seinem
Gerät Inhalte über seinen ZDR-Zugang verarbeiten, soweit Sebastian das je Funktion
freigibt (bisher: Mail-Zusammenfassung, Bewerbungs-Einstufung).

**Freigabe und Gegenprüfung:** Umfang richtet sich nach den Risikostufen oben:
In **Stufe 1** kein Prüfkreis (direkt bauen & verifizieren). In **Stufe 2**
keine Plan-Prüfung bei normalen Features/Fixes; der Ausführer setzt in kleinen
Schritten um, danach höchstens **1** Blocker-Ergebnisprüfung am fertigen Code.
In **Stufe 3** erstellt der Master den Plan, der Prüfer gibt vor der Umsetzung
frei und prüft danach das Ergebnis anhand eigener Belege. Wo geprüft wird,
ersetzt Selbstprüfung die Gegenprüfung nicht; Freigabe, tatsächliches
Prüfmodell samt Modellfamilie und Route, geprüfter Stand sowie offene Blocker
werden lokal dokumentiert. Keine Antwort ist keine Freigabe. Veröffentlichung
und sensible Arbeit bleiben an die gesonderten Nutzergrenzen gebunden.
