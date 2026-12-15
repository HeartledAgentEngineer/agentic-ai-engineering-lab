# Changelog 22.11.2026 – Kein Hermes erreichbar: Der Agent antwortet selbst

## Befund (Sebastian, Handy)
Sebastian fragte: „Erzähle mir über meine letzte Woche, also von letzten Montag bis heute …
verhaltenstherapeutisch.“ Statt einer Antwort kam:
„🧩 Hermes-Aufgabe erkannt — sie liegt bereit, aber gerade arbeitet niemand daran.“

## Ursache
- Die Frage enthält kein Aufgaben-Stichwort. `ist_auftrag`, Fähigkeits-Grenze und
  `_wirkt_wie_aufgabe` schlagen nicht an (lokal nachgeprüft).
- Im normalen Chat erscheint bei erkannten Aufgaben die A/B-Wahl, nie diese Meldung. Die
  Meldung kommt nur aus dem Programmier-Chat (`conv_code`) oder nach einem Umlenk-Knopf.
- Sebastian war unbemerkt im Programmier-Chat (über OrbitDesk aktiviert). Dort geht **jede**
  Nachricht an Hermes. Der PC-Hermes war nicht erreichbar (ConnectError), der Termux-Hermes
  ist nicht einsatzbereit. Also landete die Frage in der Warteliste und blieb unbeantwortet.

## Änderung (Sofortfix)
- `backend/app/router/chat.py`, Stream-Weg (`/api/chat/stream`): Ist kein Hermes erreichbar und
  ist **kein** ausdrückliches Umlenk-Ziel gesetzt (`ziel` nicht `pc`/`handy`), wird der
  Warteliste-Zweig übersprungen. Die Nachricht läuft in die normale Agenten-Antwort.
- `backend/app/services/chat_routing.py`: `route_auftrag(..., agent_rueckfall=False)`. Mit
  `agent_rueckfall=True` und ohne Hermes legt die Weiche nichts ins Buch und gibt
  `{"art": "agent_rueckfall"}` zurück.
- `backend/app/router/chat.py`, Rückfall-Weg (`/api/chat`): ruft die Weiche mit
  `agent_rueckfall` (kein Umlenk-Ziel). Bei `agent_rueckfall` antwortet der Agent.
- Unverändert:
  - PC-Hermes erreichbar → er antwortet.
  - Lokaler Hermes verfügbar → er startet.
  - Ausdrückliches „An Hermes (PC/Handy)“ ohne Hermes → Warteliste mit ehrlicher Meldung wie bisher.

## Tests
- Neu: `backend/tests/test_chat_ohne_hermes_agent_antwortet.py` (4). Vor dem Fix waren 2 rot.
- Angepasst (setzen jetzt `ziel="handy"`, weil die Warteliste nur noch dann gilt):
  `test_chat_endpoint.py` (4 Tests) und `test_chat_stream_kein_hermes_klare_meldung.py`.
- Volltest: 6912 grün, 2 Prüfkreis-Zeittests unter Last rot, einzeln grün.
- Chat-Tests zusammen (`test_chat_ohne_hermes_agent_antwortet`, `test_chat_endpoint`,
  `test_chat_routing`, `test_chat_stream_kein_hermes_klare_meldung`, `test_route_ziel`): 22 grün.

## Offen (eigener Grill)
- Programmier-Chat ablösen: Delegation über OrbitDesk an den PC, Termux-Hermes später als Offline-Modus.
- „Live“ und „Auto“ zusammenführen; rufbarer Sprachassistent.
- Sichtbar machen, in welchem Chat man gerade ist.
