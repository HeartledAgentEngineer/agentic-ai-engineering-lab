# Angehörigen-Namen aus lokaler Namensdatei (Issue #220)

**Datum:** 01.12.2026 · **Branch:** `feat/personen-lokal-220`

## Warum

Echte Namen von Angehörigen standen bisher im versionierten Code (Prompt-Beispiele,
Fähigkeiten-Text, Zwillings-Erkennung, Trainings-Skript) und in Test- und
Doku-Dateien. Das öffentliche Repo soll keinen echten Namen tragen — außer
Sebastians eigenem (öffentlich, Portfolio).

## Was

Neu: `backend/app/services/personen.py` liest Namen über eine zentrale Schnittstelle.

| Funktion | Zweck |
|---|---|
| `namen()` | alle Namen als `{Schlüssel: Name}` |
| `name(schlüssel)` | ein Name (Rückfall: Beispiel, dann Schlüssel) |
| `beispiele()` | kommagetrennte Zwischen-Gruppe für Prompt-Texte |
| `alle()` | alle Namen in Schlüssel-Reihenfolge |
| `ersetze(text)` | ersetzt `{{oma}}`, `{{zwillingsbruder}}` usw. |
| `quelle()` | Pfad der gelesenen Datei |

Quellen (in dieser Reihenfolge):

1. `PERSONEN_DATEI` (Umgebungsvariable) — Tests,
2. `backend/personen.local.json` — nicht versioniert,
3. `backend/personen.example.json` — synthetische Beispielnamen + Log-Hinweis.

Schlüssel: `zwillingsbruder`, `vater`, `oma`, `bruder`, `bekannter`, `person`.

### Betroffene Stellen

- `backend/app/services/llm_service.py`: `load_system_prompt()` ersetzt Platzhalter;
  die Beispiel-Prompts für das Gesichter-Anlernen und die Datei-Such-Absicht
  nutzen `{{...}}` + `personen.ersetze`.
- `backend/app/services/faehigkeiten.py`: Fähigkeiten-Block rendert Platzhalter.
- `backend/app/services/werkzeuge.py`: Schema-Beschreibung nennt die Beispielnamen
  aus `personen.beispiele()`.
- `backend/app/services/erzaehl_service.py`: Prompt-Regel 4 nutzt `{{vater}}`;
  die Papa-Erkennung vergleicht gegen `personen.name("vater")`.
- `backend/app/services/geschichte_erzaehlen_ki.py`: Fotografen-Heuristik nutzt
  `personen.name("vater")`.
- `backend/app/services/lebensabschnitte_service.py`: Zwillings-Trennung nutzt
  `personen.name("zwillingsbruder")` (Variablen `jul_t`/`sim_jul` → `zwill_t`/`sim_zwill`).
- `backend/system_prompt.md`: Platzhalter statt Klarnamen.
- `backend/trainiere_gesichter.py`: Namen aus `personen`.

### Tests und Doku

- `backend/tests/conftest.py`: setzt `PERSONEN_DATEI` auf die Beispieldatei —
  Tests laufen immer mit synthetischen Namen, egal ob lokal eine echte
  `personen.local.json` liegt.
- `backend/tests/test_personen_lokal.py` (neu): belegt Vorrang der lokalen Datei,
  Beispielnamen-Rückfall (mit Loghinweis) und beide Wege über den gerenderten
  System-Prompt.
- Test- und Doku-Dateien: echte Angehörigen-Namen durch sechs konsistente
  Beispielnamen ersetzt (Kategorie „Vorname → Beispielvorname", je Person
  durchgängig gleich). Die konkrete Zuordnung steht bewusst **nicht** hier,
  sondern nur im Commit-Diff — sonst trüge dieses versionierte Dokument die
  echten Namen wieder ein.
- `.gitignore`: `personen.local.json`.
- `README.md`: Abschnitt zur lokalen Namensdatei.

## Verhalten

Unverändert. Mit vorhandener lokaler Datei kennt der Agent dieselben Personen wie
zuvor; nur die Herkunft der Namen hat sich geändert.

## Runde 2 (Prüfbefunde)

Die Ergebnisprüfung (Runde 1) fand sieben Punkte; sie sind eingearbeitet:

- **Puffern (B1/B4):** `personen.py` merkt sich gelesene Namen je Pfad und
  Änderungszeit (`st_mtime_ns`). Eine unveränderte Datei wird nicht erneut
  gelesen, eine geänderte schon. Fällt das Modul auf die Beispieldatei zurück
  (kein `PERSONEN_DATEI`, keine `STANDARD_PFAD`-Datei), schreibt es **einmal je
  Prozess und Pfad** eine Warnung ins Log. Neu: `zuruecksetzen()` leert Puffer
  und Warnungsgedächtnis (für Tests).
