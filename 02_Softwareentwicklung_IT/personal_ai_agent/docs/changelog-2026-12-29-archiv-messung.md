# Trefferquote bei alten KI-Gesprächen messen (#698, Schritt 1)

`tools/handy/archiv_messen.py` misst am Handy, ob die Archivsuche alte Gespräche mit ChatGPT, Claude und Gemini wiederfindet.
Die Beispiele wählt das Werkzeug selbst, gleichmäßig über die ganze Zeit verteilt.

| Befehl (im Projektordner `personal_ai_agent`) | Was passiert |
|---|---|
| `python -B tools/handy/archiv_messen.py` | Zeigt Umfang und Kosten, auch für den späteren Lauf über alle Gespräche. Sendet keinen Text. |
| `… --erzeugen` | Das Chatmodell stellt zu 30 Gesprächen je eine Frage. Je ein Abschnitt geht an Anbieter ohne Speicherung. |
| `… --messen` | Stellt die Fragen der Suche und zählt, ob das richtige Gespräch und die richtige Stelle unter den ersten fünf Treffern sind. |

- Verglichen werden Wortsuche, Bedeutungssuche und beides zusammen wie im Chat.
- Die Ausgabe enthält nur Zahlen. Die Fragenliste liegt neben dem Suchindex auf dem Gerät.
- Kostengrenze 5 US-Cent, änderbar mit `--max-cent`. Ohne abrufbaren Preis wird nichts gesendet.

**Probe mit drei erfundenen Texten am echten Modell:** drei brauchbare Fragen, zusammen etwa 0,08 US-Cent. Das war etwa das
Dreifache des Katalogpreises, deshalb rechnet der Überschlag mit dem Fünffachen.

**Grenze der Messung:** Die Fragen stammen von einem Modell, das den Text kennt. Echte Fragen sind oft ungenauer, die Quote ist
deshalb eher zu gut. Zum Vergleich vor und nach einer Änderung taugt sie trotzdem.

**Offen:** der Lauf am echten Archiv. Erst danach entscheidet sich, ob Kurzfassungen je Gespräch (Schritt 2) nötig sind.

Eigenbau, weil es nur um Zählen über die eigene Suche geht; eine Bibliothek für Suchauswertung bringt hier nichts.
