# Git-Prüfungen im Lab

Prüfe in jedem frischen Klon zuerst die Skripte in `.githooks` und einen eventuell
vorhandenen Wert mit `git config --show-origin --get core.hooksPath`.
Kläre abweichende Einstellungen vor der Aktivierung. Die lokale Einstellung
gilt auch für verknüpfte Arbeitsordner desselben Klons.

```bash
git config --local core.hooksPath .githooks
git config --get core.hooksPath
git ls-files -s .githooks/pre-commit .githooks/commit-msg .githooks/pre-push
```

Erwartet werden `.githooks` und dreimal `100755`. Git braucht für die Skripte
Bash. Die Projektprüfungen können weitere Werkzeuge voraussetzen.

Vor dem Push prüft Git die Herkunft der Commits für die Zielnamen
`agentic-engineering-lab` und `agentic-ai-engineering-lab`.
Großschreibung, die Endung `.git` und abschließende Schrägstriche sind optional.
Andere Zielnamen und Aliasse fallen außerhalb dieser Prüfung. Lokale Hooks
können umgangen werden. Sie ersetzen weder die Prüfung auf vertrauliche
Inhalte noch die Freigabe auf GitHub.

Lokaler Test mit Python, pytest, Git und Bash aus dem Repository-Stamm

```bash
python -m pytest -q werkzeuge/tests/test_lab_ahnen_schranke.py
```
