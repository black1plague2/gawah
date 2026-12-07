"""The outbox and register-schema unit tests live in tests/js (plain `node --test`, no packages).
This runs them as part of the pytest suite so one command covers everything."""
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="Node is required for the outbox tests")
def test_outbox_and_schema_unit_tests_pass():
    files = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "tests" / "js").glob("*.test.mjs"))
    assert files, "no JS tests found"
    result = subprocess.run([NODE, "--test", *files], cwd=ROOT, capture_output=True, text=True,
                            encoding="utf-8", timeout=120)
    assert result.returncode == 0, result.stdout[-3000:] + result.stderr[-2000:]
