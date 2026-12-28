# WhatsApp-Nachrichten im täglichen Lauf (28.12.2026, Issue #519)

Der Tagesimport (`tools/handy/tageslauf.py`) holt neue WhatsApp-Nachrichten aus der lokalen Sicherung ins Archiv.

- **Schalter** im Checks-Fenster unter „Tagesimport“, beide standardmäßig aus:
  - „Neue WhatsApp-Nachrichten täglich ins Archiv holen“ (`whatsapp_chats`) startet `whatsapp_importieren.py --schreiben`. Ohne Netz.
  - „Neue Nachrichten auch nach Bedeutung findbar machen“ (`whatsapp_vektoren`) startet danach `whatsapp_vektoren.py --schreiben`. Dabei gehen die neuen Texte mit Speicherausschluss an OpenRouter, Kostengrenze 25 US-Cent je Lauf.
- **Nachts ohne App:** `termux/tageslauf-nacht.sh` meldet beim Start einen wiederkehrenden Auftrag bei Android an (etwa alle 6 Stunden, vor 3 Uhr ohne Arbeit). Der Lauf arbeitet nur, wenn der Tagesimport an und der Tag noch offen ist. Ergebnis der Anmeldung: `hermes_diag/tageslauf_nacht.txt`.
- **Fehler** stehen im Bericht im Checks-Fenster. Der Tag gilt dann nicht als erledigt, der nächste Lauf versucht es erneut.

**Grenzen**
- Gelesen wird die Hauptsicherung. WhatsApp erneuert sie auf dem Gerät nur etwa wöchentlich, die täglichen Zusatzdateien liest das Werkzeug nicht. Neue Nachrichten kommen deshalb mit bis zu einer Woche Verzug an.
- Wann Android den Auftrag genau weckt, bestimmt Android (Stromsparen). Voraussetzung sind das Paket `termux-api` und die App Termux:API.
- Neue Vektoren nutzt die Suche nach dem nächsten Neustart des Servers.

**Bibliothek:** keine neue; der Auftrag läuft über `termux-job-scheduler`.

Tests: `backend/tests/test_tageslauf.py`, `backend/tests/test_tageslauf_status.py`, `frontend/tests/test_tageslauf_anzeige.js`.
