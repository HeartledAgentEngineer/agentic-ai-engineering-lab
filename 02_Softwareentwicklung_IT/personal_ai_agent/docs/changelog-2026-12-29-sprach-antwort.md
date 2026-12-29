# Sprachassistent: immer eine Antwort, Websuche, klare Ansage (#875)

## Ursachen

1. **Verstummt nach „Ich schaue nach“:** Nach drei Werkzeugrunden musste das Modell antworten, lieferte aber in 5 von 24 Messläufen
   leeren Text. Der Zug endete dann still. Auch Fehler im Ablauf blieben unhörbar. Außerdem verwarf ein Geräusch während der Ansage
   die ganze Frage.
2. **„Kein Zugriff auf Websuche“:** Der Schalter „Web“ kam nie beim Sprachgespräch an. Das Werkzeug war dort nur ein Platzhalter.
3. **Immer „Erinnerungen“:** Eine feste Ansage stand für sieben verschiedene Werkzeuge.

## Jetzt

- **Ansage mit Frage und Werkzeug:** „Ich suche in deinen Chats nach ‚Zelten am See‘ und schaue in deinen Kalender.“ Sie entsteht aus
  dem Werkzeugaufruf (`services/sprach_ansage.py`), ohne weiteren Modellaufruf und damit ohne Wartezeit.
- **Websuche folgt dem Schalter „Web“**, auch beim Umschalten im Gespräch. „Web an“ und „Web auto“ wirken im Gespräch gleich: Orbi sucht,
  wenn die Frage es braucht. Der Namensschutz ist derselbe wie im Chat. Ist die Suche aus, nennt Orbi den Knopf.
- **Nie Stille:** Bis zu fünf Werkzeugrunden, danach eine Schlussantwort mit klarem Auftrag. Bleibt der Text leer, fasst der Agent einmal
  nach und sagt sonst offen, dass keine Antwort zustande kam. Ein Werkzeug darf höchstens 40 Sekunden dauern, nach 9 Sekunden kommt
  „Das dauert noch einen Moment.“
- **Geräusche** während des Nachschlagens brechen die Frage nicht mehr ab. Der Stopp-Knopf bricht weiter sofort ab.

## Messung

Echtes Modell, erfundene Fragen und Fundstellen: 36 von 36 Gesprächen mit Antwort. Schlussantwort: vorher 5 von 24 leer, nachher 0 von 24.

**Offen:** Probe am Handy mit echten Daten.
