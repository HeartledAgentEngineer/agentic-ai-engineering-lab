# Zurück-Taste schließt auch Fenster (#607)

Zurück schließt jetzt immer das oberste offene Fenster. Darunter kommt der Bereich, dann der Chat. Erst aus dem Chat verlässt Zurück die App. Bisher galt das nur für Seitenmenü und Bereiche (#591).

**Fenster mit eigenem Schritt:** Chatliste, Gedächtnis, Selbsttest, Modellauswahl, Bericht-Vorschau, Telefonmodus (Zurück legt auf), Foto-Großansicht, Foto-Editor mit Personensuche und Beschreibung, Referenzen, Personen-Katalog, Kontextmenü einer Nachricht. In „Bekannte“ führen Person, „Alle Gesichter“ und Gruppendetail zuerst eine Ebene höher.

**Umsetzung in `frontend/app.js`:** `fensterQuellen` nennt die festen Fenster mit ihrem Schließen-Knopf. Zur Laufzeit gebaute melden sich mit `zurueckFenster(element, schliessen)` an. Ein `MutationObserver` erkennt Öffnen und Schließen, `verlaufAbgleichen()` hält die Zahl der Verlaufseinträge passend. Zurück wirkt immer wie das ✕ des Fensters. Erzählen führt seine Ebenen weiter selbst.

**Dabei behoben:** In der Bericht-Vorschau reagierte kein Knopf (✕, PDF, pCloud, Korrigieren), weil sie in `index.html` hinter den Skripten stand. Sie steht jetzt davor.

Geprüft mit `frontend/tests/test_zurueck_bereiche.js` und im Browser. Am Handy noch nicht getestet.
