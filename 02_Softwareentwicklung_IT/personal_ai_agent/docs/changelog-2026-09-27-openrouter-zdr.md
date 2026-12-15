# OpenRouter und Zero Data Retention

## Technische Erkenntnisse vom 27. September 2026

Für die Entscheidung über einen Modellaufruf sind mehrere Fragen getrennt zu prüfen.

- Welche Anbieter und Modelle kommen für die Anfrage infrage?
- Welche Vorgaben gelten für Datenregion und Aufbewahrung?
- Werden Eingaben oder Antworten über zusätzliche Protokollierung gespeichert?

Ein erfolgreicher API-Aufruf allein belegt keinen Ausschluss der Inhaltsaufbewahrung. Für sensible Eingaben muss der gewählte Übertragungsweg vorab geprüft werden. Fehlt der Nachweis, bleibt der Aufruf gesperrt.

## Prüfung mit synthetischen Daten

1. Die aktuell wirksamen Regeln für Arbeitsbereich und Schlüssel kontrollieren.
2. Eine erfundene Eingabe mit expliziter ZDR-Anforderung testen.
3. Den tatsächlich verwendeten Anbieter und die Protokollierung prüfen. Auch den Fehlerfall ohne passenden Anbieter testen.
4. Nur das Ergebnis und die geprüften technischen Bedingungen dokumentieren.

Diese öffentliche Fassung lässt Kontoangaben, Nutzungswerte und Antworten der Verwaltungs-API weg. Sie dokumentiert keine aktuelle Freigabe.
