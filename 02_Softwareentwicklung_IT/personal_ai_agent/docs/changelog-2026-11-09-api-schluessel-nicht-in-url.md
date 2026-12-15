# API-Schlüssel nicht mehr über die URL (09.11.2026)

## Was sich ändert

`require_api_key` in `backend/app/router/auth.py` liest den Schlüssel nur noch aus dem Header `X-API-Key`.
Die Query-Parameter `key` und `token` werden nicht mehr ausgewertet. Das Sitzungs-Cookie bleibt unverändert.

## Warum

URLs landen im Browser-Verlauf und in Zugriffsprotokollen. Der Schlüssel gehört dort nicht hin.
Gefunden bei der Senior-Prüfung des Portfolios; die Änderung ist dort mit PR 16 schon gemergt. Ohne diese
Übernahme würde ein späterer Export sie wieder zurücksetzen.

## Wer betroffen ist

Niemand im Repo: Die Suche über Frontend, Backend und Android ergab keinen Aufrufer mit `?key=` oder `?token=`.
Browser-Oberfläche und WebSocket laufen über Header beziehungsweise Cookie.

## Prüfung

- Neu: `backend/tests/test_auth_kein_url_schluessel.py` (4 Fälle). Vor der Änderung 2 rot, danach 4 grün.
- Voller Lauf im eigenen Arbeitsbaum: 6532 grün, 4 übersprungen, 8 rot, alle 8 ohne Bezug zur Änderung.
  7 waren CRLF-Prüfungen des frischen Arbeitsbaums (nach Umstellung auf LF grün), 1 brauchte die Indexdatei aus
  dem Hauptbaum (mit leerer Attrappe über `ARCHIV_INDEX_PATH` grün).
