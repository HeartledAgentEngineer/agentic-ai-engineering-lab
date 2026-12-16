# Werkzeuge für den PC

Kleine Helfer für Sebastians Windows-PC. Sie gehören zu keinem Projekt.

## `wissen_db.py` — Lehren, Entscheidungen und Prüfurteile wiederfinden (16.12.2026)

Anlass: Unter `.hermes/plans/` und `.hermes/pruefkreis/` liegen Hunderte Markdown-Protokolle.
Wer eine frühere Lehre sucht, liest viel und verbraucht Kontext. `wissen_db.py` hält kurze
Einträge in einer lokalen SQLite-Datenbank mit Volltextsuche (FTS5). Ein Agent findet so mit
einem Befehl die drei passenden Zeilen. Der Skill `debrief` ist der Anlass, Einträge zu schreiben.

```powershell
python werkzeuge/wissen_db.py add --art lehre --thema portfolio-optimierung --projekt githooks --quelle "Lab #99" "Hook findet im Worktree kein venv"
python werkzeuge/wissen_db.py suche "worktree venv" --thema portfolio-optimierung --limit 5
python werkzeuge/wissen_db.py suche --art pruefung --json
```

- **Arten:** `lehre`, `entscheidung`, `pruefung`. Dazu kommen Thema (Pflicht), Projekt und Quelle
  (Commit, PR, Protokolldatei).
- **Suche:** Jedes Wort zählt als Wortanfang, und alle Wörter müssen vorkommen: `worktree`
  findet auch „Worktrees“. Groß- und Kleinschreibung sowie Umlaute sind egal (`pruftor` findet
  „Prüftor“). Die besten Treffer stehen oben. Ohne Suchtext erscheinen die neuesten Einträge.
- **Ort:** `.hermes/wissen.db` im Hauptordner, auch beim Aufruf aus einem Arbeitsbaum. Der Ordner
  ist gitignored. Einen anderen Ort setzt `--db` oder die Umgebungsvariable `WISSEN_DB`. Der
  WAL-Modus erlaubt mehreren Agenten gleichzeitig zu lesen und zu schreiben.
- **Datenschutz:** Vor dem Speichern prüft das Werkzeug jedes Feld wie die PII-Schranke im
  pre-commit-Hook: Benutzerpfade, fremde Mailadressen, Schlüssel, Mobilnummern und die lokale
  Namensliste. Bei einem Fund wird nichts gespeichert (Exit 1). Sensibles gehört zu Hermes.
- **Grenzen:** Einträge lassen sich nur anhängen, ein Lösch- oder Änderungsbefehl fehlt. Die
  vorhandenen Markdown-Protokolle übernimmt das Werkzeug nicht. Es nutzt nur die
  Python-Standardbibliothek.
- **Test:** `python -m pytest werkzeuge/tests/test_wissen_db.py -q` (6 Tests). In der CI laufen sie
  im Pflicht-Check `PII-Schranke ok` mit.

## `programme_aufraeumen.ps1` — Programme kontrolliert deinstallieren (08.10.2026)

Anlass: Laufwerk C: war voll (238 von 238 GB). Viele Programme sind installiert, die
nicht mehr gebraucht werden.

**Was es tut:** Ein Fenster listet alle deinstallierbaren Programme. Dazu gehören die
klassischen Programme aus der Registry und Store-Apps, auf Wunsch auch Windows-eigene
Store-Apps. Zu jedem Programm stehen Größe, Herausgeber, Datum und eine Empfehlung.

| Empfehlung | Bedeutung | Vorab geschützt? |
|---|---|---|
| Deine Liste | Hermes, Claude, Codex, Antigravity, DeepL, PowerShell, pCloud, Google Drive, OneDrive, Teams, Git, Python, Node.js, Android Studio, Edge, Comet, Bitwarden, VS Code, scrcpy, FFmpeg … | ja |
| Laufzeit/Treiber | Visual-C++-Pakete, .NET, WebView2, Treiber; davon hängen andere Programme ab | ja |
| Windows-App | Store-Apps von Microsoft | ja |
| Arbeit/Studium | Beckhoff/TwinCAT, Visual Studio, Office, SQL Server, TeXstudio, CEWE … | nein, du entscheidest |
| Du entscheidest | alles andere | nein |

**Was ist das? / Vorschlag (seit 08.10.2026, auf Wunsch Sebastian):** Für die Programme auf
diesem PC steht in der Tabelle `$Wissen` eine Klartext-Erklärung mit einem Vorschlag:

