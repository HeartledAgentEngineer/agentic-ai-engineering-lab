# Instagram-Neuigkeiten für Orbi · Entscheidung zu #63

Stand 29.12.2026 · Recherche, keine Aktivierung

**Empfehlung:** Orbi sollte Berichte aus mehreren Quellen annehmen können. Zuerst einen manuell geteilten Bericht vorsehen. Muse kommt als optionaler Lieferant infrage, sobald der konkrete Versandweg belegt ist. Keinen automatischen Abruf des privaten Instagram-Feeds einplanen.

## Was die offiziellen Schnittstellen leisten

- [Metas Instagram-API](https://www.postman.com/meta/instagram/documentation/6yqw8pt/instagram-api) beschreibt Funktionen für professionelle Konten. Der Weg über Facebook Login schließt private Konten ausdrücklich aus. Für den persönlichen Startfeed, die Storys aller abonnierten Konten oder die vollständige Benachrichtigungsliste ist dort kein geeigneter Zugriff belegt. Ein Kontowechsel allein löst das Problem daher nicht. Für eigene professionelle Inhalte kann ein direkter, autorisierter Abruf später sinnvoll sein.
- [Muse-Konnektoren](https://platform.muse.ai/docs) erlauben Muse, angebotene Werkzeuge über OpenAPI oder MCP aufzurufen. Daraus folgt kein Leserecht für Orbi auf Muse oder Instagram. Ein einzelner Berichtseingang über HTTPS wäre ausreichend. Ob eine geplante Muse-Aufgabe diesen beim konkreten Konto unbeaufsichtigt aufrufen darf, bleibt offen. Sensible Schreibaktionen erfordern jedes Mal Bestätigung. Keine dauerhafte Freigabe voraussetzen.
- [Meta zur automatisierten Datenerhebung](https://about.fb.com/news/2021/04/how-we-combat-scraping/) verlangt eine vorherige Erlaubnis. Die [Instagram-Nutzungsbedingungen](https://help.instagram.com/581066165581870) waren beim Abruf nicht zugänglich. Vor einem Pilotbetrieb die aktuellen Bedingungen für den konkreten Zugriff prüfen. Bis dahin kein Scraping, kein automatisiertes Auslesen angemeldeter Sitzungen und keine Weitergabe von Cookies.

## Wie der Router aus Playground #420 damit umgehen sollte

1. Ein Quelladapter übergibt Berichts-ID, Datum, Zusammenfassung und einzelne Hinweise mit Thema, Band und Link. Import und Muse liefern dasselbe Format. Orbi erkennt Wiederholungen anhand von Quelle und ID. Bei geändertem Inhalt unter derselben ID meldet Orbi einen Konflikt.
2. Der Router behandelt den Bericht als Daten. Er führt keine Anweisungen aus dem Bericht aus. Orbi hält die lokale Kopie und die Aufgabenliste unabhängig vom Anbieter. Die ursprüngliche Auswertung bei Muse bleibt von Meta abhängig.
3. Beispiel: Aus einem angekündigten Vorverkauf entsteht ein Entwurf mit Quelle, Zeitpunkt und Zeitzone. Fehlt die Uhrzeit, bleibt sie offen. Erst nach Bestätigung wird daraus eine Erinnerung. Wiederholungen brauchen eine eigene, widerrufbare Freigabe. Kein dauerhafter Hintergrundauftrag allein durch den Import.

**Nächster freizugebender Versuch:** Einen erfundenen Bericht zweimal zustellen. Erwartet werden eine Quittung je Versuch, ein gespeicherter Bericht und höchstens ein Entwurf. Ohne Bestätigung entstehen weder Termin noch Versand. Wenn Muse die Zustellung nicht unterstützt, bleibt der manuelle Import nutzbar. Kein öffentlich erreichbarer Zugang zum gesamten Agenten.
