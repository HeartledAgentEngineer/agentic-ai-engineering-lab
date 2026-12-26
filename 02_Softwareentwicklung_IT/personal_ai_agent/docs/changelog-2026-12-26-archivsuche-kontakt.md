# Changelog 26.12.2026: Archivsuche findet Chats nach Kontakt (#540)

## Problem

„Was habe ich mit X über Y geschrieben?“ durchsuchte alle Gespräche. Der Kontaktname steht im Chattitel, durchsucht wurde nur der Text. Fremde Chats, in denen der Name fällt, verdrängten den eigenen Chat. Der Ausschnitt zeigte immer die ersten 400 Zeichen, auch wenn das Suchwort weiter hinten stand.

## Was neu ist

- Das Werkzeug `archiv_suchen` hat das Feld `kontakt`. Gesucht wird dann nur in den Chats mit dieser Person oder Gruppe.
- `ArchivSuche.gespraeche_zu_kontakt` vergleicht an Wortgrenzen mit dem Titel („Jo“ ist nicht „Jolanda“). Ein exakter Name geht vor, Einzelchats gehen vor Gruppen.
- Der Filter wirkt im Volltext vor der Begrenzung und bei den Vektoren vor der Bestenauswahl.
- Mehrere passende Namen: Der Agent fragt nach. Kein passender Chat oder kein Index: Er sagt das, ohne still in fremden Chats zu suchen.
- Die automatische Vorabsuche im Chat erkennt „mit X geschrieben, gesprochen, gechattet“ und sucht nur dort. Bei mehreren passenden Namen nimmt sie alle, die Titel stehen dabei. Ohne Thema liefert sie die neuesten Abschnitte.
- Der Ausschnitt liegt dort, wo die meisten Suchwörter zusammenstehen. Treffer des Werkzeugs nennen den Chattitel.
- Die Erwähnungssuche sagt nicht mehr „kommt nicht vor“, wenn es einen eigenen Chat gibt.
- Suchfragen und Namen stehen nicht mehr im Protokoll der Archivsuche, nur noch Zahlen.

Ohne `kontakt` bleibt die Auswahl der Treffer gleich.

## Geprüft

- `backend/tests/test_archiv_kontakt.py`: 23 Tests mit erfundenem Mini-Index. Dazu die bestehenden Tests von Archiv und Werkzeugen, zusammen 284 bestanden, 1 übersprungen.

## Grenzen

- Am Handy mit echten Chats noch nicht geprüft.
- Chats mit dem Titel „WhatsApp mit unbekannt“ oder altem Namen findet der Filter nicht. Spitznamen und Absender in Gruppen kommen in späteren Stufen (#519).
- Zwei Personen mit genau gleichem Namen lassen sich am Titel nicht unterscheiden, es wird in beiden Chats gesucht.
