# Umbenannte Chats und Spitznamen in der Archivsuche (#626)

**Vorher:** Die Kontaktsuche kannte nur den ersten Titel eines WhatsApp-Chats. Nach einer Umbenennung fand sie ihn unter dem neuen Namen nicht, Spitznamen aus den Personenprofilen kannte sie gar nicht.

**Jetzt**
- Der WhatsApp-Import merkt sich spätere Titel in `whatsapp_kennungen.json`, den heutigen zuletzt. `archiv_index_bauen.py`, `archiv_index_ergaenzen.py` und `archiv_nachpflege.py` legen sie im Index unter `meta.chat_namen` ab. Fehlt die Merkdatei, wie am Handy, bleibt der Eintrag im Index stehen.
- `ArchivSuche.gespraeche_zu_kontakt` findet einen Chat unter jedem seiner Namen. Wer heute genau so heißt, geht vor.
- Heißt heute niemand genau so, zählen auch Spitznamen aus den Personenprofilen, in genauer Schreibweise. Auch ein früherer Chatname verdeckt keinen Spitznamen. Kommen mehrere Personen infrage, fragt Orbi nach, auch wenn eine davon keinen Chat hat.
- Steht der Chat im Archiv unter einem früheren Namen, bekommt Orbi dazu einen Hinweis.

**Grenzen:** Neue Namen erscheinen erst nach Import, Index-Lauf und Übertragung des Index aufs Handy. Nachrichten und Titel im Archiv werden nicht umgeschrieben. Zwei Chats mit demselben heutigen Namen durchsucht die Kontaktsuche wie bisher gemeinsam.

Geprüft mit `backend/tests/test_archiv_chat_namen.py` und erfundenen Daten.
