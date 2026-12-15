# Changelog: Nachtlauf-Fixes (12.11.2026, 01:45)

Zwei Befunde aus dem großen Prüflauf (6.686 bestanden, 5 rot) — beide echte
Zusammenhänge, keine Umgebungsfehler:

## 1. Video-Gesichter-Tests trafen die Mini-Grenze

`tests/test_gruppen_quiz_video.py` legt seine Test-Fotos mit einer bbox von
40 px an — die Listenregel „Mini-Gesichter unter 50 px ausblenden"
(Befund Sebastian 11.11.2026) filterte sie damit heraus; vier Tests waren rot.
Die Fixture ist jetzt realistisch groß (bbox über 50 px): die Tests prüfen
Video-Verhalten, kein Mini-Gesicht. Gleiche Klasse wie beim vorigen Fix der
`test_gruppen_quiz`-Fixtures (15d94ec). Ergebnis: **30 passed**.

## 2. `sonos.js` fehlte in der Ausliefer-Positivliste

Der Wächter `test_sicherheit_herkunft.py` prüft, dass jede in `index.html`
geladene Datei auch in `sicherheit.FRONTEND_DATEIEN` steht (sonst würde der
Server sie mit 404 verweigern — und der neue Tab bliebe am Handy stumm).
`sonos.js` ist eingetragen. Ergebnis: **Test grün**.

## Belege

- `pytest tests/test_gruppen_quiz_video.py` → 30 passed.
- `pytest tests/test_sicherheit_herkunft.py` → grün (nach Eintrag).
- Anschließend frischer Volllauf über die ganze Suite.
