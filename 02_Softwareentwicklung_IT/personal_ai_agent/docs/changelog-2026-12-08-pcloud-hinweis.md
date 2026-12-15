# Abgelaufener pCloud-Zugang als Hinweis (#287) — 08.12.2026

## Befund
Am 07.12.2026 fehlten in der ganzen App die Vorschaubilder aus pCloud. Eine Probe am PC zeigte: `userinfo` und `listfolder` antworten mit `result 2000 "Log in failed."`. Der gespeicherte Schlüssel war widerrufen. pCloud-Schlüssel laufen nicht ab, werden aber durch Abmelden, Passwortänderung oder das Beenden von Sitzungen ungültig. Der Code des Bildwegs war seit dem 20.11. unverändert. Die App zeigte nur „Vorschau nicht verfügbar“ bzw. leere Kästen, ohne Grund.

## Änderung
- **Dienst** (`app/services/pcloud_service.py`): neue Ausnahme `PCloudAnmeldungUngueltig`, Unterklasse von `PCloudFehler`. Sie entsteht bei den Codes 1000, 2000 und 2094, in `_api`, im JSON-Fehlerweg und im Zeilenweg von `thumb`. Der Text nennt den Weg zur Erneuerung, nie den Token. Alle bisherigen `except PCloudFehler`-Stellen greifen unverändert.
- **Router** (`app/router/cloud.py`): Antwort 503 mit `detail = {"code": "pcloud_anmeldung_ungueltig", "text": …}`. Bewusst nicht 401, weil der API-Key-Schutz ohne Anmeldung selbst 401 vergibt.
- **Frontend** (`frontend/pcloud_hinweis.js`, neu, vor `app.js` geladen): eine Hülle um `window.fetch`. Die Vorschaubilder laden per fetch → Blob → ObjectURL, ein `<img>`-Fehler entsteht dabei nicht (Hinweis aus der Hermes-Prüfung, Runde 1). Scheitert ein `/api/`-Abruf mit Status ≥ 500, fragt das Modul höchstens alle 10 Minuten `/api/cloud/status`, über das aktuelle `window.fetch`, damit der API-Schlüssel aus `app.js` mitgeht. Bei passendem Code erscheint die schließbare Leiste `#pcloud-hinweis` (`role="alert"`, nur `createElement`/`textContent`). Zusätzlich gibt es einen `error`-Listener für Bilder mit `src` unter `/api/` (Vollansicht).
- **Auslieferung:** `pcloud_hinweis.js` steht in der Positivliste `app/sicherheit.py` `FRONTEND_DATEIEN` (sonst liefert der Server die Datei nicht aus).
- **Stil** `#pcloud-hinweis` (Glas, dezenter Bernstein-Akzent, Einblenden). Cache-Bump `style.css` und `pcloud_hinweis.js` auf `v=20261208A`.

## Nicht-Ziel
Den Schlüssel automatisch erneuern. Er stammt aus dem pCloud-Programm am PC: `tools/pcloud/pcloud_token_erneuern.py`, danach Übergabe aufs Handy (`termux/pcloud-schluessel-uebernehmen.sh`).

## Tests
- `backend/tests/test_pcloud_service.py`: Codes 1000/2000/2094 ergeben die Unterklasse, der Text enthält das Werkzeug und nicht den Token. 2005 bleibt allgemein. `thumb` über JSON und Zeile.
- `backend/tests/test_pcloud_router.py`: 503 mit Code bei `status`, `thumb` und `liste`, der allgemeine Fehler bleibt 502 mit Text.
- `frontend/tests/test_pcloud_hinweis.js`: Auslöser, Drosselung, Antworttext, Hülle mit Attrappen-fetch, Verdrahtung, kein innerHTML.
- `frontend/tests/test_alltag_morgen.js`: prüft den style-Bump jetzt als Mindeststand, damit spätere Bumps den Test nicht kippen.
- `frontend/tests/test_datenstand.js`: Die Regel „im Fluss, nicht über dem Chat“ prüft jetzt nur den `.datenstand`-Block. Vorher galt sie für das ganze CSS ab dort und fiel durch die bewusst feste Leiste `#pcloud-hinweis`.
