# Wann darf ein Projekttest ausfallen?

Die acht projektbezogenen Sammelprüfungen im Lab verlangen eine erfolgreiche
Dateiprüfung mit eindeutigem Ergebnis. Fehlt der Wert oder ist er ungültig,
schlägt die Sammelprüfung fehl.

| Betroffen | Zulässiges Testergebnis |
| --- | --- |
| `true` | `success` |
| `false` | `success` oder `skipped` |

## Lokal prüfen

Python mit pytest und PyYAML sowie Bash werden benötigt. Im Stamm eines
vertrauenswürdigen Klons ausführen, da der Test die Bash-Befehle aus den
Workflow-Dateien startet.

```bash
python -m pytest -q tests/test_lab_ci_relevanz.py
```

Der Test prüft 60 Kombinationen pro Workflow mit synthetischen Ergebnissen.
Die GitHub-Ereignisse und die Dateiauswahl selbst sind nicht Teil des Tests.