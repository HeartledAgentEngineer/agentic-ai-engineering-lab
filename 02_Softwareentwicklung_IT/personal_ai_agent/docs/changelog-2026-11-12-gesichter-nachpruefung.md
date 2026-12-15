# Changelog: Nachprüfung auffälliger Gesichter (12.11.2026)

**Befund Sebastian (11.11.):** „einige dieser komischen Gesichter … safe keine
Gesichter" — er wünschte sich einen Durchgang über den ganzen Bestand.

## Was neu ist

- `backend/app/services/gesichter_nachpruefung.py` +
  `GET /api/gruppen/nachpruefung?max_px=80&score_unter=0.7&grenze=400`:
  Kandidat = **klein** (längere Kante unter `max_px`) **und unsicher**
  (Score unter `score_unter`). Schwellen einstellbar, Foto/Video getrennt
  gezählt, größte Gruppen + Beispiele in der Antwort.
- **Nur lesend:** Es wird ausschließlich gelesen und gezählt — nichts geändert,
  nichts gelöscht. Aussortiert wird später nur auf Sebastians Wort, über den
  bestehenden **rückholbaren** Ausschluss-Weg (`ausschliessen`/`rueckgaengig`).

## Belege

- `backend/tests/test_gesichter_nachpruefung.py`: **7 passed** (synthetisch):
  Kandidaten-Logik, strenge Grenzen (exakt auf der Schwelle = kein Kandidat),
  unlesbare Maße zählen nicht, Video getrennt, Schwellen wirken, Vorschau
  ändert nichts, Route 200 + 422, fehlende Datei = ehrlicher Hinweis.
- **Echter Stichprobenlauf (nur lesend) auf dem Bestand, den die App liest**
  (30.830 Gesichter): klein 6.672 · unsicher 4.173 · **Kandidaten 1.944**
  (614 Fotos, 1.330 Videos). Größte Gruppe: `Person_013` mit 146.
  Beispiel: 20 px, Score 0,697.

## Offen (ehrlich)

- **Schwellenwahl und der scharfe Aussortier-Lauf sind Sebastians
  Entscheidung** — danach läuft alles rückholbar (nichts wird gelöscht).
- Die Sichtungs-Oberfläche (Knopf + Durchblättern der Kandidaten) folgt.
