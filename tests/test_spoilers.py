"""The page's spoiler filter: careers and counts match the export, hidden seasons don't leak."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
JSDOM = Path.home() / "scratch/jsdom-test/node_modules"


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
@pytest.mark.skipif(not JSDOM.exists() and subprocess.run(["node", "-e", "require('jsdom')"], capture_output=True).returncode,
                    reason="jsdom not installed")
def test_spoiler_filter():
    env = {**os.environ, "NODE_PATH": str(JSDOM)}
    out = subprocess.run(["node", str(ROOT / "tests/spoilers_check.js")], capture_output=True, text=True, check=True,
                         env=env, timeout=120)
    r = json.loads(out.stdout)
    assert r["careers_equal"], "careers computed in the page differ from careers.json"
    assert r["summary_equal"], r.get("summary")
    assert r["leaks"] == [], f"hidden seasons in: {r['leaks']}"
    assert r["fewer_seasons"]
    assert r["errors"] == []
