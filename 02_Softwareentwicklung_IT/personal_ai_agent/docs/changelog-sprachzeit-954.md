# Orbi: Zeit bis zum ersten Wiedergabestart lokal anzeigen (#954)

- **`frontend/app.js` (`app.js?v=20261231E`):** `LiveVoiceClient` misst die Dauer vom erfolgreich gesendeten `speech_end` bis zum ersten tatsächlichen Wiedergabestart (`src.start(0)` im AudioContext bzw. aufgelöstes `audio.play()` im HTMLAudio-Fallback).
- Zwischenansagen zählen als erster Wiedergabestart; Begrüßungen vor dem ersten `speech_end` sowie spätere Sätze derselben Antwort werden nicht mitgezählt.
- Der Messwert bleibt rein lokal im Arbeitsspeicher und wird über `#live-voice-latenz` in `#live-voice-diagnose` (`frontend/index.html`) angezeigt — keine Übertragung und keine Speicherung.
- **Tests (simulierte Zeiten):** `frontend/tests/test_sprachzeit.js`.
