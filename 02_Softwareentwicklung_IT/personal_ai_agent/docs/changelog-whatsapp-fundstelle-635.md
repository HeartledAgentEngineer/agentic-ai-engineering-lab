# WhatsApp-Bilder an Archivstellen (#635, Schritt 2a)

Beim schreibenden Handy-Import verbindet der Agent die Zuordnungsdatei aus Schritt 1 mit dem lokalen Suchindex. Der Probelauf schreibt keine Verweise. Ein erneuter Import kann auch vorhandene Nachrichten ergänzen. Das Original und die Ausgabe zum Weiterlesen erhalten bei eindeutiger Zuordnung das optionale Feld bild_fileid.

Eine reine Pfadübereinstimmung reicht nicht. Die geprüfte Zuordnung muss zur Chat- und Nachrichtenkennung, Zeit in Millisekunden und Richtung passen. Die Archivseite benötigt genau einen passenden Datensatz im aufgelösten Gespräch zur selben Zeit und mit derselben Rolle. Bei Mehrdeutigkeit bleibt das Feld aus. Der Abgleich überschreibt keine Nachrichtentexte.

Geprüft mit künstlichen Sicherungs- und Archivdaten. Die Anzeige mit Vorschau, Beschreibung und Personen sowie die Anlassvorschläge bleiben eigene Schritte. Kein Test mit persönlichen Daten.
