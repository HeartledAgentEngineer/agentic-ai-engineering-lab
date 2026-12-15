# Changelog 15.11.2026 — Aus dem Anlass heraus: zu einem anderen hinzufügen

**Auslöser (Sebastian, 15.11.):** „Ich möchte in einen Anlass, der schon
existiert, reingehen und sagen: zu einem anderen Anlass hinzufügen — und dann
wird dadurch ein Oberanlass kreiert, und der vorige Anlass ist ein Teilanlass
des neuen Oberanlasses."

## Was gebaut ist

In der Steuerleiste eines geöffneten Anlasses steht **„➕ Zu einem anderen
Anlass"**:

1. Antippen zeigt die Liste der anderen Anlässe (die geladenen, mit Suche nicht
   nötig für den Alltag — die Auswahl bleibt oben offen, scrollbar).
2. Antippen eines Ziels — dann passiert genau eines:
   - **Beide schon zusammen:** ehrliche Meldung, nichts wird verändert.
   - **Einer der beiden hat schon einen Oberanlass:** der andere wird dort
     aufgenommen (ohne Doppelte).
   - **Keiner hat einen:** es wird **ein Oberanlass mit dem Namen des
     Ziel-Anlasses** angelegt — der Ziel-Anlass zuerst, der geöffnete Anlass
     als Teilanlass darin. Genau Sebastians Bild.
3. Die Rückmeldung nennt das Ergebnis klar („Oberanlass ‚X' angelegt — dieser
   Anlass ist jetzt ein Teilanlass darin.").

Alles über die bestehende append-only Route (`/api/erzaehlen/anlassgruppen`) —
kein Backend-Umbau, nichts geht verloren.

## Tests (belegt)

`frontend/tests/test_anlassgruppen.js` +6 Prüfungen (Knopf, Overlay, Öffnen
filtert den eigenen Anlass, neuer Oberanlass trägt den Ziel-Namen, Erweitern
ohne Doppelte, „schon zusammen" erkannt).
Lauf: `pytest tests/test_frontend_node.py -q` → **88 passed**.
Cache-Bumps: `erzaehlen.js?v=20261116G`, `style.css?v=20261116F`.
