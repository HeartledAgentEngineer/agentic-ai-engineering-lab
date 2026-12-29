# 29.12.2026: Gemini-Chats aus dem Google-Export ins Archiv (#697, Schritt 1)

**Neu:** `tools/handy/gemini_importieren.py` liest die Gemini-Aktivitäten direkt aus der ZIP-Datei des Google-Exports
und hängt sie an das Gesprächsarchiv an.

- Quelle `gemini`, wie der alte Bestand. Google liefert keine Gesprächskennung, deshalb wird ein Tag ein Gespräch.
- Übernommen wird nur, was jünger ist als der jüngste Gemini-Eintrag im Archiv. Vorhandenes bleibt unverändert.
- Ohne `--schreiben` ein Probelauf. Die Ausgabe nennt nur Zahlen, Tage und Googles Feldnamen.
- Rein lokal. Für die Bedeutungssuche gibt es `whatsapp_vektoren.py --quelle gemini`; dabei gehen die neuen Texte an
  das Einbettungsmodell, deshalb läuft es nicht von selbst.

**Offen, erst am echten Export zu prüfen:** Googles Feldbeschreibung nennt kein Feld für die Antworten. Der Import liest
`safeHtmlItem`; fehlt es, bleibt die Frage allein stehen und wird gezählt. Auch der Anfang der deutschen Titel
(„Eingegebener Prompt“) ist noch nicht belegt.

**Rhythmus:** Geplante Exporte bietet Google nur alle zwei Monate für ein Jahr an, einzelne jederzeit
(https://support.google.com/accounts/answer/3024190). Die Data Portability API hat Rechte für YouTube, Suche und Maps,
aber keines für Gemini (https://developers.google.com/data-portability/user-guide/scopes).

**Nachweis:** `backend/tests/test_gemini_import.py`, alles erfunden.
