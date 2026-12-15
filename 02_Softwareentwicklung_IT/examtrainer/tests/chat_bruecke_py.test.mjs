// #426: Python-Tests der eigenständigen Chat-Brücke und des Claude-Hooks im Prüfbefehl mitlaufen lassen
import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

function findPython() {
  for (const cmd of ["python", "py", "python3"]) {
    const r = spawnSync(cmd, ["--version"], { encoding: "utf-8" });
    if (r.status === 0) return cmd;
  }
  return null;
}

test("Python-Tests der Chat-Brücke (tests/py) sind grün", () => {
  const py = findPython();
  assert.ok(py, "Kein Python gefunden – die Chat-Brücke braucht Python 3.11+.");
  const r = spawnSync(py, ["-m", "unittest", "discover", "-s", "tests/py"], {
    cwd: root,
    encoding: "utf-8",
    env: { ...process.env, PYTHONIOENCODING: "utf-8" }
  });
  assert.equal(r.status, 0, `${r.stdout}\n${r.stderr}`);
});
