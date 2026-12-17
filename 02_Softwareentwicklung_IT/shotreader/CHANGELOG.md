# Änderungsprotokoll — ShotReader

Dieses Protokoll dokumentiert die belegte Entwicklung des Windows-Werkzeugs
ShotReader, damit Nutzer und Entwickler den Stand nachvollziehen können.
Versionsnummern werden erst mit einem künftigen Release vergeben —
vorher trägt dieser Stand die Überschrift „Unveröffentlicht".

Aufbau nach „Keep a Changelog". Jeder Punkt endet in Klammern mit seinem Beleg:
der Pull-Request-Nummer oder, wenn keine genannt ist, dem Kurz-SHA; immer mit Datum.

## [Unveröffentlicht]

### Hinzugefügt

- Stimmenwahl wie in readFREE: Klaus bleibt Standard, dazu **Sadaltager** und **Erinome**
  (Google `gemini-3.8-flash-lite-tts`, PCM als WAV, `provider.zdr`), im Dropdown „Stimme“
  und als `--stimme` im Helfer; ohne stillen Rückfall (#253, 2026-12-17).
- ShotReader hat einen Prüfbefehl ohne Netz (`py -3.12 -m pytest tests -q`, mit
  Attrappe des Klaus-Clients), eine Syntax- und Parameter-Prüfung für
  `ShotReader.ps1` und ein CI-Gate `ShotReader ok` unter Windows (#419, 2026-12-14).
