# Neue WhatsApp-Nachrichten auch nach Bedeutung finden (28.12.2026, Issue #661)

Die Archivsuche geht zwei Wege: Wörter (Volltext in SQLite) und Bedeutung (Vektoren). Der WhatsApp-Import am Handy trägt Neues nur in die Wortsuche ein. `tools/handy/whatsapp_vektoren.py` rechnet die fehlenden Vektoren nach.

**Aufruf** (Termux, Projektordner `personal_ai_agent`)

    python -B tools/handy/whatsapp_vektoren.py                # Probelauf: Anzahl und geschätzte Kosten, kein Netz
    python -B tools/handy/whatsapp_vektoren.py --schreiben

- Standard sind die am Handy importierten Abschnitte. `--alle` nimmt jeden WhatsApp-Abschnitt ohne Vektor.
- Kostengrenze 25 US-Cent, änderbar mit `--max-cent`. Die Schätzung ist absichtlich hoch.
- Gespeichert wird bündelweise. Nach einem Abbruch macht der nächste Lauf dort weiter. Gesendet wird nur, was der Probelauf zählt; die Vormerkliste der Nachpflege (`archiv_nachpflege.py`) bleibt unberührt.
- Die Suche nutzt die neuen Vektoren nach dem nächsten Neustart des Servers.

**Datenschutz**
- Mit `--schreiben` gehen die Texte der betroffenen Abschnitte vom Handy an das Einbettungsmodell des Archivs, mit dem Schlüssel des Agenten. Kein anderer Agent sieht sie.
- Jede Anfrage verlangt Speicherausschluss (`data_collection: deny`, `zdr: true`). Gibt es keinen passenden Anbieter, lehnt OpenRouter ab. Mit einem erfundenen Satz geprüft: angenommen.
- Ausgabe nur Zahlen. Fehlermeldungen des Dienstes werden nicht gezeigt.

**Grenzen**
- Nutzt der Bestand ein anderes Modell, bricht das Werkzeug ab, weil sich die Vektoren nicht vergleichen ließen.
- Von Abschnitten über 12.000 Zeichen wird nur der Anfang eingebettet, der Text im Archiv bleibt ganz.
- Person, Zeitraum und Quelle filtern vor beiden Suchwegen, siehe `changelog-2026-12-28-archiv-zeitraum-quelle.md`.

**Bibliothek:** vorhandene Bausteine (`archiv_nachpflege.py`, `EinbetterOpenRouter`), keine neue Abhängigkeit. Der Baustein nimmt jetzt Vorgaben für den Anbieter entgegen.

Tests: `backend/tests/test_whatsapp_vektoren.py`.

## Messung: Chatname und Datum im eingebetteten Text (29.12.2026)

Frage: Findet die Bedeutungssuche besser, wenn vor jedem Abschnitt „WhatsApp mit X, Mai 2023“ steht? Gemessen mit dem
Modell des Archivs an 32 erfundenen Abschnitten: acht Themen, je mit vier Personen in vier Jahren.

| Frage nach | Fragen | heute | mit Kopf | heute, mit Filter | mit Kopf und Filter |
|---|---|---|---|---|---|
| Thema (Anteil der vier Fundstellen unter den ersten vier) | 8 | 78 % | 78 % | – | – |
| Thema und Person (richtiger Abschnitt zuerst) | 32 | 88 % | 84 % | 88 % | 84 % |
| Thema und Jahr (richtiger Abschnitt zuerst) | 32 | 22 % | 44 % | 78 % | 75 % |

**Entscheidung:** Der Bestand wird nicht neu berechnet. Beim Jahr hilft der Filter weit mehr als der Kopf, und mit
Filter bringt der Kopf keinen Gewinn. Die Stichprobe ist klein; für einen Neuaufbau wäre ein deutlicher Vorsprung nötig.
