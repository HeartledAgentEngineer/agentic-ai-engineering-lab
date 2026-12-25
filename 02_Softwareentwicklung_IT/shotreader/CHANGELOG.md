# Änderungsprotokoll — ShotReader

Dieses Protokoll dokumentiert die belegte Entwicklung des Windows-Werkzeugs
ShotReader, damit Nutzer und Entwickler den Stand nachvollziehen können.
Versionsnummern werden erst mit einem künftigen Release vergeben —
vorher trägt dieser Stand die Überschrift „Unveröffentlicht".

Aufbau nach „Keep a Changelog". Jeder Punkt endet in Klammern mit seinem Beleg:
der Pull-Request-Nummer oder, wenn keine genannt ist, dem Kurz-SHA; immer mit Datum.

## [Unveröffentlicht]

### Behoben

- Einfügen scheiterte nach dem ersten Wortmarken-Build mit „Die Argumenttypen stimmen nicht
  überein“ (PowerShell 5.1 wirft das bei `@()` um eine generische Liste); die OCR-Wörter kommen
  jetzt als echtes Array, und der Selbsttest prüft genau das (#261, 2026-12-17).

### Geändert

- Der Screenshot füllt jetzt das Fenster; der erkannte Text ist zuerst ausgeblendet und kommt mit dem Knopf „Text“
  oder einem Doppelklick ins Bild. Das Fenster öffnet groß auf dem Bildschirm mit der Maus, die Markierung wächst
  im gesprochenen Wort mit, und ShotReader hat ein eigenes Symbol (`shotreader.ico`, gebaut von
  `werkzeuge/icon-bauen.ps1`) (#486, 2026-12-25).

### Hinzugefügt

- Der Screenshot bleibt im Fenster sichtbar (Bildfläche links, Bedienung rechts) und wird beim
  Vorlesen **Wort für Wort markiert**: OCR-Wortrahmen, Abschnittsversatz aus dem Helfer und eine
  Schätzung aus dem Wiedergabefortschritt; der Helfer meldet je Abschnitt Anfang und Länge und legt
  `vorbereitet.txt` ab (#259, 2026-12-17).
- Stimmenwahl wie in readFREE: Klaus bleibt Standard, dazu **Sadaltager** und **Erinome**
  (Google `gemini-3.8-flash-lite-tts`, PCM als WAV, `provider.zdr`), im Dropdown „Stimme“
  und als `--stimme` im Helfer; ohne stillen Rückfall (#253, 2026-12-17).
- ShotReader hat einen Prüfbefehl ohne Netz (`py -3.12 -m pytest tests -q`, mit
  Attrappe des Klaus-Clients), eine Syntax- und Parameter-Prüfung für
  `ShotReader.ps1` und ein CI-Gate `ShotReader ok` unter Windows (#419, 2026-12-14).
