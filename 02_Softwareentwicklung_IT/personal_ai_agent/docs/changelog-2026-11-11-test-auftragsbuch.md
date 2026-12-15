# Changelog 11.11.2026: Auftragsbuch in Tests isoliert (Fehlerbehebung, nur Tests)

## Fehler
Bei der Testreihe für #63 (`pytest -n auto`) war ein Test rot, der nichts mit der Änderung zu tun hatte: `test_chat_endpoint.py::test_conv_code_mit_bild_delegiert_an_hermes_statt_vision`. Meldung:

`PermissionError: [WinError 5] Zugriff verweigert: '…\auftraege.json.tmp' -> '…\auftraege.json'`

Einzeln liefen alle Tests der Datei grün.

## Ursache
Chat-Tests mit Buch-Fallback legen über `auftrag_service.anlegen` einen Auftrag an. Der Dienst schreibt nach `settings.auftraege_datei`, und das ist die **echte** `personal_ai_agent/auftraege.json`. Daraus folgen zwei Probleme:

1. Unter `-n auto` schreiben mehrere Worker gleichzeitig in dieselbe Datei. Unter Windows bricht `os.replace` ab, wenn ein anderer Prozess die Datei gerade offen hat. Dadurch wird ein Test zufällig rot.
2. Läuft die Testreihe im Hauptordner, landen Testaufträge in der echten Auftragsdatei des Servers.

Belegt ist das so: Der rote Lauf des neuen Tests hat im Arbeitsbaum eine `auftraege.json` angelegt.

## Reparatur
Neue autouse-Vorrichtung `_auftragsbuch_nie_im_projekt` in `tests/conftest.py`. Sie lenkt `settings.auftraege_datei` und `auftrag_service._pfad` je Test in den eigenen `tmp_path` um. Das ist dasselbe Muster wie schon bei der Sitzungsablage und beim Manifest.

Tests, die `_pfad` selbst setzen (`test_verwaiste_auftraege.py`), überschreiben die Umlenkung wie bisher. Am App-Code ändert sich nichts.

## Prüfung
- `tests/test_auftragsbuch_isoliert.py`: 2 Tests, beide vor der Reparatur rot.
  - Der Pfad liegt im tmp-Ordner.
  - `anlegen` berührt die echte Datei nicht.
- Die ganze Testreihe ist mit `-n auto` gelaufen, siehe PR.

## Offen
Ob die echte `auftraege.json` im Hauptordner von früheren Testläufen Testaufträge enthält, ist nicht geprüft. Einträge wie „Testauftrag …“ oder „Baue einen /health-Endpoint …“ wären solche Reste.
