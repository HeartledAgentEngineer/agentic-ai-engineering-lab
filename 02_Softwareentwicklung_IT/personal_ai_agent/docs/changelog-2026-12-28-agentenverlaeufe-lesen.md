# Gespräche mit den Agentenprogrammen einsammeln, Schritt 1 (28.12.2026, Issue #653)

`tools/archiv/agentenverlaeufe_lesen.py` stellt am PC die Gespräche mit Claude Code, Codex und Antigravity zusammen.
Ins Archiv am Handy kommen sie damit noch nicht, das ist der nächste Schritt.

**Was übernommen wird**

- Je Sitzung: Programm, Projektname, Titel, Zeitpunkte, die Eingaben des Nutzers und jeweils die letzte Antwort darauf.
- Nicht übernommen: Werkzeugausgaben, Gedankengänge, Zwischenmeldungen, Systemtexte, Unteragenten und Prüfläufe.
- Eine noch laufende letzte Antwort wartet, bis die Sitzung zwölf Stunden ruht oder die nächste Eingabe folgt.
- Hermes bleibt außen vor, weil dort die persönlichen Themen liegen.

**Datenschutz**

- Die Verlaufsdateien werden nur gelesen. Kein Netz, kein Sprachmodell, Ausgabe nur Zahlen.
- Erkannte Zugangsdaten werden vor dem Speichern ersetzt, im Zweifel zu viele (auch lange Prüfsummen).
- Das Paket liegt unter `~/agent_uebergabe`, nie in einem Git-Projekt. Ohne `--schreiben` entsteht keine Datei.

**Probelauf am echten Bestand:** 380 Sitzungen, 12.387 Nachrichten, 13,5 Millionen Zeichen aus 3,4 GB, Dauer rund eine
Minute. 189 mögliche Zugangsdaten wurden ersetzt.

**Bibliotheks-Check:** `detect-secrets` und `gitleaks` suchen Geheimnisse in Quelltext und melden Fundstellen. Gebraucht
wird das Ersetzen in Gesprächstexten, dafür reichen wenige feste Muster ohne neue Abhängigkeit.
