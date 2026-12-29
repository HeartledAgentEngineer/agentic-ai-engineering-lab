# 29.12.2026: Chats von ChatGPT und Claude im Web ins Archiv holen (#732)

Die Hilfeseiten von [OpenAI](https://help.openai.com/en/articles/7260999-exporting-your-chatgpt-history-and-data) und
[Anthropic](https://support.claude.com/en/articles/9450526-export-your-claude-data) beschreiben nur den Export von Hand. Einen
geplanten Export nennen sie nicht. Deshalb: einmal anfordern, den Rest macht das Handy.

**So geht es**

1. ChatGPT: Einstellungen, Datenkontrollen, Daten exportieren. Claude: Einstellungen, Datenschutz, Daten exportieren.
2. Den Link aus der Mail am Handy öffnen und die ZIP-Datei herunterladen. Er gilt 24 Stunden. Nicht entpacken.
3. Der Tagesimport liest die Datei beim nächsten Lauf ein. Sofort geht es in Termux im Ordner `personal_ai_agent`:
   `python -B tools/handy/web_chats_importieren.py --schreiben` (ohne `--schreiben` nur eine Vorschau).

**Was gespeichert wird**

- Je Quelle nur, was jünger ist als ihr jüngster Eintrag. Ein zweiter Lauf findet nichts Neues, ein weitergeführter Chat bekommt
  nur die neuen Nachrichten.
- Eingaben und sichtbare Antworten. Verworfene Antwortversuche, Werkzeugaufrufe, Denkschritte und versteckte Vorgaben bleiben weg,
  Bilder auch.
- Alles bleibt am Handy: keine Vektoren, kein Netz. Ausgaben zeigen nur Zahlen und Tage.

**Anzeige:** Unter „Datenstand“ steht zuerst je Chat-Quelle, bis zu welchem Tag sie im Archiv ist. Der Tagesimport erinnert, wenn
der letzte Import über zwei Monate her ist.

**Nebenbei behoben:** Die Suche mit der Quelle „Claude“ schließt jetzt auch `claude-ai` ein.

**Gegenprüfung (Codex):** drei Einwände, alle behoben: gleiche kurze Texte in verschiedenen Chats galten als doppelt, bei zwei
Exporten gewann der längere statt der jüngere Stand, ein fehlender Suchindex galt im Tagesimport als erledigt.

**Offen:** Probe mit einem echten Export am Handy. Das Format ist aus den bekannten Feldern der Exporte abgeleitet und nur mit
erfundenen Dateien getestet.
