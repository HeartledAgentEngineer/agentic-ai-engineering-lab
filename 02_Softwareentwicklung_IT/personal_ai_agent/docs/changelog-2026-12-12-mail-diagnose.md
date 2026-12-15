# 2026-12-12: Mail-Anmeldung prüfen — Diagnose statt „nicht erreichbar"

## Anlass (Sebastian, 12.12.2026)
„Anmeldung bei Gmail und Outlook hat nicht geklappt, kein Zugriff auf die Mails."
Freenet funktioniert (lieferte Mails), Gmail und Outlook scheiterten. Der
bisherige Fehlertext war eine **Sammel-Kategorie**: „nicht erreichbar
(Verbindung oder Anmeldung fehlgeschlagen)" — er sagte nicht, OB das Passwort
abgelehnt wurde (App-Passwort-Falle) oder die Verbindung nicht stand (Netz/Host).
(`_verbinden` verschluckte den Unterschied bewusst.)

## Änderung
- `backend/app/services/mail_service.py`:
  - `_verbinden_mit_grund(konto, verbinder)` → `(verbindung|None, grund|None)`
    mit den Kategorien `"anmeldung"` (Login abgelehnt) und `"verbindung"`
    (Host/Port/Netz). Ausnahmetexte gehen NIE nach außen — nur die Kategorie.
    `_verbinden` bleibt als Wrapper (bestehende Aufrufer unverändert).
  - `diagnose(konten=None, verbinder=None)`: Login-/Logout-Test je Konto,
    Antwort je Konto `ok`, `grund` (`ok`/`anmeldung`/`verbindung`) und ein
    deutscher Klartext-Hinweis (App-Passwort-Schritte, IMAP-Schalter bei
    Outlook, erwartete Hosts). Passwörter erscheinen nie.
- `backend/app/router/mail.py` (neu): `GET /api/mail/diagnose` — hinter dem
  üblichen Key-Schutz (`app/main.py` registriert).
- `backend/app/services/werkzeuge.py`: neues Werkzeug **`mails_pruefen`**
  („prüf meine Mail-Anmeldung") — REGISTER-Zähler 33 → 34.

## Verifikation
- `backend/tests/test_mail_service.py`: 3 neue Tests (Anmeldung abgelehnt →
  Kategorie + Hinweis + Passwort nie in der Ausgabe; Verbindungsfehler;
  Erfolgsfall + leere Kontenliste).
- `backend/tests/test_mail_router.py` (neu): 4 Tests über die echte App mit
  TestClient — Route eingehängt, Kategorien, Passwörter nie in der Antwort,
  ehrliche Meldung ohne Konten-Datei. Kein Test spricht echtes Netz.
- `backend/tests/test_werkzeuge.py`: fester Werkzeug-Zähler 34.
- Volle Läufe: siehe PR-Beleg.

## Abnahme (am Gerät, offen)
Nach dem Deploy: `GET /api/mail/diagnose` am Handy (bzw. im Chat „prüf meine
Mail-Anmeldung") — die Antwort nennt dann je Postfach die Kategorie und den
nächsten Schritt. Bis dahin bleibt der Handytest offen.
