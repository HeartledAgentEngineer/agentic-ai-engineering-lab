# Sprachtests unter Windows

Der simulierte Sprachaufruf setzt nur seinen eigenen Testschlüssel. Ein Regressionstest
prüft mit einem synthetischen leeren Git-Eintrag, dass spätere Git-Prozesse nach dem
Sprachtest weiterhin dieselbe Konfiguration lesen können.

Prüfung im OrbitDesk-Ordner mit der Projektumgebung:

```powershell
python -m pytest -q tests/test_sprach_agent.py tests/test_toter_vorbesitzer.py
```
