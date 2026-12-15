# Mini-Gesichter (unter 50 px) werden rausgefiltert — 11.11.2026

## Was

Zwei Stellen verstecken Mini-Gesichter jetzt konsequent — dieselbe 50-px-Regel,
die im Quiz schon seit dem 03.11.2026 gilt („Mini-Gesichter darunter fragt das
Quiz nie", F2):

1. **Neu-Erkennung** (`backend/app/services/bild_erkennen.py`): Gesichter, deren
   größte Kante im Erkennungsbild unter `gruppen_quiz.MIN_GESICHT_PX` (50 px)
   liegt, werden **nicht mehr als Vorschlag** aufgenommen; die Antwort meldet sie
   additiv als `uebersprungen`. (Das sind die blau gestrichelten „Vorschlag"-Kästchen
   im Bild-Editor.)
2. **Bild-Sicht** (`backend/app/services/gruppen_quiz.py`, `_bild_sicht`):
   erkannte Gesichter unter `MIN_GESICHT_PX` (Originalpixel, aus der Zuordnung)
   fehlen in `bild-gesichter` — also auch im Bild-Editor und im Erzählen.
   (Das sind die winzigen gelb gestrichelten „unbekannt"-Kästchen.)
   **Bewusst Einzelzugeordnete** (`gid` in den Einzelzuordnungen, z. B. „das ist Tim")
   und **selbst gezogene Rahmen** (`quelle = hand`) bleiben immer sichtbar; fehlende
   oder unlesbare Rahmen bleiben im Zweifel sichtbar. Die Daten selbst werden
   nicht verändert — es wird nur nicht mehr angezeigt.

## Warum

Befund Sebastian 11.11.2026 (Screenshot des Bild-Editors): „die Erkennung der
Gesichter mit 50x50 Pixeln rauszufiltern hat nicht funktioniert". Die 50-px-Regel
war nur im Quiz umgesetzt; „🔍 Neu erkennen" schlug Mini-Gesichter weiter vor,
und die Bild-Sicht zeigte winzige Kästchen (rund 20×20 px) aus früheren Läufen.

## Grenzen (bewusst)

- **Kein Neulauf der PC-Erkennung**: Mini-Gesichter können weiter in
  `gesicht_zuordnung.jsonl` stehen (Wurzel liegt am PC-Vektorisieren); angezeigt
  und vorgeschlagen werden sie nicht mehr.
- Die Schwelle der Neu-Erkennung gilt im Erkennungsbild (max. 1600 px, nie
  hochgerechnet) — mindestens so streng wie die 50 px im Original.

## Tests (11.11.2026)

- Neu: `test_bild_editor_b2.py::test_k_mini_gesichter_werden_nicht_vorgeschlagen`,
  `::test_k_grenze_50_px_bleibt_aufgenommen`;
  `test_bild_editor_b1.py::test_mini_gesichter_unter_50px_bleiben_versteckt`,
  `::test_hand_rahmen_bleibt_auch_klein_sichtbar`.
- Belege: thematisch breiter Lauf über alle Dateien mit Bezug zu
  `gesichter_auf_bild`/`bild_erkennen`/Sicht — **299 passed, 1 failed**. Der
  einzige Rote (`test_zuordnen_aus_fremdem_vorschlag_wirkt_ueberall_und_rueckgaengig`)
  zeigte den Grenzfall: ein bewusst zugeordnetes Mini-Gesicht fehlte — Anlass
  für die Ausnahme „Einzelzugeordnete bleiben sichtbar". Gezielter Nachlauf
  nach der Ausnahme (der Fall + `test_bild_editor_b1.py` + `test_bild_editor_b2.py`):
  **142 passed**. Die Beispielrahmen der b2-Fälle wurden auf ≥ 50 px angehoben
  (Absicht der Fälle unverändert — Mini-Fälle decken die neuen Tests ab).
