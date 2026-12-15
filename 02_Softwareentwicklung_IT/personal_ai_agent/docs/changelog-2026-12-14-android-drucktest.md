# Android-Drucktest prüft die tatsächliche Dateinamenregel

Der bisherige Test erwartete bei Umlauten eine Umschrift, für die es im Android-Druckcode keine Regel gibt. Die vorhandene Logik ersetzt unzulässige Zeichen durch Bindestriche, entfernt Bindestriche und Punkte am Rand und verwendet bei einem leeren Ergebnis den Standardnamen. Die korrigierte Erwartung prüft diese Regel, auch bei Sonderzeichen mitten im Namen und bei einem vollständig ungeeigneten Namen. Die produktive Dateinamenbereinigung bleibt unverändert.