- **Nur bekannte Schlüssel (B2):** `_lesen()` übernimmt ausschließlich Schlüssel
  aus `SCHLUESSEL`; `_hinweis` und andere Zusatzfelder fallen weg.
- **Zusammenführen (B3):** `namen()` liefert die Beispielnamen, überlagert von
  den lokalen (lokal hat Vorrang). Fehlende Schlüssel nennt das Log **ohne
  Namen** einmal.
- **Prompt-Reihenfolge (B5):** In `llm_service.load_system_prompt()` läuft
  `personen.ersetze()` erst nach dem Anhängen des persönlichen Prompts und vor
  dem Fähigkeiten-Block — Platzhalter im persönlichen Prompt werden also gefüllt.
- **Rechnerunabhängige Tests (B6/B7):** Ein Test löscht `PERSONEN_DATEI` und
  setzt `personen.STANDARD_PFAD` auf einen nicht vorhandenen Pfad (Beispielnamen
  + genau ein Log-Hinweis). Die Prompt-Tests biegen
  `settings.system_prompt_local_file` per `monkeypatch` auf einen nicht
  vorhandenen Pfad um, damit kein echter persönlicher Prompt mitgelesen wird.
- **Zusatztests:** `_hinweis` fehlt in `namen()`; eine Datei mit einem Schlüssel
  ergänzt die übrigen aus den Beispielnamen; eine Änderung auf der Platte wird
  neu gelesen; eine `autouse`-Fixture ruft `personen.zuruecksetzen()` vor jedem Test.
- **Frontend-Testdaten (B8/B9):** Die in Runde 1 gewählten Ersatznamen hatten
  andere Anfangsbuchstaben als die ersetzten Namen, wodurch alphabetische
  Reihenfolge und Sprungmarken in den JS-Tests nicht mehr stimmten. Sie sind
  jetzt auf Namen mit gleichem Anfangsbuchstaben (A/D/J) gezogen; die Prüfungen
  selbst blieben unverändert. Ergänzend sind zwei übersehene Test-Fixtures und
  ein Doku-Zitat mit einem echten Vornamen neutralisiert (PII-Scan wieder 0).

## Runde 3 (Prüfbefunde R2-1 · R2-5)

Die Ergebnisprüfung der Runde 2 (Codex) fand fünf Punkte; sie sind eingearbeitet.

- **Pufferkriterium (R2-1):** `personen.py` erkennt eine Änderung jetzt an
  **Änderungszeit und Größe** (`st_mtime_ns`, `st_size`) statt nur an der Zeit.
  Fehlt die Datei beim Lesen, wird ihr Puffereintrag entfernt — ein späteres
  Wiederanlegen kann so keinen alten Inhalt wiederbeleben. Zwei Tests belegen
  gleiche Zeit/andere Größe und Löschen-mit-Neuanlegen.
- **Warnungen je Art (R2-3):** Das Warnungsgedächtnis ist jetzt ein Paar
  `(Pfad, Meldungsart)` mit den Arten `rueckfall`, `fehlende_schluessel` und
  `unlesbar`; eine frühe Rückfall-Warnung unterdrückt einen späteren Hinweis auf
  fehlende Schlüssel (oder eine unlesbare Datei) nicht mehr. Ein Test belegt:
  erst fehlt die Datei, dann wird sie unvollständig angelegt — beide Hinweise
  kommen, jeder genau einmal.
- **Nebenläufigkeit (R2-2):** Prüfen und Merken in `_warnung_einmal()` laufen
  unter einem Modul-`threading.Lock`.
- **Platzhalter im persönlichen Prompt (R2-4):** Ein Test legt eine temporäre
  persönliche Prompt-Datei mit `{{oma}}` an, biegt
  `settings.system_prompt_local_file` darauf um und belegt, dass
  `load_system_prompt()` den lokalen Namen einsetzt (kein `{{` mehr bleibt).
- **Rechnerunabhängige Testsitzung (R2-5):** `backend/tests/conftest.py` setzt
  `PERSONEN_DATEI` bereits **ganz oben, vor jedem Import aus `app`**, auf die
  Beispieldatei; damit tragen auch beim Import gebildete Konstanten
  (z. B. `GESCHICHTE_SYSTEM_PROMPT`, Werkzeug-Schema) nur Beispielnamen. Zwei
  Tests in `test_personen_lokal.py` prüfen, dass `PERSONEN_DATEI` auf die
  Beispieldatei zeigt und `erzaehl_service.GESCHICHTE_SYSTEM_PROMPT` keinen der
  lokalen Testnamen enthält.

