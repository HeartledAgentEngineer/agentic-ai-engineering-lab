# E-Mail für den Agent einrichten (15.11.2026)

Damit dein Agent „Hab ich neue E-Mails?" und „Fass mir die Mails zusammen"
beantworten kann, braucht er **App-Passwörter** deiner drei Postfächer und eine
kleine lokale Datei auf dem Handy. **Nur lesend** — der Agent öffnet nichts,
markiert nichts als gelesen und sendet nichts. Die Zugangsdaten bleiben auf
dem Gerät (nie im Repository, nie im Chat, nie im Log).

## Schritt 1 — Gmail: App-Passwort erzeugen

1. Im Browser: `myaccount.google.com` → **Sicherheit**.
2. **2-Schritt-Verifizierung** muss an sein (sonst gibt es keine App-Passwörter).
3. Unten: **App-Passwörter** → App wählen: „Andere" → Name: `HeyAgent`.
4. Google zeigt **16 Zeichen** (vier Blöcke) — die notieren, ohne Leerzeichen.

## Schritt 2 — Outlook: IMAP einschalten + App-Passwort

1. `outlook.com` → **Einstellungen** → **Mail** → **Weiterleitung und IMAP**:
   **POP- und IMAP-Zugriff aktivieren** und speichern.
2. `account.microsoft.com` → **Sicherheit** → **Erweiterte Sicherheitsoptionen**
   → **App-Passwörter** → neues anlegen (auch hier ist 2FA nötig).

## Schritt 3 — Freenet: IMAP freischalten

1. `mail.freenet.de` → **Einstellungen** → **POP3/IMAP/SMTP**.
2. Häkchen bei **„Jetzt POP3, IMAP und SMTP aktivieren"** → **Speichern**.
3. Hier gilt dein **normales Freenet-Passwort** (kein App-Passwort nötig).

## Schritt 4 — Die Datei auf dem Handy

Termux öffnen und anlegen (die Werte einsetzen):

```
mkdir -p ~/.config/heyagent
nano ~/.config/heyagent/mail.json
```

Inhalt (Beispiel — deine Daten eintragen):

```json
{
  "konten": [
    {"name": "gmail",   "adresse": "beispiel@example.com",
     "host": "imap.gmail.com",       "port": 993, "passwort": "app-passwort-ohne-leerzeichen"},
    {"name": "outlook", "adresse": "nutzer@example.com",
     "host": "outlook.office365.com", "port": 993, "passwort": "app-passwort"},
    {"name": "freenet", "adresse": "deine-adresse@freenet.de",
     "host": "mx.freenet.de",         "port": 993, "passwort": "freenet-passwort"}
  ]
}
```

Speichern in nano: **Strg+O**, Enter, **Strg+X**. Danach schützen:

```
chmod 600 ~/.config/heyagent/mail.json
```

## Schritt 5 — Prüfen

Im Chat fragen: **„Hab ich neue E-Mails?"** — oder **„Fass mir die Mails
zusammen"**. Kommt „noch nicht eingerichtet", ist Schritt 4 noch offen; kommt
„nicht erreichbar", stimmt ein Passwort oder ein Host nicht.

**Genauer prüfen (12.12.2026):** Im Chat **„prüf meine Mail-Anmeldung"** fragen —
der Agent testet jedes Postfach einzeln (nur ein Anmelde-Test, keine Mail wird
gelesen) und sagt je Konto: Anmeldung ok, **Anmeldung abgelehnt** (fast immer
das App-Passwort — neu erzeugen, 16 Zeichen ohne Leerzeichen) oder **nicht
erreichbar** (Netz/Host/Port). Als Endpunkt: `GET /api/mail/diagnose`.

**Gut zu wissen:** Gmail und Outlook verlangen die App-Passwörter, weil
normale Passwörter für Programme gesperrt sind (Google und Microsoft haben das
so entschieden); Freenets Server ist `mx.freenet.de`. Der Überblick nutzt einen
Modellaufruf über OpenRouter (wie der Chat, `data_collection: deny`) — die
Mail-Texte verlassen das Gerät nur dorthin und werden nicht gespeichert.
