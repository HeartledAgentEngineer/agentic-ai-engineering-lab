from pathlib import Path
import shutil
import subprocess


TEST_FILE = Path(__file__).with_name("co_headliner_behavior.test.cjs")


def test_co_headliner_javascript_behavior():
    node = shutil.which("node")
    assert node, "Node.js is required for the co-headliner behavior tests"
    result = subprocess.run(
        [node, "--test", str(TEST_FILE)],
        executable=node,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