| Vorschlag | Bedeutung |
|---|---|
| Kann weg | sicher entbehrlich, z. B. Umzugshelfer, Windows-10-Upgrade-Werkzeug, altes Teams, Viewer, Werbe-Helfer; vorab angehakt und orange markiert |
| Behalten | vorab geschützt |
| Prüfen | du entscheidest; die Erklärung sagt, worauf es ankommt (Visual Studio, TwinCAT/Siemens, SQL Server, Office, Drucker …) |

Ein Klick auf eine Zeile zeigt unten die volle Erklärung. Wird ein Programm nicht erkannt, gilt
die Gruppe aus der ersten Tabelle.

**Nichts passiert unkontrolliert:**
1. Für die Deinstallation sind anfangs nur die Vorschläge „Kann weg" angehakt. Jeden Haken
   kannst du entfernen.
2. „Brauche ich" schützt ein Programm. Die Auswahl wird sofort gespeichert und beim nächsten
   Start wieder geladen. Ein geschütztes Programm lässt sich nicht zur Deinstallation auswählen.
3. „Ausgewählte deinstallieren …" zeigt die Liste noch einmal und fragt nach.
4. Danach startet je Programm dessen **eigenes** Deinstallationsprogramm, nacheinander und mit
   dessen Rückfragen. Store-Apps werden über `Remove-AppxPackage` entfernt.
5. Jede Deinstallation steht im Protokoll: Name, Version, Befehl, Exit-Code.

**Aufruf** (PowerShell **als Administrator**, im Repo-Stammordner — bei getrenntem Admin-Konto zuerst per `cd` in den Repo-Ordner wechseln):

```powershell
& ".\werkzeuge\programme_aufraeumen.ps1"
```

Nur anschauen, ohne Admin und ohne Fenster (im Repo-Stammordner):

```powershell
& ".\werkzeuge\programme_aufraeumen.ps1" -NurListe
```

**Ablage** (außerhalb des Repos): `%LOCALAPPDATA%\ProgrammAufraeumen\`
- `brauche_ich.json`: deine Schutzliste.
- `protokoll.csv`: alle Deinstallationen. Eine Deinstallation lässt sich nicht rückgängig
  machen. Das Protokoll zeigt, was neu zu installieren wäre.

**Prüfung:**
- PowerShell-Parser ohne Fehler.
- `-NurListe` auf dem PC am 08.10.2026 durchgelaufen. Die Empfehlungen wurden nach der
  ersten Liste korrigiert: TwinCAT-Git zählt nicht als „dein Git", Codex, Antigravity,
  scrcpy und FFmpeg sind geschützt.
- Die Datei ist UTF-8 **mit BOM** gespeichert, sonst zeigt Windows PowerShell 5.1 die
  Umlaute falsch.
- Achtung beim Bearbeiten: Die Zeichen „ “ ” gelten in PowerShell als Anführungszeichen. In
  "…"-Texten deshalb nur `'` verwenden.

---

## `system_aufraeumen_admin.ps1` — Windows-Reste entfernen (11.11.2026)

Anlass: Laufwerk C: war wieder fast voll (2,2 GB frei von 238 GB). Die Caches der
Programme (uv, npm, pip, Gradle, Android-SDK, Codex-Runtimes, Hermes-Cache) hat Hermes
direkt aufgeräumt; die Windows-eigenen Reste brauchen Administratorrechte und laufen
deshalb über dieses Skript.

**Trockenlauf — kein Administrator nötig** (im Repo-Stammordner), zeigt nur an, was ansteht:

```powershell
& ".\werkzeuge\system_aufraeumen_admin.ps1"
```

**Doppelklick-Variante:** `system_aufraeumen_admin.cmd` — startet das Skript mit
`-Ausfuehren`; das Skript holt sich die Administratorrechte selbst (UAC-Frage
bestätigen).

> **Lehre vom 11.11.2026:** Die Erhöhung darf **nicht** im `.cmd`-Starter stehen.
> Der Pfad enthält Leerzeichen (`workspace agentic engineering`), und
> `Start-Process -Verb RunAs -ArgumentList @(..., '%SKRIPT%', ...)` reicht ihn
> ungeschützt weiter — er zerfällt in Einzelargumente, das erhöhte Fenster
> schließt sich sofort. Richtig ist: Pfad in **einem** Argument-String in
> Anführungszeichen übergeben (`'-File "' + $pfad + '"'`), und zwar aus dem
> Skript heraus, das seinen eigenen Pfad kennt.

**Ausführen** (PowerShell als Administrator, im Repo-Stammordner — bei getrenntem Admin-Konto zuerst per `cd` in den Repo-Ordner wechseln):

```powershell
& ".\werkzeuge\system_aufraeumen_admin.ps1" -Ausfuehren
```

