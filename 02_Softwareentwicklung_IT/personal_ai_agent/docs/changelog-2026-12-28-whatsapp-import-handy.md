# Neue WhatsApp-Nachrichten am Handy ins Archiv holen (28.12.2026, Issue #519, Stufe 6)

`tools/handy/whatsapp_importieren.py` entschlüsselt die lokale WhatsApp-Sicherung im Arbeitsspeicher und hängt an den Suchindex an, was dort noch fehlt. Der PC wird nicht gebraucht.

**Aufruf** (Termux, Projektordner `personal_ai_agent`)

    pkg install python-cryptography                                            # einmalig
    python -B tools/handy/whatsapp_sicherung_lesen.py --schluessel-ablegen     # einmalig
    python -B tools/handy/whatsapp_importieren.py                              # Probelauf, zeigt nur Zahlen
    python -B tools/handy/whatsapp_importieren.py --schreiben

**Ablauf**
- Verglichen wird mit den Nachrichten im Index selbst, mit denselben Regeln wie beim Import am PC. Ein zweiter Lauf findet nichts Neues.
- Bekannte Chats bleiben ein Gespräch, auch nach Umbenennung. Chats ohne sicheren Beleg werden nicht übernommen, nur gezählt.
- Namen kommen aus `kontakte.json`, sonst aus dem WhatsApp-Anzeigenamen. Gruppenmitglieder (#636) werden mit eingelesen.
- Neue Nachrichten werden zu Abschnitten von höchstens etwa 1.500 Zeichen gebündelt, getrennt bei mehr als 12 Stunden Pause. Eine einzelne längere Nachricht bleibt ganz.

**Schutz**
- Kein Netz, keine Vektoren und keine Vormerkung dafür. Neue WhatsApp-Texte findet die Suche deshalb nur über den Wortlaut.
- Eine Transaktion: Bricht der Lauf ab, gilt der alte Stand. Vorhandenes wird nie geändert. Die Nummern jedes Laufs stehen in `meta` unter `whatsapp_importe`.
- Ausgabe nur Zahlen und Tage. Neben dem Index entsteht `whatsapp_kennungen.json` ohne Telefonnummern.

**Auch am PC geändert** (`backend/scripts/whatsapp_db_import.py`): Lädt WhatsApp einen Anhang nach oder löscht ihn, ändert sich nur der Dateiname im Platzhalter. Das zählt nicht mehr als neue Nachricht.

**Grenzen**
- Zusatzdateien (`msgstore-increment…`) werden nur gezählt. Liegt das Neueste dort, fehlt es noch. Mehrteilige Sicherungen lehnt das Werkzeug ab.
- Eine nachträglich bearbeitete Nachricht steht mit altem und neuem Wortlaut im Archiv. Für eine später gelöschte bleibt der alte Text, der Löschhinweis kommt dazu.
- Der tägliche Lauf ist nicht eingeschaltet (Stufe 7, eigenes Go).
- Nur mit erfundenen Daten geprüft, an der echten Sicherung noch nicht gelaufen.

**Bibliothek:** `cryptography` wie beim Lesewerkzeug, sonst Standardbibliothek und vorhandene Bausteine.

Tests: `backend/tests/test_whatsapp_index_import.py`.