## Runde 4 (Prüfbefunde R3-1, R3-2)

Die Ergebnisprüfung der Runde 3 (Codex) fand zwei Punkte; sie sind eingearbeitet.

- **Pufferkriterium um Dateikennung erweitert (R3-1):** Der Puffer erkennt eine
  Änderung jetzt an vier Merkmalen — Änderungszeit (`st_mtime_ns`), Größe
  (`st_size`), Dateikennung (`st_ino`) und Gerät (`st_dev`); die neue Hilfsfunktion
  `_merkmale()` bildet sie (`personen.py`). Zuvor konnten ein Löschen und
  Neuanlegen mit gleicher Zeit **und** Größe den alten Pufferinhalt wiederbeleben.
  Zusätzlich vergleicht `_lesen_gepuffert()` die Merkmale **vor und nach** dem
  `open`/`json.load`; gepuffert wird nur bei Gleichstand, sonst bleibt das Ergebnis
  ungepuffert — so laufen Inhalt und Merkmale nie auseinander, wenn die Datei
  zwischen Messung und Lesen wechselt. Ein neuer Test in `test_personen_lokal.py`
  legt eine Datei an, liest sie, löscht sie, legt sie mit anderem Inhalt gleicher
  Länge neu an, setzt `os.utime` auf dieselbe `mtime_ns` und erwartet die neuen
  Namen. Auf diesem System ist `st_ino` nie 0 (Windows füllt es seit Python 3.5 aus
  dem Dateiindex), deshalb unterscheidet die Kennung die neue Datei von der alten;
  der Test prüft das ausdrücklich.
- **`zuruecksetzen()` unter Sperre (R3-2):** `personen.zuruecksetzen()` leert
  Puffer und Warnungsgedächtnis jetzt unter dem Modul-`threading.Lock` `_sperre`,
  damit kein gleichzeitiger Aufruf während des Leerens etwas merkt. Ein Test
  ersetzt die Sperre durch einen Spion, der das Betreten zählt, und belegt so
  Wirkung **und** Sperrennutzung.

## Runde 5 (Prüfbefund R3-2 Rest)

Die Ergebnisprüfung der Runde 4 (Codex) fand einen Rest von R3-2; er ist
eingearbeitet.

- **Generationszähler gegen das Wiederfüllen des Puffers (R3-2 Rest):** Neu in
  `personen.py` ist der Modulzähler `_generation`. `zuruecksetzen()` erhöht ihn
  **unter `_sperre`**, zusammen mit dem Leeren von `_puffer` und `_gemeldet`.
- **Puffer nur unter der Sperre:** `_lesen_gepuffert()` greift jetzt nur noch
  unter `_sperre` auf `_puffer` zu (lesen, schreiben, entfernen). Vor dem Lesen
  merkt es sich unter der Sperre die aktuelle Generation; nach dem Lesen
  schreibt es nur in den Puffer, wenn die Generation unverändert ist **und** die
  Merkmale vor und nach dem Lesen gleich sind. Hat sich die Generation geändert
  (also lief `zuruecksetzen()` während des Lesens), gibt es die gelesenen Daten
  zurück, ohne den Puffer zu füllen — der Puffer kann so nicht direkt nach dem
  Leeren wieder befüllt werden.
- **Keine Verklemmung:** Die Sperre wird **nicht** um `_lesen()` gehalten.
  `_lesen()` ruft `_warnung_einmal()` auf, das dieselbe, nicht
  wiedereintrittsfähige Sperre nimmt; die Sperre wird also nur kurz für den
  Pufferzugriff genommen.
- **Neuer Paralleltest:** `test_zuruecksetzen_waehrend_lesen_fuellt_puffer_nicht`
  in `test_personen_lokal.py` ersetzt `personen._lesen` per `monkeypatch` durch
  eine Hülle, die per `threading.Event` den Lesebeginn meldet, auf ein zweites
  `Event` wartet und erst danach das echte `_lesen` aufruft. Der Hauptthread
  wartet auf den Lesebeginn, ruft `zuruecksetzen()` auf und gibt dann frei.
  Danach enthält der Puffer keinen Eintrag für den Pfad. Alle Wartezeiten haben
  Zeitgrenzen. Der bisherige Sperr-Spion-Test bleibt.
