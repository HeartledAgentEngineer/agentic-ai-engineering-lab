# Changelog: Wischen im Foto-Vollbild (12.11.2026, Sebastians Abend-Wunsch)

**Wunsch:** „Rechts und links wischen zum nächsten Bild — in der Vorauswahl
oder in der Gruppe, in der Person. Merken, wo man war. Am Ende wieder von
vorn."

## Was neu ist

- **Wischen (rechts/links) im Vollbild** blättert durch die Bilder:
  - **Erzählen/Anlass:** die Bilder des offenen Anlasses (aus
    `datei_kennungen`), Start an der Stelle des angetippten Bildes.
  - **Gruppe/Person (Katalog):** die Beispiele der offenen Ansicht (die drei
    Kachel-Listen — Gruppen-Detail, Person, Personenprofil).
  - Schneller Wisch nach **links = vorwärts**, nach **rechts = zurück**;
    am Ende geht es **wieder von vorn los** (Schleife).
- **Die Gesichter des Zielbildes** kommen leise vom Server (`bild-gesichter`) —
  die Rahmen passen also auch beim Geblätterten.
- **Beim Schließen** meldet das Vollbild das zuletzt gesehene Bild (`onClose`);
  die Ansicht dahinter springt dorthin — man landet also dort, wo man war.
- **Behutsam:** Ohne Liste (oder bei einem Bild) bleibt alles wie bisher — es
  gibt kein Wischen; das Ziehen von Rahmen löst es nicht aus (nur auf dem Bild
  selbst, schnell und deutlich horizontal).

## Belege

- `frontend/tests/test_wischen.js` (neu): Mechanik (Schleife, Richtung,
  Gesichter-Nachladen, Weitergabe), Anlass-Reihe, Katalog-Reihe — alle grün.
- Regression: `pytest tests/test_frontend_node.py -k 'wischen or vollbild or
  erzaehlen or gruppen or bild_editor'` → **24 passed**; `node --check` aller
  drei Dateien sauber. Cache-Bumps erzaehlen.js/`20261108C`, gruppen_quiz.js
  `20261108D`.

## Bekannte Grenze (ehrlich)

- Personenvorschläge tragen teils eine `bild_id` statt einer pCloud-Kennung —
  bei solchen Zielen kann das Bild beim Blättern leer bleiben (die Gesichter
  und die Ansicht stimmen trotzdem). Wird nachgezogen, wenn es auffällt.

## Offen

- Handy-Abnahme durch Sebastian (er ist die eigentliche Abnahme).