| Schalter | Wirkung | Rückweg |
|---|---|---|
| `-Ausfuehren` | Windows-Temp, Windows-Update-Cache, WinRE-/SysReset-Reste, Windows-Logs, Prefetch, Papierkorb, Liefer-Optimierung | keiner nötig — alles entsteht von selbst neu |
| `-MitDism` | WinSxS bereinigen (`/StartComponentCleanup`), dauert 10–30 Minuten | keiner nötig |
| `-DismResetBase` | zusätzlich `/ResetBase` — macht installierte Windows-Updates unwiderruflich | **kein Rückweg** |
| `-MitRuhezustand` | `powercfg /h off` → hiberfil.sys (6,8 GB) entfällt | `powercfg /h on` |

**Protokoll:** `%LOCALAPPDATA%\SystemAufraeumen\protokoll.csv` — Zeit, Aktion, frei
gewordene MB, Exit-Code. Der Ordner wird beim ersten Lauf angelegt.

**Prüfung:**
- PowerShell-Parser ohne Fehler (Windows PowerShell 5.1).
- Trockenlauf am 11.11.2026 durchgelaufen: Windows-Logs 0,57 GB, SysReset 0,07 GB;
  Windows-Temp und Prefetch zeigen ohne Administratorrechte 0,00 GB, weil Windows die
  Größenmessung sperrt — als Administrator stehen dort die echten Werte.
- Datei ist UTF-8 **mit BOM** gespeichert, sonst zeigt Windows PowerShell 5.1 die
  Umlaute falsch.
- Die Analyse, was der PC belegt und was in die Cloud kann, steht in
  `.hermes/berichte/2026-11-11_speicher-analyse.html` (nicht im Repo, `.hermes/` ist gesperrt).

---

## `pcloud_abgleich.ps1` — pCloud auf die Platte am Router spiegeln (11.11.2026)

Anlass: Die pCloud ist die einzige Quelle für die Foto-Historie (aufs Handy passen nur die
aktuellen Bilder). Eine absteckbare Platte am Router soll eine autarke zweite Kopie halten —
falls die Cloud ausfällt, ein Anbieter verschwindet oder man offline arbeiten muss.

**Was es tut:** `rclone sync pcloud: → N:\INTENSO\pcloud-mirror`. Gelöschte und geänderte
Dateien wandern nach `N:\INTENSO\_papierkorb\<Datum>` statt zu verschwinden. Vor jedem Lauf
prüft es rclone, die Platte und die pCloud. Protokoll:
`%LOCALAPPDATA%\PcloudAbgleich\abgleich.log`.

| Aufruf | Wirkung |
|---|---|
| `pcloud_abgleich.cmd -Trockenlauf` | zeigt nur, was übertragen würde |
| `pcloud_abgleich.cmd` | gleicht jetzt ab (erster Lauf: viele Stunden) |
| `pcloud_abgleich.cmd -AufgabeAnlegen` | richtet den Automatikbetrieb ein (täglich 03:00 **und** 5 Minuten nach jeder Anmeldung, verpasste Läufe werden nachgeholt) |
| `pcloud_abgleich.cmd -AufgabeEntfernen` | entfernt die Aufgabe wieder |
| `pcloud_abgleich.cmd -NurPruefen` | nur die drei Erreichbarkeitsprüfungen |
| `pcloud_fortschritt.cmd` | **Fortschrittsfenster** — zeigt laufend: erkannte Platte (`N:\INTENSO` oder `D:`–`G:`), Laufwerksbelegung/freien Platz, den aktuellen `rclone`-Fortschritt (inkl. Prozent und ETA aus dem Protokoll), Tempo (Dateien/Minute), letzten Bestand und ob `rclone` läuft (`-Einmal` für einen Einzelabruf). Strg+C beendet nur die Anzeige, der Abgleich läuft weiter. |

**Laufwerkssuche seit 25.11.2026:** Ohne Angabe sucht das Skript die Platte selbst —
zuerst `N:/INTENSO` (Router), dann `D:/`, `E:/`, `F:/`, `G:/` (direkt am PC). Erkannt wird
sie am Ordner `pcloud-mirror`. So läuft der Nachtbetrieb unabhängig davon, wo die Platte
gerade steckt. Ein festes Ziel — auch für den Erstlauf auf einer neuen Platte ohne
`pcloud-mirror` — geht weiterhin über `-Laufwerk "N:/INTENSO"` bzw. `-Laufwerk "D:/"`;
dann wird nur der Basisordner geprüft und `rclone` legt `pcloud-mirror` an.

