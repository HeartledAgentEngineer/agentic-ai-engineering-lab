# Changelog 15.11.2026 — E-Mail-Zugriff: neue Mails fragen + Morgenüberblick

**Auftrag (Sebastian, 15.11.):** „Mein Agent soll Zugriff auf meine drei
wichtigsten Postfächer bekommen: Google, Outlook, Freenet. ‚Hab ich neue
E-Mails?' … und kannst du mir mal E-Mails zusammenfassen morgens?"

## Was gebaut ist

**`backend/app/services/mail_service.py`** (neu) — der Zugriff selbst:

- **Nur lesend:** IMAP über SSL, ausschließlich Kopfdaten und ein kurzer
  Textanfang — **immer `BODY.PEEK`**, damit nichts als gelesen markiert wird;
  kein Senden, kein Löschen, kein Speichern (alles nur im Speicher).
- **Zugangsdaten rein lokal:** `~/.config/heyagent/mail.json` (Rechte 600) —
  nie im Repository, nie im Log (das Log kennt nur Konto-Namen und Zahlen).
- `ungelesen()` — je Konto: Anzahl + Absender/Betreff/Datum (mit sauberer
  Entschlüsselung kodierter Kopfzeilen).
- `zusammenfassung(stunden=24)` — ein Modellaufruf (`MODELL_FLASH`, OpenRouter
  mit `data_collection: deny`), deutsche Kurzübersicht, wichtig zuerst;
  Aufbau und Fehlerbilder wie beim Kalorienschätzer.
- Ehrliche Fehler ohne Ausnahmetexte; keine Datei → „noch nicht eingerichtet".

**Zwei Chat-Werkzeuge** (`werkzeuge.py`): `mails_ungelesen` und
`mails_zusammenfassen` — Fragen wie „Hab ich neue E-Mails?" oder „Fass mir die
Mails zusammen" gehen damit direkt.

**Anleitung für Sebastian:** `docs/anleitung-mail-zugriff.md` — App-Passwörter
für Gmail (2FA nötig) und Outlook, IMAP in Outlook und Freenet erst
freischalten, die `mail.json` aufs Handy (Freenet-Server `mx.freenet.de:993`).

## Tests (belegt)

`backend/tests/test_mail_service.py` (neu, 8 Tests, alles synthetisch):
lokale Datei wird gelesen / fehlende Datei ehrlich gemeldet / Kopfzeilen +
Zählung / **PEEK-Pflicht und kein STORE** / Base64-Betreff wird entschlüsselt /
nicht erreichbares Konto ehrlich (und **Passwort taucht nirgends auf**) /
Zusammenfassung nutzt genau **einen** Modellaufruf mit `deny` / ohne Mails kein
Modellaufruf. `test_werkzeuge.py`-Zähler auf 20 gezogen.
Lauf: `test_mail_service + test_werkzeuge + test_faehigkeiten +
test_auftrags_erkennung` → **51 passed**.

## Offen (ehrlich)

- Die **Zugangsdaten** kommen von Sebastian (die Anleitung) — erst dann kann
  echt getestet werden; bis dahin sagt der Agent ehrlich „noch nicht
  eingerichtet".
- Eine automatische **Morgen-Zusammenfassung als Benachrichtigung** ist noch
  nicht dabei — heute läuft sie auf Abruf im Chat; die Benachrichtigung baut
  auf der vorhandenen Termin-Technik auf, wenn Sebastian sie bestellt.
