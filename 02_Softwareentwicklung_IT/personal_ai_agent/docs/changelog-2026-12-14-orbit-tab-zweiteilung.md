# 2026-12-14: Orbit-Leitwarte zweigeteilt — Dashboard und „Chat mit Orbi“ (OrbitDesk-PC-Synchronisation)

## Anlass (Sebastian, 14.12.2026, mit Screenshot der Leitwarte)
„bitte endlich anpassen: chat öffnen weg und hermes als werkzeug entfernen;
den Tab zweiteilen: Dashboard OrbitDesk und Chat mit Orbi (OrbitDesk-PC-Synchronisation).“

## Änderung
- **Programmier-Chat-Knopf entfernt:** Der Block „</> Programmier-Chat öffnen“
  (`#codechat-btn`) ist aus der Leitwarte raus. Der Umschalter Haupt-Chat ⇄
  Coding-Chat (`conv_code`) ist damit von der Oberfläche verschwunden; ein noch
  gespeicherter `conv_code`-Zustand wird beim Laden auf `conv_main` gestellt
  (sonst liefen Nachrichten still in den Coding-Chat). Die Coding-Chat-Logik
  selbst bleibt im Code (nicht gelöscht), nur der Einstieg ist weg.
- **Hermes-Werkzeug-Knopf entfernt:** Der `#loop-btn` („Hermes“-Wahl in der
  Werkzeugleiste, Hermes-Modus ein/aus) ist entfernt. `loopAktiv` startet
  dadurch immer aus; ein alter gespeicherter Zustand (`hermes_loop_aktiv`)
  wird aufgeräumt, damit der Chat nicht unsichtbar über die PC-Session läuft.
  Der Listener ist null-sicher (App läuft ohne den Knopf).
- **Tab zweigeteilt:** Die Leitwarte hat jetzt zwei Bereiche mit Untertabs:
  - **📊 Dashboard** (OrbitDesk): bestehende Status-Karte, unverändert.
  - **💬 Chat mit Orbi** (OrbitDesk-PC-Synchronisation): schlichte Verlaufs-
    ansicht des Orbi-Chats (`conv_main`, die letzten 30 Nachrichten, nur Text)
    mit Eingabe + Senden. Gesendet wird über den **Haupt-Chat-Weg**
    (`sendMessage`) — derselbe Verlauf wie der Chat-Reiter, deshalb erscheint
    hier Geschriebenes auch dort (und umgekehrt). Bewusst ohne Bilder/Quiz-
    Karten und ohne `innerHTML` (Projektregel).
- Cache: `app.js?v=20261214C`.

## Verifikation
- `frontend/tests/test_tab_leiste.js`: die alte Erwartung „Programmier-Chat-
  Knopf liegt in der Leitwarte“ ersetzt durch: beide Knöpfe entfernt; Orbit
  zweigeteilt (Untertabs, Chat-Bereich mit Verlauf/Eingabe/Senden); Chat
  sendet über den Haupt-Chat-Weg. Datei komplett grün.
- `tests/test_frontend_node.py` (alle Node-Prüfungen): siehe PR-Beleg.
- `node --check frontend/app.js` und `test_tab_leiste.js`: Syntax ok.

## Grenze / Abnahme
Am Gerät: App neu starten (Cache `20261214C`), Leitwarte öffnen, „Chat mit
Orbi“ antippen und eine Nachricht senden — sie muss auch im Chat-Reiter
erscheinen. Bis dahin offen. (Der frühere „Programmier-Chat“ bleibt als
Rückweg erhalten: Funktion im Code, nur der Knopf ist entfernt.)
