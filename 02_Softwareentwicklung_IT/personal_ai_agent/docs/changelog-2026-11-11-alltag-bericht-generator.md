# Alltagsbericht-Generator (S1-Neubau) — 11.11.2026

## Was

`backend/app/services/alltag_export.py` — eine **reine Funktion** `bericht_html(tage)`,
die aus drei oder sieben vollständigen Tagantworten des Alltagsprotokolls ein
eigenständiges, druckbares HTML erzeugt (Grundlage für den PDF-Weg am Handy):

- Tabellen je Tag: Zeitraum, Tätigkeit, Essen (🍽), Stimmung, Anspannung, Gefühle;
  Uhr-Sitzungen mit Dauer und Phasen (wenn bekannt).
- Zwei Inline-SVG-Grafiken: Verlauf Stimmung (1–5) + Anspannung (0–100) als
  Tagesmittel; Schlafdauer je Uhr-Sitzung (Nacht/Nickerchen farblich getrennt).
- Anhang mit den unveränderten Originalworten je Tag.
- Keine externen Assets, kein Script, nur Standardbibliothek; alle dynamischen
  Texte HTML-escaped.

## Warum

Der ursprüngliche S1-Baustein (vom 06.11.2026, Vertrag im Prüfkreis dokumentiert)
wurde beim Aufräumen des Scratch-Ordners entfernt. Dieser Neubau setzt denselben
geprüften Vertrag um: genau drei oder sieben vollständige Tagantworten
(`ok is True`), kanonische ISO-Daten, eindeutig, lückenlos; ehrliche Lücken
(„nicht erfasst"), kein erfundenes Datum bei reinen `HH:MM`-Uhrzeiten, keine
Mutation der Eingabe, kein Datei-/Netz-/Modellzugriff.

## Grenzen (bewusst, Stand dieses Schritts)

- Noch **keine Route und kein Knopf** in der App — der Generator ist der Kern;
  Route (`/api/alltag/bericht`) und PDF-Weg folgen als nächster Schritt.
- Keine eigene Schlafsummen-Rechnung: Es werden nur vorhandene Werte angezeigt.
- Keine KI-Interpretation: Der Bericht zeigt, was erfasst ist.

## Tests

`backend/tests/test_alltag_export.py` — 10 synthetische Prüfungen: Grundgerüst
3/7 Tage, Vertragsbrüche (Lücke, Doppel, zu wenige, nicht kanonisch, `ok` fehlt),
Escaping (inkl. Rohwert-Fallback), keine externen Assets, Messzahl-Regeln
(bool/NaN/Inf/Grenzen), Zeitstempel mit/ohne Offset, `HH:MM`-Hinweis,
Nickerchen/Phasen getrennt, keine Mutation der Eingabe.

Beleg 11.11.2026: `10 passed` (isolierter Lauf); Volllauf 6636 passed mit
einem belegten Zeitgrenzen-Flake (`test_tageslauf`, unter Volllast 12,3 s statt
< 10 s, isoliert 2× frisch grün — Härtung als eigener Arbeitspunkt notiert).
