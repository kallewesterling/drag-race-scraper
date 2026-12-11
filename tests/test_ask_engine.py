"""The queen search on the Queens tab (web/js/ask-engine.js) finds exactly the queens the data says."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_ask_engine():
    out = subprocess.run(["node", str(ROOT / "tests/ask_engine_check.js")], capture_output=True, text=True, check=True)
    r = json.loads(out.stdout)
    assert r["cases"] >= 10
    assert r["failed"] == [], r["failed"]
    assert all(r["checks"].values()), r["checks"]
