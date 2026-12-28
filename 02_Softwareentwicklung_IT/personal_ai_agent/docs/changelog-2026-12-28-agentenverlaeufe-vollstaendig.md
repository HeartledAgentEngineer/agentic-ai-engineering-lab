# Agentenverläufe vollständig genug für Entscheidungen, dazu Hermes (#653)

Eingabe und letzte Antwort allein reichten nicht, um eine gemeinsame Entscheidung nachzuvollziehen.
`tools/archiv/agentenverlaeufe_lesen.py` übernimmt deshalb alles, was im Chat zu sehen war.

**Neu dabei**

- Eingaben des Nutzers, während der Agent noch arbeitete (Claude Code).
- Alle sichtbaren Texte des Agenten samt Zwischenmeldungen, nicht nur die letzte Antwort.
- Rückfragen mit ihren Optionen und der gewählten Antwort, vorgelegte Pläne (Claude Code).
- Hermes-Chats aus Desktop, Konsole und Telegram, auf ausdrücklichen Wunsch des Nutzers. Eigene Quelle `hermes`.

**Weiter draußen**

- Gedankengänge: Dort stehen verworfene Ideen, die später wie Entscheidungen aussähen.
- Werkzeugausgaben, Systemtexte, Unteragenten, Prüfläufe.
- Bei Hermes auch Zeitplan- und Einzelläufe, versteckte Sitzungen, zurückgenommene Nachrichten und automatische
  Zusammenfassungen. Nachrichten, die ein fortgesetzter Chat wiederholt, zählen einmal.

Die Hermes-Datenbank wird nur lesend geöffnet. Gelesen wird am PC ohne Netz und ohne Sprachmodell, Ausgabe nur Zahlen.

**Probelauf am echten Bestand:** 548 Sitzungen, 58.458 Nachrichten, 32,4 Millionen Zeichen, gut zwei Minuten. 400 mögliche
Zugangsdaten ersetzt.
