# Android-Kommunikationsmodus bei Orbi-Telefonaten

Der Telefonmodus fordert in der Android-Hülle den Medienmodus für Sprachgespräche an. Die Freigabe endet beim Auflegen, bei einem endgültigen Verbindungsverlust, bei einer fehlenden Mikrofon-API und beim Schließen des WebView-Kanals. Beim Seitenwechsel und am Ende der Activity schließt Android den Kanal selbst. Ein bereits laufender Telefon- oder VoIP-Modus wird nicht übernommen.

Nur die eigene Backend-Seite erhält den Nachrichtenport für Start und Ende. Die normale Chatfunktion und Browser ohne Android-Kanal nutzen ihren bisherigen Audioweg. Audioaufnahme und Wiedergabe bleiben in der WebView; diese Änderung stellt weder Core-Telecom noch eine neue native Audiokette bereit. Sie beweist keine akustische Echotrennung oder besondere Bluetooth-Routen. Der Echo-Schutz aus #377 bleibt aktiv.

Die vier Kotlin-Tests prüfen Übernahme, Freigabe, Vorrang anderer Anrufe und Ablehnung durch Android. Vier JavaScript-Tests prüfen die Verknüpfung mit dem Livegespräch. Akustische Abnahme: laute Ausgabe, leise Unterbrechung sowie Auflegen und Routenwechsel auf dem Handy und über Bluetooth.
