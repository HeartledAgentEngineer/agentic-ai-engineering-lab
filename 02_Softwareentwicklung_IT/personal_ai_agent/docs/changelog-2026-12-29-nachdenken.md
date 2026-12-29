# 29.12.2026: Nachts über Gespräche nachdenken (#814, Teil 2)

Der Agent liest nachts ab drei Uhr, was Sebastian seit dem letzten Lauf im Chat geschrieben oder gesprochen hat, und merkt sich
daraus höchstens fünf dauerhafte Fakten. War das Handy nachts aus, holt er es beim nächsten Start nach.

- **Fundstelle:** Jeder neue Eintrag zeigt unter „Erinnerungen“, aus welcher Nachricht er stammt. Nennt das Modell keine gültige
  Nachricht oder teilt der Fakt kein tragendes Wort mit ihr, wird er verworfen. Das fängt grob Erfundenes ab, nicht jede
  falsche Deutung.
- **Überholtes:** Widerspricht ein neuer Fakt einem alten, kommt der alte in den Papierkorb und steht im Verlauf des neuen.
  Als wichtig markierte und zurückgeholte Einträge verschiebt der Nachtlauf nicht.
- **Nicht gelesen:** der Programmier-Chat, Text vom Handybildschirm und die Antworten des Agenten. Nur der Satz des Agenten direkt
  vor einer Nachricht geht mit, damit ein „Ja“ verständlich bleibt.
- **Grenzen:** ein Aufruf je Nacht mit höchstens 30.000 Zeichen Gespräch, bei Ausfall bis zu drei Versuche. Der Rest folgt in der
  nächsten Nacht. Der erste Lauf nimmt nur den letzten Tag.
- **Kosten:** stehen im Blatt „Erinnerungen“. Zugang ohne Speicherung, wie im Chat.
- **Ausschalten:** `NACHDENKEN_NACHTS=false` in der `.env`.

- **Protokoll:** Beim Speichern von Erinnerungen steht kein Inhalt mehr im Server-Protokoll, nur noch die Art.

**Gegenprüfung (Codex):** vier Einwände, alle behoben: Bei tagelangem Ausfall des Modells ging Text verloren, fast gleiche
Widersprüche umgingen Papierkorb und Schutz, Inhalte standen im Protokoll, unbrauchbare Antworten galten als Erfolg.

**Messung** mit elf erfundenen Nachrichten und dem echten Modell, drei Läufe: jedes Mal genau die vier richtigen Fakten, zwei davon
lösten den passenden alten Eintrag ab. Eine untergeschobene Anweisung und Tagesereignisse blieben draußen. Kosten je Lauf
höchstens 0,04 US-Cent.

**Offen:** Beleg mit echten Gesprächen am Handy; Teil 3 (Beziehungen) von #814.
