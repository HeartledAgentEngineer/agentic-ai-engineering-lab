# Changelog 24.11.2026 — Sprachfilter: Töne und Rauschen sind keine Sprache

Slice S1 aus `.hermes/plans/alignment-sprachmodus-orbi.md` (Entscheidung F1 = C: erst den
vorhandenen Filter ergänzen, Silero-VAD später im nativen Android-Dienst).

## Anlass

Music Drop soll die Musik nur leiser machen, wenn Menschen sprechen. Der Vergleich vom 23.11.
(`.hermes/plans/befund-2026-11-23-sprachfilter-vergleich.md`) zeigte: Handy-Filter und PC-App
`SonosMusicDrop` verwarfen Bass und Klicks richtig, hielten aber einen gleichmäßigen Ton (1 kHz),
einen Pfeifton (5 kHz) und weißes Rauschen für Sprache. Im Alltag sind das z. B. Kaffeemaschine,
Wasserkocher, Staubsauger und Wasserrauschen.

## Änderung

Zwei zusätzliche Merkmale greifen nur, wenn der bisherige Filter „Sprache“ meldet. Sie können also
nur zusätzlich verwerfen und nie etwas durchlassen, das vorher verworfen wurde.

| Merkmal | Messung | Schwelle | Gemessen |
|---|---|---|---|
| Ton-Schutz | Scheitelfaktor (Spitze/RMS) des Sprachband-Signals | Ton, wenn `< 1,75` | Töne 1,43–1,53 · Stimmen 2,06–3,40 |
| Periodizität | höchste normierte Autokorrelation bei Verzögerungen für 70–400 Hz Grundton, auf ~11 kHz heruntergerechnet | Sprache nur bei `>= 0,35` | Rauschen ≤ 0,21 · Stimmen ≥ 0,45 (auch mit Bass oder Rauschen bei 5 dB) |

Außerdem ist der Bandfilter jetzt unabhängig von der Abtastrate. Der Koeffizient 0,022 war auf
44,1 kHz abgestimmt und wird für andere Raten umgerechnet (`0,022 · 44100 / rate`). Ohne
Angabe gilt 44,1 kHz, das Verhalten bei 44,1 kHz bleibt also gleich.

### Backend (`backend/app/services/sonos_drop.py`)
- `sprach_block_analysieren(werte, kanaele=1, rate=44100)`; neue Konstanten `TON_SCHEITEL_MAX`,
  `PERIODIZITAET_MIN` und die Hilfsfunktion `_periodizitaet(band, rate)`.
- Neues Ergebnisfeld `periodizitaet` (0..1). Die bisherigen Felder bleiben unverändert.

### Frontend (`frontend/sonos.js`)
- `sonosStimmeAnalysieren(werte, rate)` rechnet genauso. Die Hilfslogik steht in der Funktion selbst,
  weil `test_sonos.js` die Funktion aus dem Quelltext herauslöst.
- `messen()` übergibt `zustand.kontext.sampleRate` (am Handy meist 48 kHz).
- Cache-Bump `sonos.js?v=20261124A`.

## Tests (nur künstliche Signale, keine Aufnahmen)
- Neu `backend/tests/test_sprachfilter_toene_rauschen.py` (29 Fälle bei 16 / 44,1 / 48 kHz):
  - Töne 250 / 1000 / 3000 Hz und Rauschen gelten nicht als Sprache.
  - Stimmen 100 / 120 / 220 / 320 Hz, Stimme plus Rauschen (~5 dB) und Bass plus Stimme
    gelten weiter als Sprache.
  - 16-Bit-Blöcke ohne Raten-Angabe funktionieren.
- `backend/tests/test_sonos_drop.py`: Der Stimm-Fall war ein reiner 250-Hz-Sinus und ist jetzt
  ein Grundton mit Obertönen. Klick, Stille und Konstant-Block bleiben unverändert.
- `frontend/tests/test_sonos.js`: Abschnitt 4 ist auf das Stimm-Signal umgestellt. Neuer
  Abschnitt 5 enthält dieselben Fälle wie in Python und prüft, dass `messen()` die Abtastrate übergibt.

## Prüflauf
- Volltest (`pytest tests/ -n 4`): 6939 grün, 4 übersprungen, 1 rot. Rot war der Zeittest
  `test_schnellstart.py::test_agent_ensure_kaltstart_blockiert_nicht_waehrend_vorbereitung_schlaeft`,
  der schon am 23.11. unter Last rot war. Einzeln ist er grün (`test_schnellstart.py`: 5 grün).
  Er berührt den Sprachfilter nicht.
- `node tests/test_sonos.js sonos.js`: alle Prüfungen bestanden.
- Robustheit (Skript außerhalb des Repos): 40 Zufallsstartwerte × 3 Abtastraten × 11 Fälle,
  1.320 Kombinationen ohne Abweichung.

## Nicht in diesem Slice
- Barge-In (`voice_session.py`) nutzt den Filter noch nicht. Das folgt in S1b.
- Flüstern (stimmlos, ohne Grundton) gilt nicht als Sprache. Für Music Drop ist das gewollt, weil
  dort Gespräche gemeint sind.
- Die PC-App `SonosMusicDrop` ist nicht versioniert und bleibt unverändert.