**Vollständiger Spiegel seit 25.11.2026:** `pCloud Backup` (Sicherung des alten
Lenovo-Laptops) wird mitgespiegelt. Eine zwischenzeitliche Ausnahme wurde zurückgenommen —
die Platte hat genug Platz, und dieses Backup existiert sonst nirgends offline.

**Löschungen: Variante A (Sebastian, 23.11.2026).** `--backup-dir` — der Spiegel zeigt den
aktuellen Cloud-Stand, Gelöschtes bleibt im `_papierkorb/<Datum>` abrufbar. Nicht
Variante B („nur hinzufügen, nie löschen"): dort erzeugen Umbenennungen Doppelungen und
die Platte wächst unbegrenzt.

**Platte am 23.11.2026 von FAT32 auf NTFS formatiert.** Anlass: FAT32 lieferte unter Last
146 E/A-Fehler (Ereignis-ID 153) und fiel aus dem System. NTFS bringt ein Journal mit, ist
bei vielen kleinen Dateien messbar schneller (bis +40 % gegenüber FAT32) und wird von der
FRITZ!Box ebenfalls unterstützt. Zuordnungseinheit auf Standardgröße (4096 Bytes) lassen.
Vorher geprüft: 137.275 Dateien der Platte per SHA1-Inhaltsvergleich gegen die Cloud
abgeglichen; nur `Default.rdp` fehlte und wurde nachgeholt.

**Lange Läufe losgelöst starten (Lehre 25.11.2026):** Ein Abgleich, der als Kindprozess
einer Agenten-Sitzung läuft, wird mit dieser Sitzung beendet — am 24.11. brach der Erstlauf
um 23:12 ab, weil die Sitzung komprimiert wurde, und lag danach 12 Stunden still. Für Läufe
über Stunden deshalb den Lauf vom Chat lösen (Hermes: `persist_on_release`, oder das
`.cmd` in einem eigenen Terminal starten und dieses offen lassen).

**Tempo (gemessen 24./25.11.2026):** mit `--transfers 16 --checkers 16` rund **24.000 bis
76.000 Dateien pro Stunde** statt 17.000 mit `--transfers 4`. Der Erstspiegel über
1.158.658 Dateien und 450 GB lief in **16 Stunden 46 Minuten** durch (Code 0). Die Cloud ist
das Nadelöhr (10,5 MB/s Download gegen 84 MB/s USB-Schreiben); 450 GB wären lokal in
1,5 Stunden kopiert.

**Ergebnis Erstspiegel (26.11.2026):** `rclone check --size-only` gegen die Cloud:
**1.158.656 Dateien identisch, 2 Abweichungen** — beide in `docs/experimente/live_zahlen.html`
und `.json`, je 2 Byte, weil diese Dateien laufend neu erzeugt werden. Nachgezogen und
bestätigt.

**Voraussetzungen** (einmalig eingerichtet am 11.11.2026):
- rclone 1.76.0 per `winget install --id Rclone.Rclone`
- pCloud-Zugang in `%APPDATA%\rclone\rclone.conf` (OAuth über den Browser, Region
  `eapi.pcloud.com`). Widerruf jederzeit in pCloud unter Einstellungen → Sicherheit.
- Die Platte der FRITZ!Box ist nur unter `N:\INTENSO` beschreibbar — die übrigen Ordner im
  Wurzelverzeichnis sind die internen Beispieldateien der FritzBox, nicht die eigenen Daten.

**Gemessene Tempi (11.11.2026, 200 MB Testdatei):** pCloud lesen 10,5 MB/s, pCloud schreiben
2,7 MB/s, NAS schreiben 6,2 MB/s, NAS lesen 8,6 MB/s. Der erste Vollabgleich von ~434 GB
dauert damit größenordnungsmäßig 20 bis 40 Stunden; rclone setzt nach Abbruch fort.

**Prüfung:**
- PowerShell-Parser ohne Fehler (Windows PowerShell 5.1).
- `-NurPruefen` am 11.11.2026: „pCloud erreichbar. Used: 434.339 GiB".
- Schreibtest über rclone: `pcloud:RAG_Documents` (277 Dateien, 10,2 MiB) auf die Platte
  kopiert und mit `rclone size` gegengeprüft, danach wieder entfernt.
- Datei ist UTF-8 **mit BOM** gespeichert.

---

---

## Ausgelagert: `readfree/` und `shotreader/` — die zwei Vorlese-Werkzeuge (17.11.2026)

Die beiden Werkzeuge sind am 17.11.2026 nach `02_Softwareentwicklung_IT/` umgezogen —
dorthin gehören alle Software-Projekte. Ihre READMEs:
[readFREE](../02_Softwareentwicklung_IT/readfree/README.md) ·
[shotReader](../02_Softwareentwicklung_IT/shotreader/README.md).
