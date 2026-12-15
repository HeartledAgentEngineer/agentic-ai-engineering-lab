# Changelog 22.11.2026 – KI-Geschichte bindet Ort und Personen je Bild ein

## Wunsch
Sebastian: Der Ort soll richtig in die Anlassgeschichte, mit allgemein bekanntem Ortswissen
(Entscheidung „Ortswissen erlaubt“). Die Orte je Bild aus dem Kartenabgleich
(Sehenswürdigkeiten, bekannte Orte, Restaurants) sollen genutzt werden, und die Geschichte
soll auf die benannten Personen der einzelnen Bilder eingehen.
Freigabe „Ort im Klartext“: Stadt, Sehenswürdigkeit oder Restaurant aus dem Kartenabgleich
(ohne Adresse, ohne Koordinaten) gehen unmaskiert über OpenRouter (ZDR). Personennamen bleiben maskiert.

## Befund vorher
- Der Ort ging nur maskiert (`[LOC_01]`) an das Modell, also ohne Ortswissen.
- Das Modell bekam nur die drei häufigsten Ortsnamen und eine Namensliste für alle Bilder
  zusammen. Es erfuhr nicht, wer auf welchem Bild ist und wo es aufgenommen wurde.

## Änderung
- `backend/app/services/geschichte_erzaehlen_ki.py`
  - `baue_nachricht(..., bilder=None)`: Jedes Bild wird eine Zeile
    „Szene (Ort: …; zu sehen: …)“. Ohne `bilder` bleibt es beim bisherigen Weg.
  - Neue Regel, wenn ein Ort da ist: Allgemein bekanntes, gesichertes Ortswissen ist erlaubt,
    höchstens zwei Sätze und keine erfundenen Erlebnisse. Ohne Ort fehlt die Regel.
  - Neue Regel, wenn Bilder Personen haben: Die Geschichte geht auf die Personen der einzelnen Bilder ein.
  - `SYSTEM_PROMPT`: Ausnahme für Ortswissen, wenn die Nachricht es erlaubt.
    Platzhalter wie `[PERSON_01]` bleiben unverändert.
  - `erzaehle_geschichte(..., bilder=None)`: Der PII-Schild maskiert alle Personen, auch die
    aus den Bildern. Der Ort wird nicht mehr maskiert.
- `backend/app/services/erzaehl_service.py`
  - `_ort_text`: Ort eines Bildes als „Landmarke (Art), Ort“.
  - `_bilder_fuer_geschichte`: je Bild Szene (eingedeutscht), Ort und Namen in Dateireihenfolge.
    Bilder ohne jede Angabe fallen weg, höchstens 24.
  - `_erzaehle_text(..., bilder=None)` gibt `bilder` nur an das KI-Modell weiter;
    die Vorlage bleibt unverändert.
  - `anlass_geschichte_generieren` und `oberanlass_geschichte_generieren` bauen die Liste je Bild
    aus `bilder_info` (Kartenabgleich) und `gruppen_quiz.personen_auf_bildern`.
    Gibt der Aufrufer eigene `beschreibungen` mit, wird bei der Anlassgeschichte keine Liste je Bild gebaut.
- Bild-Geschichte (ein einzelnes Bild): bekommt keine Liste je Bild. Weil der Schild den
  Ort nicht mehr maskiert, geht auch hier der Ort im Klartext raus (gleiche Freigabe).
  Neu: Der Ort aus dem Kartenabgleich wird über `_ort_text` lesbar gemacht. Vorher ging der
  rohe Datensatz als `str(dict)` an das Modell (Prüfbefund Hermes, 22.11.2026).
- Docstrings in `geschichte_erzaehlen_ki.py` (Modulkopf, `baue_schild`) sagen jetzt,
  dass der Ort im Klartext rausgeht.
- Bekanntes Restrisiko (bestand schon vorher): Ein Name, der nur im Text einer Bildbeschreibung
  steht und keiner Person zugeordnet ist, wird nicht maskiert.

## Tests
- Neu: `backend/tests/test_geschichte_ort_personen.py` (9; vor der Änderung 5 von 6 rot).
- Angepasst: `test_geschichte_erzaehlen_ki.py` – Der Maskierungstest prüft jetzt
  „Namen maskiert, Ort im Klartext“ (vorher: Ort maskiert). Das folgt der Freigabe oben.
- Geschichten-, Erzähl- und Anlass-Tests zusammen: 235 grün.

## Basis
Liegt auf `fix/erzaehler-perspektive` (PR #137) auf.
