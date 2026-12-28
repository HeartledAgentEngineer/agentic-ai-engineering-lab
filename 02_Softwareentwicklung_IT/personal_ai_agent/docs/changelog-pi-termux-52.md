# Pi in Termux im Coding-Faden (#52)

Ziel ist ein technischer Vorschlag bei ausgeschaltetem PC. Pi läuft am Handy, der Modellaufruf braucht Internet.
Voraussetzungen sind Bash, Python, Pi mit den in termux/pi-fix.sh genannten Schaltern und der bestehende OpenRouter-Zugang.
PI_FIX_MODEL in der lokalen Backend-Konfiguration auf eine bei OpenRouter verfügbare Modell-ID setzen, dann das Backend neu starten. Leer deaktiviert Pi.
Beispiel im Coding-Faden: /pi Zeige für die Python-Funktion def doppelt(x): return x + 2 eine Korrektur mit Test.
Erwartet wird ein kurzer Vorschlag im selben Faden. Nur den ausdrücklich eingegebenen technischen Text verwenden, keine privaten Angaben. Kein automatischer Dateizugriff durch Modellwerkzeuge, kein Anwenden, Commit oder Push.

## Prüfgrenzen

Anhänge, erzwungene Speicherungssperre und PC-Ziel werden für diesen Weg abgewiesen. Die lokale Chatablage bleibt bestehen.
Die automatische Prüfung verwendet einen Pi-Ersatz ohne Netzzugriff. Ein echter Termux-Lauf mit freigegebenem Modell steht aus.
