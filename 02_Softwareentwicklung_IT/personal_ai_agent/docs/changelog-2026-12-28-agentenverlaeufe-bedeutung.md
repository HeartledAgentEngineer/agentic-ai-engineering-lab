# Agentenverläufe nach Bedeutung finden (#653, Schritt 3)

`tools/handy/whatsapp_vektoren.py` rechnet mit `--quelle agenten` die fehlenden Vektoren für Gespräche mit Claude Code,
Codex, Antigravity und Hermes nach. Ohne Angabe bleibt es bei WhatsApp. Jede Auswahl sendet nur ihre eigenen Abschnitte.

- **Eigener Schalter `agentenverlaeufe_vektoren`** im Checks-Fenster, ab Werk aus. Er ist unabhängig vom WhatsApp-Schalter.
  Erst damit gehen Texte dieser Gespräche an das Einbettungsmodell bei OpenRouter, mit Speicherausschluss je Anfrage.
- **Kosten:** Ohne `--schreiben` zeigt das Werkzeug nur Anzahl und Schätzung. Die Grenze liegt bei 25 US-Cent je Lauf.
  Der erste Lauf über den ganzen Bestand liegt mit geschätzt 26 US-Cent darüber und wird deshalb einmal von Hand mit
  `--max-cent 40` gestartet. Danach kommen täglich nur neue Abschnitte dazu.

    python -B tools/handy/whatsapp_vektoren.py --quelle agenten                              # Probelauf
    python -B tools/handy/whatsapp_vektoren.py --quelle agenten --schreiben --max-cent 40    # erster Lauf

**Nachweis:** Tests mit erfundenen Texten und erfundenem Dienst. Ein echter Lauf steht noch aus.
