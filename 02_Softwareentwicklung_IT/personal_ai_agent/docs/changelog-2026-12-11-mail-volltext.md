# Changelog 11.12.2026 — E-Mails vollständig lesen (Befund Sebastian, PR #365)

**Befund (11.12.2026, mündlich):** „E-Mails vollständig lesen funktioniert nicht."

## Ursache (im Code belegt)

`mail_service.py` las bislang nur Kopfdaten plus einen **Textanfang von 600
Zeichen** (`TEXT_ANFANG_ZEICHEN = 600`). Die zwei vorhandenen Werkzeuge
(`mails_ungelesen` = Absender/Betreff-Liste, `mails_zusammenfassen` =
Modell-Kurzüberblick) konnten eine einzelne Mail **nirgends vollständig** zeigen
— ein „Lies mir diese Mail vor" gab es schlicht nicht.

## Was neu ist

- **`mail_service.mail_lesen()`:** lädt EINE Mail **vollständig** über
  `BODY.PEEK[]` (nichts wird als gelesen markiert — PEEK ist im Test erzwungen,
  `STORE` kommt nie vor). Auswahl per `stichwort` (Absender/Betreff/Adresse,
  ohne Groß/Klein) und/oder `nr` (1 = jüngste; Konten werden nach Datum
  gemischt sortiert) und/oder `konto`. MIME-Auswertung: text/plain bevorzugt,
  sonst HTML → Text (Skripte/Styles raus, Blöcke zu Umbrüchen, Entitäten
  aufgelöst); Anhänge erscheinen **nur als Namensliste** (nichts wird
  gespeichert); Anzeige-Grenze 8.000 Zeichen (500–20.000 einstellbar) mit
  ehrlichem Kürzungs-Hinweis; Charsets inkl. Latin-1.
- **Chat-/Sprach-Werkzeug `mail_lesen`**: „lies die Mail von der Bank", „zeig
  mir die Mail … vollständig" — mit deutschem Kopf (Absender, Datum, Konto,
  Anhangsnamen) und Treffer-Position, wenn mehrere passen. REGISTER 29 → 30.
- Fehlerwege bleiben ehrlich und ohne Wurf (kein Konto, Konto unbekannt,
  Verbindung tot, „Nummer 5 gibt es nicht", keine Treffer).

## Belege

- Neu `backend/tests/test_mail_lesen.py` (12 Tests, synthetische MIME-Mails mit
  Fake-Postfach): Plain-Volltext, HTML→Text ohne Skripte, Anhang nur als Name,
  Sortierung/`nr`, Stichwort-Filter, Konto-Filter (ohne Groß/Klein),
  **PEEK-Nachweis** (alle Fetches `BODY.PEEK`, kein STORE), Kürzung+Hinweis,
  nicht erreichbar, Nummer zu groß, ohne Einrichtung, Text-Ausgabe.
- Lauf: `pytest tests/test_mail_lesen.py tests/test_mail_service.py
  tests/test_werkzeuge.py tests/test_daten_aendern_werkzeuge.py -q` →
  **55 passed**.

## Ehrlich offen

- **Live-Beleg am Handy** (echte Konten liegen dort in
  `~/.config/heyagent/mail.json`): nach dem nächsten Deploy — der PC hat keine
  Mail-Konten eingerichtet.
- Die Mail-Werkzeuge stehen weiterhin **nicht** in der Sprach-Fähigkeitsliste
  (`faehigkeiten.py`) — Bestand, nicht Teil dieser Änderung.
