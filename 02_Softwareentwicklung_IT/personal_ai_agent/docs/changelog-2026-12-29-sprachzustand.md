# 29.12.2026: Im Sprachmodus immer sehen, was Orbi gerade tut (#795)

**Anlass:** Im Sprachgespräch war nicht zu sehen, ob die Frage angekommen ist. Sie wurde deshalb zweimal gestellt.

**Ursachen**
- Nach einem Zwischensatz wie „Ich schaue nach“ zeigte die App wieder Bereitschaft, obwohl die Antwort noch ausstand.
- Ein kurzes Geräusch beim Nachdenken setzte die Anzeige ebenfalls zurück.
- Die vorige Antwort verdeckte die neu erkannte Frage.
- Wer beim Nachdenken sprach, brach die Arbeit ab. Dafür genügten 200 ms Lautstärke.

**Neu in der Anzeige** (Chat und Telefonmodus, auch nach „Hey Orbi“)
- Der Zustand steht groß und auf Deutsch da: Hört zu, Hört dich, Versteht dich, Denkt nach mit Sekunden, Spricht.
- Die erkannte Frage erscheint sofort in einer eigenen Zeile, noch vor der Antwort.

**Neu im Ablauf** (`backend/app/services/voice_session.py`)
- Spricht jemand beim Nachdenken, arbeitet Orbi weiter und versteht zuerst den Wortlaut. Die Antwort wartet so lange,
  höchstens zwölf Sekunden.
- Dieselbe Frage startet keinen zweiten Lauf. Verglichen wird Wort für Wort ohne Füllwörter, damit „morgen“ statt „heute“
  eine neue Frage bleibt.
- Eine andere Frage oder „Stopp“ löst die alte ab. Das dauert jetzt etwas länger als vorher, weil erst der Satz zu Ende
  gehört wird. Der Knopf ✋ bricht weiter sofort ab.
- Während Orbi spricht, bleibt das Unterbrechen wie bisher.

**Bibliotheks-Check:** Eigene Ablauflogik im vorhandenen Sprachgespräch, keine neue Abhängigkeit.

**Nachweis:** `backend/tests/test_voice_nachfrage.py`, `frontend/tests/test_sprachzustand.js`, Bilder mit echtem Chromium.
Alles erfunden. **Noch offen:** Probe am Handy.
