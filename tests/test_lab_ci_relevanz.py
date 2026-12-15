"""Lokale Prüfung der tatsächlichen Sammelprüfungen im Lab."""
import itertools
import shlex
import subprocess
from pathlib import Path

import pytest
import yaml

WORKFLOWS = [
    "azure-free", "concertify", "document-automation", "examtrainer",
    "githooks", "orbitdesk", "readfree", "shotreader", "typefree",
]
CASES = list(itertools.product(
    ["success", "failure", "cancelled"],
    ["true", "false", "", "invalid"],
    ["success", "skipped", "failure", "cancelled", ""],
))


@pytest.mark.parametrize("workflow", WORKFLOWS)
def test_lab_ci_relevanz(workflow, tmp_path):
    path = Path(__file__).resolve().parents[1] / ".github/workflows" / f"{workflow}.yml"
    jobs = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)["jobs"]
    job, = [j for j in jobs.values() if "changes" in j.get("needs", [])
            and j.get("name", "").endswith(" ok")]
    assert job["if"] == "always()"
    step = job["steps"][-1]
    assert step["env"]["RELEVANT"] == "${{ needs.changes.outputs.relevant }}"
    assert step["env"]["CHANGES"] == "${{ needs.changes.result }}"
    dependency, = set(job["needs"]) - {"changes"}
    assert step["env"]["TEST"] == "${{ needs." + dependency + ".result }}"
    # Ein Bash-Prozess pro Workflow, jede Kombination in einer eigenen Subshell.
    commands = []
    expected = []
    for changes, relevant, test in CASES:
        values = shlex.join([changes, relevant, test])
        commands.append(
            f"(set -e; set -- {values}; export CHANGES=$1 RELEVANT=$2 TEST=$3\n"
            + step["run"] + '\n) >/dev/null 2>&1\necho "$?"'
        )
        allowed = changes == "success" and (
            (relevant == "true" and test == "success")
            or (relevant == "false" and test in {"success", "skipped"})
        )
        expected.append("0" if allowed else "1")
    result = subprocess.run(
        ["bash", "--noprofile", "--norc"], input="\n".join(commands) + "\n",
        cwd=tmp_path, text=True, capture_output=True, check=True, timeout=90,
    )
    actual = result.stdout.splitlines()
    assert len(actual) == len(CASES)
    mismatches = [case for case, got, want in zip(CASES, actual, expected) if got != want]
    assert not mismatches, mismatches
