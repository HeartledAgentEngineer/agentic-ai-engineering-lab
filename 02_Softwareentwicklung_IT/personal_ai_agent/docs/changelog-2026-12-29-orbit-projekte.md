# Orbit am Handy: Projekte sehen (#867, Stufe 1)

Der Untertab „Kanban“ heißt jetzt „Projekte“. Oben steht eine Karte je Projekt, darunter wie bisher die Aufgaben und der Verlauf.

| Angabe | Quelle in OrbitDesk |
|---|---|
| Lage: wartet auf dich, arbeitet, frei oder begonnen ohne erkannten Agenten | `belegungen` in `orbitdesk_board` |
| Agent, letzter Schritt, seit wann | `belegungen` |
| Laufende Aufgabe, Zahl der offenen Aufgaben | `issues` |
| Prüfstand | `prs`, Feld `landung` |
| Wartende Chats, Limits | `orbitdesk_hinweise` |
| Limits in Prozent | `kontingente`, erscheint erst, wenn OrbitDesk es mitliefert (#765) |

- Wartende Projekte stehen oben, danach arbeitende.
- Solange der Bereich sichtbar ist, liest er alle 30 Sekunden neu.
- Ist der Stand von OrbitDesk veraltet oder mehrdeutig, nennt die Karte keinen Agenten.
- Sind wartende Chats nicht lesbar, steht das da. Es heißt nicht „nichts offen“.

## Statt einer leeren Fläche

Klappt die Verbindung nicht, nennt der Bereich den Grund und den nächsten Schritt. Neu unterschieden werden „Handy nicht zugelassen“
(HTTP 403) und „Schlüssel unbekannt“ (HTTP 401), auch im Orbi-Chat.

**Datenschutz:** Projekte und Hinweise mit geschützten Themen fehlen wie bisher.

**Offen:** Echte Daten kommen erst an, wenn OrbitDesk das Handy zulässt (#765). Bis dahin ist die Ansicht nur mit erfundenen Daten
geprüft. Fragen und Steuern (Stufe 2 und 3) sind nicht Teil dieser Änderung.
