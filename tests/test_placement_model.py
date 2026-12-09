"""Core pieces of analysis/placement_model.py on a tiny synthetic season."""

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("scipy")

_spec = importlib.util.spec_from_file_location(
    "placement_model", Path(__file__).resolve().parent.parent / "analysis" / "placement_model.py")
pm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pm)


def _season():
    # A wins twice and wins the season; B is low, bottom, then runner-up;
    # C is eliminated in episode 2, returns in episode 3, and is eliminated again;
    # episode 4 is the reunion (guests only), episode 5 the finale.
    grid = {
        "A": ["win", "safe", "win", "guest", "winner"],
        "B": ["low", "bottom", "safe", "guest", "runner_up"],
        "C": ["high", "eliminated", "returned", None, None],
    }
    rows = []
    for q, cells in grid.items():
        for e, v in enumerate(cells, start=1):
            if v is not None:
                outcome = "safe" if v in ("high", "low") else v  # codes only lack high/low
                rows.append({"episode": e, "queen_id": q, "outcome": outcome, "placement": v})
    rows.append({"episode": 4, "queen_id": "C", "outcome": "eliminated", "placement": "eliminated"})
    return pd.DataFrame(rows)


def test_season_records_counts_and_remaining_queens():
    pred, snaps, final = pm.season_records(_season(), "placement")
    # 1, 2, 3 have competitive results; 4 has only guests and C's exit; 5 is the finale
    assert pred == [1, 2, 3]
    at = {e: sorted(g.queen_id) for e, g in snaps.groupby("episode")}
    assert at == {1: ["A", "B", "C"], 2: ["A", "B"], 3: ["A", "B", "C"]}
    f = final.set_index("queen_id")
    assert f.loc["A", ["wins", "n"]].tolist() == [2, 3]
    assert f.loc["B", ["lows", "bottoms", "n"]].tolist() == [1, 1, 3]
    # the elimination is the result, not part of the record
    assert f.loc["C", ["highs", "bottoms", "n"]].tolist() == [1, 0, 1]


def test_codes_only_record_has_no_high_or_low():
    _, _, final = pm.season_records(_season(), "outcome")
    assert final.highs.sum() == 0 and final.lows.sum() == 0


def test_smoothed_rates_shrink_toward_season_rate():
    _, _, final = pm.season_records(_season(), "placement")
    r = pm.smoothed_rates(final, a=3).set_index("queen_id")
    season_win = 2 / 7
    assert r.loc["A", "win_rate"] == pytest.approx((2 + 3 * season_win) / 6)
    assert r.loc["C", "win_rate"] == pytest.approx(3 * season_win / 4)


def test_grouped_logit_recovers_direction():
    rng = np.random.default_rng(0)
    rows = []
    for g in range(300):
        x = rng.normal(size=5)
        p = np.exp(1.5 * x) / np.exp(1.5 * x).sum()
        pick = rng.choice(5, p=p)
        rows += [{"group": g, "x": x[i], "chosen": float(i == pick), "cl": g // 10} for i in range(5)]
    d = pd.DataFrame(rows)
    m = pm.GroupedLogit().fit(d[["x"]], d.group, d.chosen, d.cl)
    assert 1.0 < m.coef_[0] < 2.0
    assert m.se_[0] > 0
