# Changelog 11.12.2026 — Chat-Umschalter: Nachricht verschwand nach dem Senden (Issue #356)

**Befund Sebastian (10.12.2026):** Der Umschalt-Button (Coding-Chat ‹› normaler
Chat, `conv_code`/`conv_main`) ist hilfreich — aber nach Hin- und Herschalten
verschwand eine im normalen Chat gesendete Nachricht und wurde nicht bearbeitet.

## Ursache (im Code belegt)

`chatWechseln()` startet beim Umschalten `zeigeGespraech(g)` — das lädt den
Server-Verlauf **asynchron** und leert beim Eintreffen die Nachrichtenleiste
(`dom.messages.innerHTML = ''`). Wer direkt nach dem Wechsel tippt und sendet,
pusht die neue Nachricht lokal, während der Verlaufs-Ladevorgang noch läuft.
Dessen spätes Eintreffen leerte die Leiste **nach** dem lokalen Push: Die
Nachricht war wieder weg (der Server-Verlauf kennt sie noch nicht), und die
Stream-Antwort schrieb in eine Blase, die nicht mehr im DOM hing — „verschwindet
und wird nicht bearbeitet". Der vorhandene Reentranz-Schutz (`_gespraechToken`)
schützte nur Ladevorgang gegen Ladevorgang, nicht gegen „dazwischen gesendet".

## Fix

`frontend/app.js`, `sendMessage()`: Unmittelbar vor dem lokalen Push der
User-Blase wird der Verlaufs-Token angehoben (`_gespraechToken++`). Damit gilt
der laufende Verlaufs-Ladevorgang als **überholt** — sein `token !==
_gespraechToken`-Check greift und er baut die Anzeige nicht mehr um. Das Senden
gewinnt immer. (Fällt genau zwischen zwei `await`-Punkten der anderen Routine,
deshalb reicht der synchrone Anstieg vor dem ersten `await` an dieser Stelle.)

`frontend/index.html`: Cache-Kennung `app.js?v=20261209A` → `?v=20261211A`.

## Belege

- Neu `frontend/tests/test_chat_umschalter_senden.js` (gleiches Muster wie die
  übrigen Frontend-Prüfungen: Quelltext-Prüfung von Reihenfolge und Mechanik):
  `node tests/test_chat_umschalter_senden.js app.js` → **alle Prüfungen OK**
  (Token-Anstieg VOR dem Push, nach `_sendChatId`; `zeigeGespraech`-Checks
  unverändert vorhanden; genau eine Token-Deklaration).
- Volle Frontend-Suite (pytest-Runner `tests/test_frontend_node.py` im
  Branch-Arbeitsbaum): **90 passed, 1 failed** — der rote Punkt „Auto-Knopf ruft
  toggleAutoModus auf" ist **vorbestehend auf main** (nicht durch diesen Fix
  verursacht; auf origin/main sogar zwei rote Punkte in derselben Datei) und
  wird im offenen PR #361 (Sprachmodus Orbi) bereits mitbehoben.
- Vor-Ort-Abnahme (Handy/Browser: Coding-Chat füllen, umschalten, sofort im
  normalen Chat senden) bleibt **offen** bis Sebastian es am Gerät nachstellt —
  der Handytest ist nach der Geräteregel ausdrücklich Teil der Abnahme.
