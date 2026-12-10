"""The browser's what-if engine must reproduce the placement model's probabilities."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
@pytest.mark.skipif(not (ROOT / "output/analysis/placement.json").exists(), reason="placement model not run")
def test_engine_matches_model():
    out = subprocess.run(["node", str(ROOT / "tests/whatif_engine_check.js")], capture_output=True, text=True, check=True)
    r = json.loads(out.stdout)
    assert r["compared"] > 1000
    assert r["n_mismatches"] == 0, r["mismatches"]
    assert r["scenario_ok"] and r["roundtrip_ok"]
