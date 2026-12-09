"""The Bradley–Terry fit recovers known strengths on small synthetic data."""

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("scipy")

_spec = importlib.util.spec_from_file_location(
    "lipsync_model", Path(__file__).resolve().parents[1] / "analysis" / "lipsync_model.py")
lm = importlib.util.module_from_spec(_spec)
sys.modules["lipsync_model"] = lm
_spec.loader.exec_module(lm)


def _games(strength, n_rounds, rng, assassin_effect=0.0, assassin=None):
    a, b, y, X = [], [], [], []
    k = len(strength)
    for rnd in range(n_rounds):
        for i in range(k):
            for j in range(i + 1, k):
                x = 0.0
                if assassin is not None and rnd % 2 == 0:   # assassin in half the rounds
                    x = float(i == assassin) - float(j == assassin)
                p = 1 / (1 + np.exp(-(strength[i] - strength[j] + assassin_effect * x)))
                a.append(i), b.append(j), y.append(float(rng.random() < p)), X.append([x])
    return np.array(a), np.array(b), np.array(y), np.array(X)


def test_recovers_known_strengths():
    rng = np.random.default_rng(1)
    truth = np.array([-1.5, -0.5, 0.0, 0.5, 1.5])
    a, b, y, _ = _games(truth, 400, rng)
    fit = lm.fit_bt(a, b, y, n_queens=5, prior_sd=10.0)
    rating, se = lm.centred(fit, 5)
    assert fit.converged
    assert np.all(np.diff(rating) > 0)                       # right order
    assert np.all(np.abs(rating - truth) < 3 * se + 0.05)    # within the Laplace error
    assert np.all(se < 0.15)


def test_prior_shrinks_and_ties_pull_together():
    # one win each way plus a tie: queens 0 and 1 must come out equal
    fit = lm.fit_bt([0, 1, 0], [1, 0, 1], [1, 1, 0.5], n_queens=2, prior_sd=1.0)
    assert abs(fit.theta[0] - fit.theta[1]) < 1e-6
    # a single win: the prior keeps the gap modest; a weaker prior lets it grow
    narrow = lm.fit_bt([0], [1], [1.0], n_queens=2, prior_sd=0.5)
    wide = lm.fit_bt([0], [1], [1.0], n_queens=2, prior_sd=2.0)
    gap = lambda f: f.theta[0] - f.theta[1]
    assert 0 < gap(narrow) < gap(wide)


def test_weights_count_as_repeated_games():
    once = lm.fit_bt([0, 1], [1, 0], [1.0, 1.0], w=[3, 1], n_queens=2, prior_sd=1.0)
    rep = lm.fit_bt([0, 0, 0, 1], [1, 1, 1, 0], [1.0] * 4, n_queens=2, prior_sd=1.0)
    assert np.allclose(once.theta, rep.theta, atol=1e-5)


def test_recovers_assassin_effect():
    rng = np.random.default_rng(2)
    truth = np.array([-1.0, -0.3, 0.3, 1.0, 0.0])
    a, b, y, X = _games(truth, 400, rng, assassin_effect=0.8, assassin=4)
    fit = lm.fit_bt(a, b, y, n_queens=5, prior_sd=10.0, X=X)
    se = np.sqrt(fit.cov[5, 5])
    assert abs(fit.beta[0] - 0.8) < 3 * se
    # the assassin effect is not mistaken for strength: queen 4 stays near her true 0
    rating, rse = lm.centred(fit, 5)
    assert abs(rating[4]) < 3 * rse[4]


@pytest.mark.parametrize("out, expected", [((None, None), "tie_won"), (("q", "p"), "tie_lost")])
def test_split_tie_rows_are_merged(out, expected):
    import pandas as pd
    rows = []
    for lid, res, el in (("x-e01-01", ("won", "lost"), out[0]), ("x-e01-02", ("lost", "won"), out[1])):
        for q, r in zip(("p", "q"), res):
            rows.append(dict(lipsync_id=lid, queen_id=q, result=r, season_id="x", episode=1,
                             song="S", eliminated_text=el))
    # a real won/lost lip sync in another episode stays as it is
    rows += [dict(lipsync_id="x-e02-03", queen_id="p", result="won", season_id="x", episode=2,
                  song="S", eliminated_text="q"),
             dict(lipsync_id="x-e02-03", queen_id="q", result="lost", season_id="x", episode=2,
                  song="S", eliminated_text="q")]
    parts, merged = lm.merge_split_ties(pd.DataFrame(rows))
    assert merged == [["x-e01-01", "x-e01-02"]]
    assert set(parts[parts.episode == 1].result) == {expected}
    assert set(parts[parts.episode == 2].result) == {"won", "lost"}
    assert parts.lipsync_id.nunique() == 2
