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

**Geprüft:** Aufbereitung mit dem echten Board am PC, Darstellung mit erfundenen Daten.

**Offen:** Am Handy kommen Daten erst an, wenn OrbitDesk es zulässt (#765).
Fragen und Steuern (Stufe 2 und 3) sind nicht Teil dieser Änderung.

## Arbeitsordner am Handy (#867)

Bei aktiver Belegung zeigt die Projektkarte unter dem eindeutigen Issue den kurzen Worktree-Namen an, wenn OrbitDesk ihn im normalen Board liefert. Bei mehrdeutiger Nummer, unbekanntem Repository, vollständigem Pfad oder reinem Technikauszug entfällt die Zeile. Keine neuen Zugriffsmöglichkeiten.

## Verbindungsverlust (#867)

Bei ausbleibender Verbindung oder veraltetem Board zeigen Projektkarten und Limits den Zusatz „Letzter Stand“. Die Karten verlieren die aktive Farbe. Eine erfolgreiche Aktualisierung stellt die normale Anzeige auch bei unverändertem Inhalt wieder her. Fehlt die Freigabe, nennt der Hinweis den Weg über Einstellungen → Handy am PC.
