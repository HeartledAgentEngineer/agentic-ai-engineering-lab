# Changelog 24.11.2026 — Orbis Barge-In nutzt den Sprachfilter (S1b)

Slice S1b aus `.hermes/plans/alignment-sprachmodus-orbi.md`. Baut auf S1 auf
(`changelog-2026-11-24-sprachfilter-toene-rauschen.md`, PR #146).

## Anlass
Orbi brach seine Antwort ab, sobald es 200 ms lang laut war (RMS ≥ 0,025). Das galt für Stimme
genauso wie für Geschirrklappern, laufendes Wasser oder einen Pfeifton (Befund 23.11., Punkt 4).
Laut Annahme 14 soll der Sprachfilter auch fürs Unterbrechen gelten.

## Änderung

### `backend/app/services/voice_session.py`
- Barge-In während SPEAKING/THINKING verlangt weiterhin 200 ms durchgehend laut (10 Blöcke à 20 ms).
  Zusätzlich müssen **mindestens 6 der letzten 10 lauten Blöcke nach Stimme klingen**
  (`barge_in_sprach_min = 6`, gleitendes Fenster `_barge_in_sprache`).
  - Kurze Konsonanten (s, f, t) brechen eine echte Unterbrechung nicht ab.
  - Spricht jemand nach einem Geräusch weiter, unterbricht Orbi, sobald genug Stimme im Fenster ist.
- `_klingt_nach_sprache()` prüft die letzten **40 ms** (2 Blöcke) mit `sonos_drop.sprach_block_analysieren`
  bei 16 kHz. Mit 40 ms zeigen auch tiefe Stimmen (< 100 Hz Grundton) eine volle Periode.
- Abschaltbar über `barge_in_sprachfilter = False` (altes Verhalten).
- **Unverändert:** Die normale Spracherfassung (LISTENING, Segment-Sammlung) bleibt beim reinen Pegel,
  damit Zischlaute beim Diktieren nicht verloren gehen.

### `backend/app/services/sonos_drop.py`
- `_periodizitaet()` rechnet mit numpy (`np.correlate` + kumulierte Energie). Die reine Python-Fassung
  bleibt als `_periodizitaet_rein()` erhalten: als Rückfall ohne numpy und als Vergleichsmaßstab im Test.
- Messung ohne Last (40-ms-Fenster, 16 kHz):
  - ganze Analyse 2,4 ms, davon Autokorrelation 0,6 ms;
  - vorher in reinem Python 58–143 ms je Block, für den 20-ms-Takt unbrauchbar.
- Nachtrag zu S1 (Hinweis aus der Hermes-Prüfung): Der Bandfilter-Koeffizient wird auf höchstens 1,0
  gekappt (`min(1.0, 0,022 · 44100 / rate)`). Das greift erst unter ~970 Hz Abtastrate, also bei
  keiner realen Rate.

## Tests (nur künstliche Signale)
- Neu `backend/tests/test_bargein_sprachfilter.py`:
  - Rauschen und ein 1-kHz-Ton unterbrechen Orbi nicht.
  - Stimme (95 / 140 / 230 Hz) unterbricht genau nach 200 ms.
  - Drei Zischlaut-Blöcke unter zehn verhindern die Unterbrechung nicht.
  - Gleitender Übergang Geräusch → Stimme.
  - Der Schalter „aus“ stellt das alte Verhalten her.
  - LISTENING bleibt beim Pegel.
  - numpy- und Python-Fassung liefern auf 1e-9 dasselbe.
  - Die numpy-Fassung ist mindestens 5-mal schneller. Das wird relativ gemessen, damit Last beide gleich trifft.
  - Mehrere Startwerte (12 × 4 Stimmen + Rauschen): Hinweis aus der Hermes-Prüfung zu S1, dass ein
    einzelner Startwert nicht genügt.
- `backend/tests/test_voice_session.py::test_barge_in_waehrend_thinking_mit_pre_roll` nutzt jetzt ein
  stimmähnliches Signal statt Gleichspannungs-Stufen (ein Mikrofon liefert keine Gleichspannung).

## Prüflauf
- Volltest (`pytest tests/ -n 4`, gestartet erst nach Ende fremder Testläufe): **6950 grün, 4 übersprungen, 0 rot**.

## Grenzen
- Hört das Mikrofon Orbis eigene Stimme über den Lautsprecher, klingt das auch nach Sprache. Dagegen
  hilft weiterhin die Echo-Unterdrückung des Browsers bzw. später des nativen Dienstes (S5/S6), nicht
  dieser Filter.
