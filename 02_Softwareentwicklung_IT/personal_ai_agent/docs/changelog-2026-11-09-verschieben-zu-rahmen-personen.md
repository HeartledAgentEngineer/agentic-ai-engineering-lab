# Changelog 09.11.2026: Gesichter zu per Rahmen angelegten Personen verschieben

## Vorher
Eine Person, die in den Anlässen per Rahmen neu angelegt wurde, stand nicht in der Namensliste. Auch mit Namen lehnte `zuordnen` sie ab („noch nicht benannt“), weil sie keine benannte Gruppe hat.

## Jetzt
- `_namen_mit_rahmen` nimmt solche Personen in Namensliste und Suche auf.
- `zuordnen` gibt das Gesicht einer solchen Person über die Bildkorrekturen, wie der Bild-Editor. Rückgängig wirkt in einem Schritt, auch über mehrere Bilder.
- Bei der bisherigen Person verschwindet das Gesicht aus „Alle Gesichter“, in der Bildersicht trägt es den neuen Namen. Auch die Zahlen auf ihrer Karte und in der Personenliste zählen es nicht mehr mit (`_zu_rahmen_verschoben`, Fund der Hermes-Prüfung).

## Warum keine feste Zuordnung
Eine feste Zuordnung ohne benannte Gruppe bricht den Gruppierlauf am PC ab („kein bestätigtes Ziel“). Ein Ausschluss aus der alten Gruppe würde das Gesicht aus der Bildersicht entfernen. Beides wird hier nicht geschrieben.

## Grenzen
- Die Zuordnung gilt nur am Handy und fließt nicht in den Gruppierlauf am PC ein, solange die Person keine benannte Gruppe hat.
- Nur Foto-Gesichter aus einem Vorschlag lassen sich so verschieben, Video-Gesichter noch nicht.
- „Alle Gesichter“ gibt es für diese Personen noch nicht. Ihre Karte zeigt die Rahmen als Beispiele.

## Prüfung
`backend/tests/test_zuordnen_rahmen_person.py` mit erfundenen Namen und Rahmen.
