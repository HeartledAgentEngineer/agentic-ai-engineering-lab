# Unabhaengige Abnahme- und Evaluations-Tests (`tests/abnahme/`)

Dieses Verzeichnis (sowie projektbezogene Pfade `<projekt>/tests/abnahme/`) trennt unabhaengige
Abnahmetests und Evaluations-Suites bewusst von den Projekt-Unit-Tests der Worker
(siehe Abschnitt *Ziele und Definition of Done (5-Satz-Vertrag)* in `AGENTS.md`).

## Zwei-Ebenen-Testarchitektur

| Ebene | Ort | Zweck & Verantwortung |
|---|---|---|
| **Worker-Unit-/Integrationstests** | `<projekt>/tests/` | Schnelle Entwicklungs- und Regressionstests, die der Worker waehrend der Umsetzung ergaenzt und pflegt. |
| **Unabhaengige Abnahme- & Eval-Tests** | `tests/abnahme/` oder `<projekt>/tests/abnahme/` | Vom Thinker/Master oder Menschen vorgegebene Akzeptanzkriterien, Golden Datasets und Qualitäts-Gates. |

## Arbeitsablauf

1. Thinker/Master oder Mensch formuliert Abnahmetests bzw. Evaluationsfaelle unter `tests/abnahme/` (zuerst rot / unabhängig vom Worker).
2. Worker setzt die Implementierung um, bis alle Unit- und Abnahmetests bestehen, ohne die Abnahmetests abzuschwaechen.
3. Im Pull Request prüft der Workflow `.github/workflows/abnahme-waechter.yml` (`Abnahme-Waechter ok`), ob Dateien unter `tests/abnahme/` oder die Waechterdateien selbst beruehrt wurden.

## Pflichtangabe bei berechtigten Aenderungen

Jede beruehrte Datei unter `tests/abnahme/` oder an den Waechterdateien erzeugt im PR automatisch eine Warnung
(`::warning`) samt Eintrag im Job-Summary. Ohne explizite Begruendung in der PR-Beschreibung bricht der Check
mit Exit `1` ab.

Wenn Thinker/Master oder Mensch eine Anpassung an Abnahmetests bewusst freigeben, muss die PR-Beschreibung
eine eigene Zeile in folgendem Format enthalten (mindestens 10 Nicht-Leerzeichen in der Begruendung; alternativ
auch `Abnahmetest-Änderung:` oder als `- `-Aufzaehlungspunkt):

```text
Abnahmetest-Aenderung: <Begruendung warum Abnahmetest oder Waechter angepasst wird>
```

## Dokumentierte Schutzwirkung & GitHub-Free-Grenze

- **Technischer Schutz bei unverändertem Workflow:** Job `waechter` laeuft auf einem isolierten Runner ohne
  PR-Testcode oder `pip install` und fuehrt ab dem ersten Merge ausschließlich die vertrauenswuerdige `BASIS`-Fassung
  von `.github/scripts/abnahme_waechter.py` via `python -I` aus. Job `skripte` testet `.github/scripts` auf einem
  zweiten Runner; `Abnahme-Waechter ok` wird nur gruen, wenn beide Jobs bestehen.
- **Plattformgrenze GitHub Free:** Bei privaten Repositories ohne Branch Protection und CODEOWNERS führt GitHub
  Actions bei `pull_request` die Workflow-YAML aus dem PR-Stand aus. Änderungen an
  `.github/workflows/abnahme-waechter.yml` werden deshalb zusaetzlich im unabhaengigen Pruefkreis (`pruefkreis.py`)
  und im menschlichen PR-Review geprüft.
