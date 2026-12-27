# 2026-12-27: `mai-transcribe-1.5` durch `mai-transcribe-2.5` ersetzt (Issue #448)

## Problem
OpenRouter hat `microsoft/mai-transcribe-1.5` am 22.12.2026 abgeschaltet (HTTP 404). In `backend/app/services/llm_service.py` (`TRANSCRIBE_MODELS`) stand es als zweites Glied hinter `microsoft/mai-transcribe-2` und fiel als Ausweichweg aus.

## Änderung
- `backend/app/services/llm_service.py`: `TRANSCRIBE_MODELS` nutzt jetzt `microsoft/mai-transcribe-2` → `microsoft/mai-transcribe-2.5` (ZDR, 0,10 $/h) → `openai/whisper-large-v3` (mit `language="de"` und `WHISPER_VOKABULAR`). Kommentar und Docstring nachgezogen.
- `backend/app/router/transcribe.py`: Modul-Docstring aktualisiert.
- `backend/tests/test_spracheingabe.py`: `test_erkennungswege_haben_einen_rueckfall()` prüft `microsoft/mai-transcribe-2.5` an Position 2 und stellt sicher, dass das abgeschaltete `microsoft/mai-transcribe-1.5` nicht mehr enthalten ist.
- `CLAUDE.md`: Architekturzeile und Änderungsprotokoll nachgezogen.
