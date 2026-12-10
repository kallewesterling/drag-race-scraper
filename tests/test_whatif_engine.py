"""The browser's what-if engine must reproduce the placement model's probabilities."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
@pytest.mark.skipif(not (ROOT / "output/analysis/season_sim.json").exists(), reason="placement models not run")
def test_engine_matches_model():
    out = subprocess.run(["node", str(ROOT / "tests/whatif_engine_check.js")], capture_output=True, text=True, check=True)
    r = json.loads(out.stdout)
    assert r["compared"] > 1000
    assert r["ranges_compared"] > 1000
    # the simulation: same model, different random numbers (4,000 runs each), so the two
    # differ by noise (mean |difference| ~0.006) but must not differ on average
    assert r["sim_compared"] > 500
    assert abs(r["sim_bias"]) < 0.002 and r["sim_mean_diff"] < 0.01 and r["sim_worst"] < 0.06, r
    assert r["n_mismatches"] == 0, r["mismatches"]
    assert r["scenario_ok"] and r["roundtrip_ok"]
