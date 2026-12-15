# Changelog: Mini-Gesichter auch in den Listen (12.11.2026)

**Befund Sebastian (11.11.):** In der „Alle Gesichter"-Liste und in der
Personensicht tauchten winzige, unleserliche Gesichts-Kästchen auf — er
erwartete, dass die viel zu kleinen Gesichter dort längst raus sind.

## Was neu ist

- Die 50-px-Regel gilt jetzt **überall**: auch die Listen
  (`gruppen_quiz.gesichter()` — „Alle Gesichter" eines Vorschlags — und
  `gesichter_person()` — alle Gesichter einer benannten Person) zeigen
  Mini-Gesichter (unter `MIN_GESICHT_PX`, Originalpixel) nicht mehr.
- Ein gemeinsamer Helfer `_mini_gesicht()` — eine Regel für Sicht, Quiz und
  Listen (vorher stand die Prüfung nur im Bild-Editor-Code).
- **Ausnahmen (wie gehabt):** bewusst Einzelzugeordnete (`gid in zug`) bleiben
  sichtbar; unlesbare oder fehlende Maße gelten NICHT als Mini.
- **Nichts wird gelöscht:** Es ändert sich nur die Anzeige/Zählung — die
  JSONL-Dateien bleiben unangetastet (per Test belegt). Die Gesamtzahlen in
  der App sinken entsprechend (das war so erwartet).

## Belege

- `test_gruppen_quiz.py`: **95 passed** — darunter 3 neue Tests
  (Listen verstecken Minis; ein Mini bleibt auch nach Rückgängig
  einer Zuordnung versteckt; Personensicht zeigt bewusst zugeordnete Minis).
- Breiter Lauf (8 Gesichts-Dateien: b1/b2/Video, Werkzeuge, Wege, Quiz,
  Personen, Rahmen): **303 passed**.
- Hinweis zur Testpflege: Mehrere Alt-Tests nutzten Mini-bboxen nur als
  Testdaten — sie prüfen jetzt mit normal großen Gesichtern ihre eigentlichen
  Wege; die Mini-Regel haben die neuen Tests.

## Datenschutz

Reine Anzeige-Logik; alles bleibt lokal.
