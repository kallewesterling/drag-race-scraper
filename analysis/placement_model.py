"""Placement models: how a queen's track record predicts where she finishes.

A. Final placement from the whole track record (rank-ordered / Plackett-Luce logit on
   track-record *rates*), evaluated leave-one-season-out.
B. Unfolding prediction: after each episode, every remaining queen's probability of
   winning the season (conditional logit on track-record *counts* so far), fitted on the
   other seasons.
C. Does the HIGH/LOW recovered from episode critiques (`placement`) predict better than
   the progress-table codes alone (`outcome`)?
D. All Stars casting: which main-season queens are later cast in an All Stars or versus
   season (logistic regression, season-clustered errors).

Writes output/analysis/placement.json. Deterministic (no random numbers).

    uv run --group analysis python analysis/placement_model.py
"""

from __future__ import annotations

import json
import math
from datetime import date, datetime, timezone
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from scipy import optimize, stats

DB = Path("output/dragrace.duckdb")
OUT = Path("output/analysis/placement.json")

# The data snapshot date: censoring in model D is measured from here, not from "today",
# so that re-running the script later gives the same answer for the same data.
DATA_DATE = date(2026, 12, 9)
CASTING_MIN_YEARS = 3

COMPETITIVE = ("win", "high", "safe", "low", "bottom")
OUT_EVENTS = {"eliminated", "quit", "withdrew", "disqualified"}
FINALE = {"winner", "runner_up"}
RECORD = ("win", "high", "low", "bottom")  # `safe` is the reference category
SMOOTH = 3.0  # pseudo-episodes pulling a queen's rates toward her season's rates

MEANING = {
    "win_rate": "share of her competitive episodes won (smoothed toward the season rate)",
    "high_rate": "share of episodes placed high (critiqued positively, not won)",
    "low_rate": "share of episodes placed low (critiqued negatively, not in the bottom)",
    "bottom_rate": "share of episodes in the bottom and survived",
    "age_z": "age at filming, standardised (missing age set to the season mean)",
    "win_rate_x_recent": "extra weight of win rate in seasons premiering 2020 or later",
    "win_rate_x_non_us": "extra weight of win rate outside the US franchise",
    "bottom_rate_x_non_us": "extra weight of bottom rate outside the US franchise",
    "wins": "challenge wins so far",
    "highs": "high placements so far",
    "lows": "low placements so far",
    "bottoms": "times in the bottom (survived) so far",
}


# ----------------------------------------------------------------------------- data

def load(con) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    seasons = con.execute("SELECT * FROM seasons ORDER BY season_id").df()
    apps = con.execute(
        "SELECT season_id, queen_id, name_as_billed AS name, age, final_rank, is_winner "
        "FROM appearances").df()
    res = con.execute(
        "SELECT season_id, episode, queen_id, outcome, placement, award FROM results "
        "ORDER BY season_id, episode, queen_id").df()
    winners = apps[apps.is_winner].groupby("season_id").size()
    seasons["completed"] = seasons.season_id.map(winners).fillna(0).gt(0)
    seasons["family"] = np.select(
        [(seasons.format == "main") & (seasons.franchise_id != "cl"),
         seasons.format.isin(["all_stars", "versus"])],
        ["main", "returning"], default="excluded")
    seasons["year"] = seasons.premiere_date.str[:4].astype(int)
    return seasons, apps, res


def season_records(rows: pd.DataFrame, col: str = "placement") -> tuple[list[int], pd.DataFrame, pd.DataFrame]:
    """Walk one season's results in episode order.

    `rows` has columns episode, queen_id, outcome and `col` (the vocabulary used for the
    record). Returns (prediction_episodes, snapshots, final):

    - prediction_episodes: episodes where a queen still in the competition got a
      competitive result, and no finale result; the points at which model B predicts.
    - snapshots: one row per (episode, queen still in the competition after it) with the
      record counts so far (wins, highs, lows, bottoms, n = competitive episodes).
    - final: each queen's record at the end of her run.

    The record counts only competitive placements (win/high/safe/low/bottom). The
    elimination itself, and the finale, are not part of the record: they *are* the
    result we want to predict. A queen leaves on eliminated/quit/withdrew/disqualified
    and comes back on `returned`.
    """
    rows = rows.sort_values(["episode", "queen_id"])
    by_ep = {e: g for e, g in rows.groupby("episode", sort=True)}
    queens = sorted(rows.queen_id.unique())
    counts = {q: dict.fromkeys(("wins", "highs", "lows", "bottoms", "n"), 0) for q in queens}
    key = {"win": "wins", "high": "highs", "low": "lows", "bottom": "bottoms"}
    status = dict.fromkeys(queens, True)
    snaps, pred = [], []
    for e, g in by_ep.items():
        # a prediction point needs a competitive result from a queen still in the
        # competition (not, say, a lip sync smackdown among eliminated queens) and no finale
        if not g.outcome.isin(FINALE).any() and any(
                out in COMPETITIVE and status[q] for q, out in zip(g.queen_id, g.outcome)):
            pred.append(e)
        for q, out, val in zip(g.queen_id, g.outcome, g[col]):
            if out in COMPETITIVE:
                counts[q]["n"] += 1
                if val in key:
                    counts[q][key[val]] += 1
            if out in OUT_EVENTS:
                status[q] = False
            elif out == "returned":
                status[q] = True
        if e in pred:
            snaps += [{"episode": e, "queen_id": q, **counts[q]} for q in queens if status[q]]
    snap_cols = ["episode", "queen_id", "wins", "highs", "lows", "bottoms", "n"]
    final = pd.DataFrame([{"queen_id": q, **c} for q, c in counts.items()])
    return pred, pd.DataFrame(snaps, columns=snap_cols), final


def smoothed_rates(final: pd.DataFrame, a: float = SMOOTH) -> pd.DataFrame:
    """Per-queen rates, shrunk toward the season's own rates with `a` pseudo-episodes.

    Shrinking toward the season (not a global) rate also absorbs differences between
    seasons in how often critiques were recovered at all.
    """
    out = final[["queen_id"]].copy()
    tot_n = max(final.n.sum(), 1)
    for c, name in zip(("wins", "highs", "lows", "bottoms"), RECORD):
        p = final[c].sum() / tot_n
        out[f"{name}_rate"] = (final[c] + a * p) / (final.n + a)
    return out


# ------------------------------------------------------------ grouped (conditional) logit

class GroupedLogit:
    """Conditional logit over choice sets, with Breslow handling of ties.

    Each group is a choice set; `chosen` marks the member(s) picked. With one chosen
    member per group this is McFadden's conditional logit; stacking the stages of a
    ranking gives the rank-ordered (exploded, Plackett-Luce) logit. Season-level
    constants cancel within a choice set. Standard errors are cluster-robust
    (sandwich) by season, because one season contributes many related choice sets.
    """

    def __init__(self, l2=1e-4):
        self.l2 = l2   # a number, or one penalty per coefficient (partial pooling)

    @staticmethod
    def _prep(group):
        order = np.argsort(group, kind="stable")
        g = group[order]
        starts = np.r_[0, np.flatnonzero(np.diff(g)) + 1]
        gid = np.repeat(np.arange(len(starts)), np.diff(np.r_[starts, len(g)]))
        return order, starts, gid

    def _probs(self, X, b, starts, gid):
        s = X @ b
        m = np.maximum.reduceat(s, starts)
        e = np.exp(s - m[gid])
        z = np.add.reduceat(e, starts)
        return s, e / z[gid], np.log(z) + m

    def fit(self, X, group, chosen, cluster):
        order, starts, gid = self._prep(np.asarray(group))
        X = np.asarray(X, float)[order]
        y = np.asarray(chosen, float)[order]
        cl = np.asarray(cluster)[order]
        nch = np.add.reduceat(y, starts)
        keep_g = nch > 0
        keep = keep_g[gid]
        X, y, cl = X[keep], y[keep], cl[keep]
        # rows are already sorted by group, so re-indexing keeps the order
        _, starts, gid = self._prep(gid[keep])
        nch = np.add.reduceat(y, starts)

        def f(b):
            s, p, lse = self._probs(X, b, starts, gid)
            ll = (y * s).sum() - (nch * lse).sum()
            grad = X.T @ (y - nch[gid] * p)
            return -ll + (self.l2 * b * b).sum(), -grad + 2 * self.l2 * b

        r = optimize.minimize(f, np.zeros(X.shape[1]), jac=True, method="L-BFGS-B",
                              options={"maxiter": 1000, "gtol": 1e-8})
        self.coef_ = r.x
        self.loglik_ = -f(r.x)[0]
        # observed information and per-season scores for the sandwich
        _, p, _ = self._probs(X, r.x, starts, gid)
        w = nch[gid] * p
        Xbar = np.add.reduceat(X * p[:, None], starts)
        H = (X * w[:, None]).T @ X - (Xbar * nch[:, None]).T @ Xbar
        H += np.diag(2 * np.broadcast_to(self.l2, r.x.shape))
        score = X * (y - w)[:, None]
        codes, inv = np.unique(cl, return_inverse=True)
        S = np.zeros((len(codes), X.shape[1]))
        np.add.at(S, inv, score)
        Hinv = np.linalg.pinv(H)
        G = len(codes)
        self.cov_ = Hinv @ (S.T @ S) @ Hinv * G / max(G - 1, 1)
        self.se_ = np.sqrt(np.diag(self.cov_))
        return self

    def score(self, X):
        return np.asarray(X, float) @ self.coef_


def coef_table(names, model, scale=1.0) -> list[dict]:
    out = []
    for n, b, se in zip(names, model.coef_, model.se_):
        out.append({"name": n, "estimate": round(b * scale, 4),
                    "lo": round((b - 1.96 * se) * scale, 4), "hi": round((b + 1.96 * se) * scale, 4),
                    "meaning": MEANING.get(n, n)})
    return out


# ------------------------------------------------------------------- model A (placement)

A_BASE = ["win_rate", "high_rate", "low_rate", "bottom_rate", "age_z"]
A_CONTEXT = A_BASE + ["win_rate_x_recent", "win_rate_x_non_us", "bottom_rate_x_non_us"]


def queen_season_table(seasons, apps, res, col) -> pd.DataFrame:
    """One row per ranked queen-season with end-of-run rates and season context."""
    rows = []
    for s in seasons.itertuples():
        r = res[res.season_id == s.season_id]
        if r.empty:
            continue
        _, _, final = season_records(r, col)
        rates = smoothed_rates(final)
        a = apps[apps.season_id == s.season_id]
        t = a.merge(rates, on="queen_id", how="left").merge(final, on="queen_id", how="left")
        age = t.age.astype(float)
        t["age_z"] = ((age.fillna(age.mean()) - 30.0) / 6.0).fillna(0.0)
        t["season_id"], t["family"], t["completed"] = s.season_id, s.family, s.completed
        t["recent"] = float(s.year >= 2020)
        t["non_us"] = float(s.country != "US")
        rows.append(t)
    t = pd.concat(rows, ignore_index=True)
    t["win_rate_x_recent"] = t.win_rate * t.recent
    t["win_rate_x_non_us"] = t.win_rate * t.non_us
    t["bottom_rate_x_non_us"] = t.bottom_rate * t.non_us
    return t


def exploded_sets(t: pd.DataFrame) -> pd.DataFrame:
    """Stack the stages of each season's ranking: at stage r the choice set is every
    queen ranked r or worse, and the queen(s) ranked r are chosen (ties share a stage)."""
    out = []
    gid = 0
    for sid, g in t.groupby("season_id", sort=True):
        for r in sorted(g.final_rank.unique()):
            sub = g[g.final_rank >= r]
            if len(sub) < 2 or (sub.final_rank == r).all():
                continue
            sub = sub.assign(group=gid, chosen=(sub.final_rank == r).astype(float))
            out.append(sub)
            gid += 1
    return pd.concat(out, ignore_index=True)


def winner_sets(t):
    return t.assign(group=pd.factorize(t.season_id, sort=True)[0], chosen=t.is_winner.astype(float))


def evaluate_a(t: pd.DataFrame, feats: list[str]) -> tuple[dict, list[dict]]:
    """Leave-one-season-out: fit the ranking and the winner model on the other seasons."""
    t = t[t.final_rank.notna()]
    seasons = sorted(t.season_id.unique())
    per, ll_rank, n_rank, ll_win = [], 0.0, 0, []
    ex_all = exploded_sets(t)
    w_all = winner_sets(t)
    for sid in seasons:
        tr, te = t[t.season_id != sid], t[t.season_id == sid]
        ex = ex_all[ex_all.season_id != sid]
        m = GroupedLogit().fit(ex[feats], ex.group, ex.chosen, ex.season_id)
        w = w_all[w_all.season_id != sid]
        mw = GroupedLogit().fit(w[feats], w.group, w.chosen, w.season_id)
        s = m.score(te[feats])
        rho = stats.spearmanr(-s, te.final_rank).statistic
        exte = ex_all[ex_all.season_id == sid]
        st = m.score(exte[feats])
        for _, gg in exte.assign(s=st).groupby("group"):
            lse = np.logaddexp.reduce(gg.s.values)
            ll_rank += (gg.s[gg.chosen == 1] - lse).sum()
            n_rank += int(gg.chosen.sum())
        sw = mw.score(te[feats])
        pw = np.exp(sw - np.logaddexp.reduce(sw))
        ll_win.append(-math.log(max(pw[te.is_winner.values].sum(), 1e-12)))
        per.append({"season_id": sid, "spearman": round(float(rho), 4),
                    "winner_predicted": bool(te.is_winner.values[np.argmax(s)]),
                    "winner_model_predicted": bool(te.is_winner.values[np.argmax(sw)]),
                    "p_winner": round(float(pw[te.is_winner.values].sum()), 4),
                    "n_queens": int(len(te))})
    rhos = np.array([p["spearman"] for p in per])
    n_queens = np.array([p["n_queens"] for p in per])
    cv = {"n_seasons": len(per),
          "mean_spearman": round(float(rhos.mean()), 4),
          "median_spearman": round(float(np.median(rhos)), 4),
          "top_pick_is_winner": round(float(np.mean([p["winner_predicted"] for p in per])), 4),
          "winner_model_top_pick_is_winner": round(float(np.mean([p["winner_model_predicted"] for p in per])), 4),
          "winner_log_loss": round(float(np.mean(ll_win)), 4),
          "winner_log_loss_uniform": round(float(np.mean(np.log(n_queens))), 4),
          "rank_loglik_per_stage": round(ll_rank / max(n_rank, 1), 4)}
    return cv, per


def baselines_a(t: pd.DataFrame) -> dict:
    t = t[t.final_rank.notna()]
    out = {}
    # "episodes_survived" (competitive episodes before leaving; finalists tie at the top) is
    # a near-tautology, how far she got, shown only as a ceiling for comparison.
    for name, key in [("win_rate_only", lambda g: g.win_rate),
                      ("wins_minus_bottoms_rate", lambda g: g.win_rate - g.bottom_rate),
                      ("episodes_survived", lambda g: g.n)]:
        rhos, hits = [], []
        for _, g in t.groupby("season_id"):
            s = key(g).values.astype(float)
            # a season where everyone survived equally long has no order on this key
            rhos.append(np.nan if np.ptp(s) == 0 else stats.spearmanr(-s, g.final_rank).statistic)
            top = np.flatnonzero(s == s.max())
            hits.append(float(g.is_winner.values[top].mean()))  # ties split the credit
        out[name] = {"mean_spearman": round(float(np.nanmean(rhos)), 4),
                     "top_pick_is_winner": round(float(np.mean(hits)), 4)}
    return out


# ------------------------------------------------------------------ model B (unfolding)

B_FEATS = ["wins", "highs", "lows", "bottoms"]


def unfolding_table(seasons, apps, res, col) -> tuple[pd.DataFrame, dict]:
    rows, pred_eps = [], {}
    for s in seasons.itertuples():
        if s.family == "excluded":
            continue
        r = res[res.season_id == s.season_id]
        pred, snaps, _ = season_records(r, col)
        pred_eps[s.season_id] = pred
        if snaps.empty:
            continue
        snaps["season_id"], snaps["family"], snaps["completed"] = s.season_id, s.family, s.completed
        rows.append(snaps)
    t = pd.concat(rows, ignore_index=True)
    t = t.merge(apps[["season_id", "queen_id", "name", "final_rank", "is_winner"]],
                on=["season_id", "queen_id"], how="left")
    t["is_winner"] = t.is_winner.fillna(False).astype(bool)
    t["group"] = pd.factorize(t.season_id + "|" + t.episode.astype(str), sort=True)[0]
    t["chosen"] = t.is_winner.astype(float)
    return t, pred_eps


def predict_sets(t, m):
    s = m.score(t[B_FEATS])
    g = pd.factorize(t.group.values)[0]
    mx = np.full(g.max() + 1, -np.inf)
    np.maximum.at(mx, g, s)
    z = np.zeros(g.max() + 1)
    np.add.at(z, g, np.exp(s - mx[g]))
    return np.exp(s - mx[g]) / z[g]


# ---- calibration (temperature by queens left) and uncertainty (coefficient draws)
#
# The raw model is overconfident late in a season (record counts grow, so differences
# between queens look bigger than they are). Its score is multiplied by a temperature
# tau = exp(a + b * log(n_left / 8)), with (a, b) fitted on the other seasons' held-out
# scores. Only for main seasons: in returning seasons no form beat no calibration held out
# (docs/decisions.md, 2026-12-10). whatif-engine.js applies the same formula.

CALIBRATED = {"main"}
N_DRAWS, DRAW_SEED = 200, 20261210  # coefficient draws for the 80% ranges; same in the engine
RANGE = (20, 179)                    # 10th and 90th percentile of 200 sorted draws


def mulberry32(seed: int):
    """The small seeded generator also used by web/js/whatif-engine.js (same numbers)."""
    a = seed & 0xFFFFFFFF
    imul = lambda x, y: (x * y) & 0xFFFFFFFF

    def nxt() -> float:
        nonlocal a
        a = (a + 0x6D2B79F5) & 0xFFFFFFFF
        t = imul(a ^ (a >> 15), a | 1)
        t = ((t + imul(t ^ (t >> 7), t | 61)) & 0xFFFFFFFF) ^ t
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296
    return nxt


def normal_draws(n: int = N_DRAWS, d: int = len(B_FEATS), seed: int = DRAW_SEED) -> np.ndarray:
    """n x d standard normals by Box-Muller on mulberry32, in the engine's order."""
    rnd = mulberry32(seed)
    out = []
    for _ in range(n * d):
        u1, u2 = 1.0 - rnd(), rnd()
        out.append(math.sqrt(-2.0 * math.log(u1)) * math.cos(2.0 * math.pi * u2))
    return np.array(out).reshape(n, d)


def temperature(x, n_left):
    return np.exp(x[0] + x[1] * np.log(np.asarray(n_left, float) / 8.0))


def set_softmax(s, group):
    g = pd.factorize(np.asarray(group))[0]
    mx = np.full(g.max() + 1, -np.inf)
    np.maximum.at(mx, g, s)
    e = np.exp(s - mx[g])
    z = np.zeros(g.max() + 1)
    np.add.at(z, g, e)
    return e / z[g]


def fit_temperature(d: pd.DataFrame) -> np.ndarray:
    """(a, b) maximising the held-out winners' log likelihood; d has s, n_left, group, chosen."""
    win = d.chosen.values == 1

    def nll(x):
        return -np.log(np.clip(set_softmax(d.s.values * temperature(x, d.n_left.values), d.group.values)[win], 1e-12, None)).sum()
    return optimize.minimize(nll, [0.0, 0.0], method="Nelder-Mead", options={"xatol": 1e-6, "fatol": 1e-8}).x


def chol(cov: np.ndarray) -> np.ndarray:
    w, v = np.linalg.eigh((cov + cov.T) / 2)
    return np.linalg.cholesky(v @ np.diag(np.clip(w, 1e-12, None)) @ v.T)


def run_unfolding(t, seasons, pred_eps):
    """LOSO probabilities for completed seasons; airing seasons use all completed ones.

    Returns the table with `p_win` (calibrated), `p_raw`, `p_lo`/`p_hi` (80% range from
    the coefficients' uncertainty), the full fit per family, and each season's own model
    (coefficients, temperature, Cholesky factor of the coefficients' covariance), for the
    what-if page.
    """
    t = t.copy()
    t["n_left"] = t.groupby("group").queen_id.transform("size")
    t["s"] = np.nan
    models = {}
    # one set of weights for main and returning seasons alike (docs/decisions.md, 2026-12-10:
    # pooled beat separate fits held out, most for the few returning seasons)
    done = t[t.completed]
    full = GroupedLogit().fit(done[B_FEATS], done.group, done.chosen, done.season_id)
    fits = {"all": full}
    for sid in sorted(t.season_id.unique()):
        te = t[t.season_id == sid]
        if te.completed.iloc[0]:
            tr = done[done.season_id != sid]
            m = GroupedLogit().fit(tr[B_FEATS], tr.group, tr.chosen, tr.season_id)
        else:
            m = full
        models[sid] = m
        t.loc[te.index, "s"] = m.score(te[B_FEATS])
    # temperature: per season, fitted on the other completed seasons' held-out scores
    temps = {}
    for fam in ("main", "returning"):
        tf = t[t.family == fam]
        done = tf[tf.completed]
        full_x = fit_temperature(done) if fam in CALIBRATED else np.zeros(2)
        for sid in sorted(tf.season_id.unique()):
            if fam not in CALIBRATED:
                temps[sid] = np.zeros(2)
            elif tf[tf.season_id == sid].completed.iloc[0]:
                temps[sid] = fit_temperature(done[done.season_id != sid])
            else:
                temps[sid] = full_x
    tau = np.array([temperature(temps[sid], n) for sid, n in zip(t.season_id, t.n_left)])
    t["p_raw"] = set_softmax(t.s.values, t.group.values)
    t["p_win"] = set_softmax(t.s.values * tau, t.group.values)
    # 80% ranges: the same model with coefficients drawn from their (season-clustered) uncertainty
    Z = normal_draws()
    X = t[B_FEATS].to_numpy(float)
    lo, hi = np.full(len(t), np.nan), np.full(len(t), np.nan)
    out_models = {}
    for sid, m in models.items():
        idx = np.flatnonzero(t.season_id.values == sid)
        L = chol(m.cov_)
        B = m.coef_[None, :] + Z @ L.T                       # draws x features
        S = (X[idx] @ B.T) * tau[idx, None]                  # rows x draws
        P = np.column_stack([set_softmax(S[:, k], t.group.values[idx]) for k in range(S.shape[1])])
        P.sort(axis=1)
        lo[idx], hi[idx] = P[:, RANGE[0]], P[:, RANGE[1]]
        out_models[sid] = {"coef": [round(float(c), 6) for c in m.coef_],
                           "temp": [round(float(x), 6) for x in temps[sid]],
                           "chol": [[round(float(v), 8) for v in row] for row in L]}
    t["p_lo"], t["p_hi"] = lo, hi
    return t, fits, out_models


def calibration(t: pd.DataFrame, col: str) -> dict:
    """Held-out calibration of completed seasons: bins of predicted chance vs. how often it happened."""
    d = t[t.completed & t.family.isin(CALIBRATED | {"returning"})]
    edges = [0, .05, .1, .2, .3, .4, .5, .6, .7, .8, .9, 1.0001]
    out = {}
    for fam in ("main", "returning"):
        f = d[d.family == fam]
        b = pd.cut(f[col], edges, right=False)
        g = f.groupby(b, observed=True).agg(n=(col, "size"), predicted=(col, "mean"), actual=("is_winner", "mean"))
        out[fam] = {"bins": [{"from": float(i.left), "to": min(float(i.right), 1.0), "n": int(r.n),
                              "predicted": round(float(r.predicted), 4), "actual": round(float(r.actual), 4)}
                             for i, r in g.iterrows()],
                    "brier": round(float(((f[col] - f.is_winner) ** 2).mean()), 5),
                    "winner_log_loss": round(float(-np.log(f[f.is_winner][col].clip(1e-12)).mean()), 4),
                    "n": int(len(f))}
    return out


EVENT_CODE = {"win": "W", "high": "H", "low": "L", "bottom": "B"}


def season_events(rows: pd.DataFrame, col: str = "placement") -> list[dict]:
    """Every episode's events, coded for the what-if page (which replays season_records).

    One string per queen per episode, a character per row in the order season_records
    reads them: W/H/S/L/B competitive placements, E out (eliminated, quit, withdrew,
    disqualified), R returned, 1/2 finale. Other rows (guest, lost the return) are left out.
    """
    out = []
    for e, g in rows.sort_values(["episode", "queen_id"]).groupby("episode", sort=True):
        codes: dict[str, str] = {}
        for q, o, v in zip(g.queen_id, g.outcome, g[col]):
            if o in COMPETITIVE:
                c = EVENT_CODE.get(v, "S")
            elif o in OUT_EVENTS:
                c = "E"
            elif o == "returned":
                c = "R"
            elif o in FINALE:
                c = "1" if o == "winner" else "2"
            else:
                continue
            codes[q] = codes.get(q, "") + c
        out.append({"episode": int(e), "codes": codes})
    return out


def summarise_unfolding(t, seasons, pred_eps):
    out_seasons, fav_from, upsets, stage_hits, ll = [], [], [], {}, []
    fam = seasons.set_index("season_id").family
    comp = seasons.set_index("season_id").completed
    for sid in sorted(t.season_id.unique()):
        g = t[t.season_id == sid]
        eps = pred_eps[sid]
        wide = g.pivot(index="queen_id", columns="episode", values="p_win").reindex(columns=eps)
        wlo = g.pivot(index="queen_id", columns="episode", values="p_lo").reindex(columns=eps)
        whi = g.pivot(index="queen_id", columns="episode", values="p_hi").reindex(columns=eps)
        info = g.drop_duplicates("queen_id").set_index("queen_id")
        queens = []
        order = info.sort_values(["final_rank", "queen_id"], na_position="last").index
        for q in order:
            rnd = lambda w: [None if pd.isna(v) else round(float(v), 4) for v in w.loc[q].values]
            fr = info.final_rank[q]
            queens.append({"queen_id": q, "name": info.name[q],
                           "final_rank": None if pd.isna(fr) else int(fr), "p_win": rnd(wide),
                           "p_lo": rnd(wlo), "p_hi": rnd(whi)})
        out_seasons.append({"season_id": sid, "family": fam[sid], "airing": not bool(comp[sid]),
                            "episodes": [int(e) for e in eps], "queens": queens})
        if not comp[sid]:
            continue
        # top pick at each prediction episode
        top_is_winner = []
        for e in eps:
            ge = g[g.episode == e]
            if ge.empty:
                top_is_winner.append(False)
                continue
            top_is_winner.append(bool(ge.is_winner.values[np.argmax(ge.p_win.values)]))
            pw = ge.p_win[ge.is_winner].sum()
            if ge.is_winner.any():
                ll.append((fam[sid], -math.log(max(pw, 1e-12)), math.log(len(ge))))
        n = len(eps)
        for i, hit in enumerate(top_is_winner):
            stage = min(int(4 * i / n), 3)  # quarter of the season
            stage_hits.setdefault((fam[sid], stage), []).append(hit)
        start = None
        for i in range(n - 1, -1, -1):
            if top_is_winner[i]:
                start = i
            else:
                break
        fav_from.append({"season_id": sid, "family": fam[sid],
                         "episode": None if start is None else int(eps[start]),
                         "share_of_season": None if start is None else round((start + 1) / n, 4),
                         "n_prediction_episodes": n})
        half = eps[n // 2:]
        for q in g[g.is_winner].queen_id.unique():
            gq = g[(g.queen_id == q) & g.episode.isin(half)]
            if gq.empty:
                continue
            row = gq.loc[gq.p_win.idxmin()]
            n_rem = int((g.episode == row.episode).sum())
            upsets.append({"season_id": sid, "queen_id": q, "name": row["name"],
                           "min_p_win": round(float(row.p_win), 4), "episode": int(row.episode),
                           "n_remaining": n_rem, "family": fam[sid]})
    upsets.sort(key=lambda u: (u["min_p_win"], u["season_id"]))
    cv = {}
    for f in ("main", "returning"):
        lf = [x for x in ll if x[0] == f]
        cv[f] = {
            "winner_log_loss": round(float(np.mean([x[1] for x in lf])), 4),
            "winner_log_loss_uniform": round(float(np.mean([x[2] for x in lf])), 4),
            "top_pick_is_winner_by_quarter": [round(float(np.mean(stage_hits.get((f, k), [np.nan]))), 4)
                                              for k in range(4)],
            "n_prediction_points": len(lf)}
    return out_seasons, fav_from, upsets, cv


# -------------------------------------------------------------------- model D (casting)

D_FEATS = ["rank_pct", "won_season", "win_rate", "bottom_rate", "miss_congeniality",
           "age_z", "franchise_uk", "franchise_ca", "franchise_other", "log_years"]
D_MEANING = {
    "rank_pct": "relative final placement (0 = winner, 1 = first out)",
    "won_season": "won her season",
    "win_rate": "share of competitive episodes won (smoothed)",
    "bottom_rate": "share of competitive episodes in the bottom (smoothed)",
    "miss_congeniality": "named Miss Congeniality",
    "age_z": "age at filming, standardised",
    "franchise_uk": "UK franchise (vs. US)",
    "franchise_ca": "Canada franchise (vs. US)",
    "franchise_other": "any other franchise (vs. US)",
    "log_years": "log of years from premiere to the data date (exposure)",
}


def casting_table(seasons, apps, res, qs) -> pd.DataFrame:
    ret = seasons[seasons.family == "returning"][["season_id", "premiere_date"]]
    ret_apps = apps.merge(ret, on="season_id")
    main = seasons[(seasons.family == "main") & seasons.completed].copy()
    cutoff = DATA_DATE.replace(year=DATA_DATE.year - CASTING_MIN_YEARS).isoformat()
    main = main[main.premiere_date <= cutoff]
    t = qs[qs.season_id.isin(main.season_id) & qs.final_rank.notna()].copy()
    t = t.merge(main[["season_id", "premiere_date", "franchise_id", "n_queens"]], on="season_id")
    miss_c = res[res.award.isin(["Miss C", "MC"])]
    # us-16 lists both "Miss C" (Xunami Muse) and an unexplained "MC" (Sapphira Cristal):
    # where a season has "Miss C", only that counts.
    has_missc = set(res[res.award == "Miss C"].season_id)
    miss_c = miss_c[(miss_c.award == "Miss C") | ~miss_c.season_id.isin(has_missc)]
    mc = set(zip(miss_c.season_id, miss_c.queen_id))
    t["miss_congeniality"] = [float((s, q) in mc) for s, q in zip(t.season_id, t.queen_id)]
    size = t.groupby("season_id").final_rank.transform("max")
    t["rank_pct"] = (t.final_rank - 1) / (size - 1)
    t["won_season"] = t.is_winner.astype(float)
    t["franchise_uk"] = (t.franchise_id == "uk").astype(float)
    t["franchise_ca"] = (t.franchise_id == "ca").astype(float)
    t["franchise_other"] = (~t.franchise_id.isin(["us", "uk", "ca"])).astype(float)
    years = (pd.Timestamp(DATA_DATE) - pd.to_datetime(t.premiere_date)).dt.days / 365.25
    t["log_years"] = np.log(years)
    later = []
    for q, p in zip(t.queen_id, t.premiere_date):
        r = ret_apps[(ret_apps.queen_id == q) & (ret_apps.premiere_date > p)]
        later.append(float(len(r) > 0))
    t["cast_later"] = later
    return t


def run_casting(t: pd.DataFrame) -> dict:
    import statsmodels.api as sm
    from sklearn.metrics import roc_auc_score, brier_score_loss

    X = sm.add_constant(t[D_FEATS].astype(float))
    groups = pd.factorize(t.season_id, sort=True)[0]
    m = sm.Logit(t.cast_later, X).fit(disp=0, cov_type="cluster", cov_kwds={"groups": groups})
    ci = m.conf_int()
    coefs = []
    for n in D_FEATS:
        b, lo, hi = m.params[n], ci.loc[n, 0], ci.loc[n, 1]
        coefs.append({"name": n, "estimate": round(float(b), 4), "lo": round(float(lo), 4),
                      "hi": round(float(hi), 4),
                      "meaning": f"{D_MEANING[n]}; log-odds (odds ratio {math.exp(b):.2f})"})
    # leave-one-season-out out-of-fold probabilities
    oof = np.zeros(len(t))
    oof_base = np.zeros(len(t))
    for sid in sorted(t.season_id.unique()):
        te = (t.season_id == sid).values
        for feats, store in ((D_FEATS, oof), (["rank_pct"], oof_base)):
            fit = sm.Logit(t.cast_later[~te], sm.add_constant(t.loc[~te, feats].astype(float))).fit(disp=0)
            store[te] = fit.predict(sm.add_constant(t.loc[te, feats].astype(float), has_constant="add"))
    y = t.cast_later.values
    cv = {"scheme": "leave-one-season-out",
          "auc": round(float(roc_auc_score(y, oof)), 4),
          "auc_rank_only": round(float(roc_auc_score(y, oof_base)), 4),
          "brier": round(float(brier_score_loss(y, oof)), 4),
          "brier_base_rate": round(float(np.mean((y - y.mean()) ** 2)), 4),
          "base_rate": round(float(y.mean()), 4)}
    by_rank = (t.assign(band=pd.cut(t.rank_pct, [-0.01, 0.0, 0.25, 0.5, 1.0],
                                    labels=["winner", "top quarter", "second quarter", "bottom half"]))
               .groupby("band", observed=True).cast_later.agg(["mean", "size"]))
    cv["cast_share_by_placement"] = {k: {"share": round(float(v["mean"]), 4), "n": int(v["size"])}
                                     for k, v in by_rank.iterrows()}
    cv["cast_share_miss_congeniality"] = round(float(t[t.miss_congeniality == 1].cast_later.mean()), 4)
    return {"coefficients": coefs, "cv": cv, "n": int(len(t)), "n_cast": int(y.sum()),
            "n_seasons": int(t.season_id.nunique())}


# ----------------------------------------------------------------------------- main

def main():
    con = duckdb.connect(str(DB), read_only=True)
    seasons, apps, res = load(con)
    con.close()
    fitted = seasons[(seasons.family != "excluded") & seasons.completed]
    notes = [
        "Seasons still airing (no winner yet) are not fitted: "
        + ", ".join(seasons[~seasons.completed].season_id) + ". They get live curves in `unfolding`.",
        "Chile (The Switch Drag Race, cl-01, cl-02) is left out of all models: its duel format, "
        "returns and lack of critiques make its track record not comparable.",
        "Main seasons and returning formats (All Stars and versus) are fitted separately; "
        "`final_placement.coefficients` are for main seasons.",
        "Queens without a final rank (disqualified, Misua, the mole Raven) are left out of model A "
        "and D; they still appear in the unfolding curves while they competed.",
        "The record counts competitive placements only (win/high/safe/low/bottom); the "
        "elimination and the finale are the result, not the record.",
        "`safe` means safe or unknown: seasons with few recovered critiques have few highs/lows.",
    ]

    # ---- A and C
    tables, results_a = {}, {}
    for col in ("placement", "outcome"):
        tables[col] = queen_season_table(seasons, apps, res, col)
    qs = tables["placement"]
    fit_rows = qs[qs.completed & qs.final_rank.notna()]
    cv_a, per_a = {}, {}
    for fam in ("main", "returning"):
        tf = fit_rows[fit_rows.family == fam]
        cv_a[fam], per_a[fam] = evaluate_a(tf, A_BASE)
        cv_a[fam]["baselines"] = baselines_a(tf)
    ctx_cv, _ = evaluate_a(fit_rows[fit_rows.family == "main"], A_CONTEXT)
    cv_a["main"]["with_context_interactions"] = ctx_cv

    main_rows = fit_rows[fit_rows.family == "main"]
    ex = exploded_sets(main_rows)
    mA = GroupedLogit().fit(ex[A_BASE], ex.group, ex.chosen, ex.season_id)
    wA = winner_sets(main_rows)
    mW = GroupedLogit().fit(wA[A_BASE], wA.group, wA.chosen, wA.season_id)
    # rates are shares (0..1); report effects per 0.1 (one in ten episodes) for readability
    coefs = coef_table(A_BASE, mA)
    for c in coefs:
        if c["name"].endswith("_rate"):
            for k in ("estimate", "lo", "hi"):
                c[k] = round(c[k] / 10, 4)
            c["meaning"] += "; log-odds of placing higher per +0.1 in the rate"
        else:
            c["meaning"] += "; log-odds of placing higher per standard deviation (6 years)"
    ret_rows = fit_rows[fit_rows.family == "returning"]
    exr = exploded_sets(ret_rows)
    mAr = GroupedLogit().fit(exr[A_BASE], exr.group, exr.chosen, exr.season_id)
    coefs_ret = coef_table(A_BASE, mAr, scale=0.1)

    per_season = []
    for fam in ("main", "returning"):
        for p in per_a[fam]:
            per_season.append({**p, "family": fam})

    # C: codes only
    oc = tables["outcome"]
    oc_rows = oc[oc.completed & oc.final_rank.notna() & (oc.family == "main")]
    cv_codes, per_codes = evaluate_a(oc_rows, A_BASE)
    # seasons where critiques add something
    hl = res[res.placement.isin(["high", "low"]) & ~res.outcome.isin(["high", "low"])]
    recovered = hl.groupby("season_id").size()
    rich = [s for s in main_rows.season_id.unique() if recovered.get(s, 0) >= 10]
    d_crit = {p["season_id"]: p["spearman"] for p in per_a["main"]}
    d_code = {p["season_id"]: p["spearman"] for p in per_codes}
    diffs = np.array([d_crit[s] - d_code[s] for s in sorted(d_crit)])
    diffs_rich = np.array([d_crit[s] - d_code[s] for s in sorted(rich)])
    wil = stats.wilcoxon(diffs[diffs != 0]) if (diffs != 0).sum() > 5 else None
    wil_rich = stats.wilcoxon(diffs_rich[diffs_rich != 0]) if (diffs_rich != 0).sum() > 5 else None

    # ---- B (both vocabularies, for C as well)
    unf = {}
    for col in ("placement", "outcome"):
        t, pred_eps = unfolding_table(seasons, apps, res, col)
        t, fits, season_coefs = run_unfolding(t, seasons, pred_eps)
        unf[col] = (t, pred_eps, fits, *summarise_unfolding(t, seasons, pred_eps), season_coefs)
    t_b, pred_eps, fits_b, useasons, fav_from, upsets, cv_b, coefs_b = unf["placement"]
    cv_b_codes = unf["outcome"][-2]
    calib = {"raw": calibration(t_b, "p_raw"), "calibrated": calibration(t_b, "p_win")}
    in_range = t_b[t_b.completed]
    # what-if page: each season's model and coded events, to replay any scenario
    for us in useasons:
        us.update(coefs_b[us["season_id"]])
        us["events"] = season_events(res[res.season_id == us["season_id"]], "placement")

    def fav_summary(fav, fam):
        f = [x for x in fav if x["family"] == fam]
        shares = [x["share_of_season"] for x in f if x["share_of_season"] is not None]
        return {"n_seasons": len(f),
                "winner_favourite_at_end": len(shares),
                "median_share_when_settled": round(float(np.median(shares)), 4) if shares else None,
                "settled_by_halfway": int(sum(s <= 0.5 for s in shares))}

    def a_summary(cv, per):
        return {"mean_spearman": cv["mean_spearman"], "median_spearman": cv["median_spearman"],
                "top_pick_is_winner": cv["top_pick_is_winner"],
                "winner_log_loss": cv["winner_log_loss"],
                "rank_loglik_per_stage": cv["rank_loglik_per_stage"]}

    hlv = {
        "with_critiques": {**a_summary(cv_a["main"], per_a["main"]),
                           "unfolding_winner_log_loss": cv_b["main"]["winner_log_loss"],
                           "unfolding_top_pick_by_quarter": cv_b["main"]["top_pick_is_winner_by_quarter"]},
        "codes_only": {**a_summary(cv_codes, per_codes),
                       "unfolding_winner_log_loss": cv_b_codes["main"]["winner_log_loss"],
                       "unfolding_top_pick_by_quarter": cv_b_codes["main"]["top_pick_is_winner_by_quarter"]},
        "n_seasons": len(diffs),
        "seasons_better_with_critiques": int((diffs > 0).sum()),
        "seasons_worse_with_critiques": int((diffs < 0).sum()),
        "mean_spearman_gain": round(float(diffs.mean()), 4),
        "wilcoxon_p": None if wil is None else round(float(wil.pvalue), 6),
        "critique_rich_seasons": {"n": len(rich), "rule": ">= 10 queen-episodes turned high/low by critiques",
                                  "mean_spearman_gain": round(float(diffs_rich.mean()), 4),
                                  "wilcoxon_p": None if wil_rich is None else round(float(wil_rich.pvalue), 6)},
    }
    gain = hlv["mean_spearman_gain"]
    hlv["conclusion"] = (
        f"With the recovered HIGH/LOW the main-season placement model ranks queens better in "
        f"{hlv['seasons_better_with_critiques']} of {len(diffs)} held-out seasons (worse in "
        f"{hlv['seasons_worse_with_critiques']}); mean Spearman {hlv['codes_only']['mean_spearman']:.3f} "
        f"-> {hlv['with_critiques']['mean_spearman']:.3f} (gain {gain:+.3f}, Wilcoxon p = "
        f"{hlv['wilcoxon_p']:.2g}). Held-out winner log loss "
        f"{hlv['codes_only']['winner_log_loss']:.3f} -> {hlv['with_critiques']['winner_log_loss']:.3f}.")

    # ---- D
    cast_t = casting_table(seasons, apps, res, qs)
    casting = run_casting(cast_t)
    cutoff = DATA_DATE.replace(year=DATA_DATE.year - CASTING_MIN_YEARS).isoformat()
    casting["censoring"] = (
        f"Only main seasons (no Chile) that premiered on or before {cutoff}, i.e. at least "
        f"{CASTING_MIN_YEARS} years before the data date {DATA_DATE.isoformat()}, so every queen had "
        f"at least {CASTING_MIN_YEARS} years in which she could be cast. Years of exposure enter as "
        "log(years since premiere). Recent seasons are still under-counted (a queen may yet be cast), "
        "and casts announced but not yet aired are not in the data.")

    # ---- findings
    by_q = cv_b["main"]["top_pick_is_winner_by_quarter"]
    fs_main = fav_summary(fav_from, "main")
    top_up = [u for u in upsets if u["family"] == "main"][:3]
    coef_by = {c["name"]: c for c in coefs}
    coef_w = {c["name"]: c for c in coef_table(A_BASE, mW)}
    cast_cv = casting["cv"]
    findings = [
        {"title": "The shape of a record, without its length, gets about half the order right",
         "text": (f"From rates alone (not how long she lasted), the model's held-out order agrees with the "
                  f"true final order at mean Spearman {cv_a['main']['mean_spearman']:.2f} across "
                  f"{cv_a['main']['n_seasons']} main seasons (win rate alone: "
                  f"{cv_a['main']['baselines']['win_rate_only']['mean_spearman']:.2f}); its top pick won "
                  f"{cv_a['main']['top_pick_is_winner']:.0%} of them."),
         "numbers": {"mean_spearman": cv_a["main"]["mean_spearman"],
                     "top_pick_is_winner": cv_a["main"]["top_pick_is_winner"],
                     "win_rate_only_top_pick": cv_a["main"]["baselines"]["win_rate_only"]["top_pick_is_winner"],
                     "n_seasons": cv_a["main"]["n_seasons"]}},
        {"title": "Wins and highs sort the field; bottoms only cost the crown",
         "text": (f"For the whole order, per extra tenth of episodes a win moves the log-odds of placing "
                  f"higher by {coef_by['win_rate']['estimate']:+.2f}, a high by "
                  f"{coef_by['high_rate']['estimate']:+.2f}, a low by {coef_by['low_rate']['estimate']:+.2f} "
                  f"and a bottom by {coef_by['bottom_rate']['estimate']:+.2f} (safe is the reference): "
                  f"once survival is taken out, lows and bottoms barely separate queens. For the win itself "
                  f"they do: per tenth, {coef_w['bottom_rate']['estimate'] / 10:+.2f} for bottoms and "
                  f"{coef_w['win_rate']['estimate'] / 10:+.2f} for wins."),
         "numbers": {**{c["name"]: c["estimate"] for c in coefs},
                     **{"winner_" + c["name"]: round(c["estimate"] / 10, 4)
                        for c in coef_table(A_BASE, mW) if c["name"].endswith("_rate")}}},
        {"title": "When is the winner already the favourite?",
         "text": (f"In {fs_main['winner_favourite_at_end']} of {fs_main['n_seasons']} main seasons the "
                  f"eventual winner was the model's favourite going into the finale; for those, she "
                  f"became the lasting favourite at a median {fs_main['median_share_when_settled']:.0%} of the "
                  f"way through, and by halfway in {fs_main['settled_by_halfway']} seasons. The top pick "
                  f"is the winner in {by_q[0]:.0%}, {by_q[1]:.0%}, {by_q[2]:.0%} and {by_q[3]:.0%} of "
                  f"episodes in each quarter of the season."),
         "numbers": {**fs_main, "top_pick_by_quarter": by_q}},
        {"title": "Biggest comebacks",
         "text": "Winners with the lowest win probability in the second half of their season: " + "; ".join(
             f"{u['name']} ({u['season_id']}, {u['min_p_win']:.1%} after episode {u['episode']}, "
             f"{u['n_remaining']} left)" for u in top_up) + ".",
         "numbers": {u["season_id"]: u["min_p_win"] for u in top_up}},
        {"title": "The recovered HIGH/LOW pays off", "text": hlv["conclusion"],
         "numbers": {"gain": gain, "codes_only": hlv["codes_only"]["mean_spearman"],
                     "with_critiques": hlv["with_critiques"]["mean_spearman"],
                     "wilcoxon_p": hlv["wilcoxon_p"]}},
        {"title": "Who gets invited back",
         "text": (f"{casting['n_cast']} of {casting['n']} main-season queens (seasons at least "
                  f"{CASTING_MIN_YEARS} years old) were later cast in an All Stars or versus season. "
                  f"Held-out AUC {cast_cv['auc']:.2f} (final placement alone: {cast_cv['auc_rank_only']:.2f}). "
                  f"Miss Congeniality winners were cast {cast_cv['cast_share_miss_congeniality']:.0%} of the time."),
         "numbers": {"auc": cast_cv["auc"], "auc_rank_only": cast_cv["auc_rank_only"],
                     "base_rate": cast_cv["base_rate"], **{
                         f"share_{k.replace(' ', '_')}": v["share"]
                         for k, v in cast_cv["cast_share_by_placement"].items()}}},
    ]

    out = {
        "meta": {
            "method": ("A: rank-ordered (Plackett-Luce) conditional logit on smoothed track-record rates, "
                       "plus a winner-only conditional logit; B: conditional logit for the season winner "
                       "among the queens remaining after each episode, on record counts so far; "
                       "C: A and B refitted with progress-table codes only; D: logistic regression with "
                       "season-clustered errors. All evaluated leave-one-season-out."),
            "fitted_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "data_date": DATA_DATE.isoformat(),
            "n_queen_seasons": int(len(fit_rows)),
            "n_queen_seasons_main": int(len(main_rows)),
            "n_queen_seasons_returning": int(len(ret_rows)),
            "seasons_used": sorted(fitted.season_id),
            "notes": notes,
        },
        "final_placement": {
            "coefficients": coefs,
            "coefficients_returning": coefs_ret,
            "winner_model_coefficients": coef_table(A_BASE, mW, scale=1.0),
            "cv": cv_a,
            "per_season": per_season,
        },
        "unfolding": {
            "coefficients": {fam: coef_table(B_FEATS, m) for fam, m in fits_b.items()},
            "cv": cv_b,
            "calibration": calib,
            "calibration_method": ("Score times tau = exp(a + b * log(queens left / 8)), (a, b) fitted on the other "
                                   "seasons' held-out predictions; main seasons only (returning seasons: tau = 1)."),
            "ranges": {"level": 0.8, "draws": N_DRAWS, "seed": DRAW_SEED,
                       "covered": round(float(((in_range.p_lo <= in_range.p_win) & (in_range.p_win <= in_range.p_hi)).mean()), 4),
                       "median_width": round(float((in_range.p_hi - in_range.p_lo).median()), 4),
                       "median_width_when_p_over_0.2": round(float((in_range.p_hi - in_range.p_lo)[in_range.p_win > 0.2].median()), 4),
                       "method": ("Coefficients drawn from a normal with the season-clustered covariance of the model "
                                  "the season's probabilities came from; 10th and 90th percentile of 200 draws.")},
            "seasons": useasons,
            "winner_favourite_from": fav_from,
            "winner_favourite_summary": {f: fav_summary(fav_from, f) for f in ("main", "returning")},
            "upsets": upsets[:15],
        },
        "high_low_value": hlv,
        "all_stars_casting": casting,
        "findings": findings,
    }
    for c in out["final_placement"]["winner_model_coefficients"]:
        c["meaning"] += "; log-odds of winning per unit (rates are 0..1)"
    for fam in out["unfolding"]["coefficients"].values():
        for c in fam:
            c["meaning"] += "; log-odds of winning per extra one"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {OUT}")
    print(json.dumps({"A": {k: v for k, v in cv_a["main"].items()}, "A_ret": cv_a["returning"],
                      "B": cv_b, "C": {k: v for k, v in hlv.items()},
                      "D": casting["cv"], "D_coef": casting["coefficients"],
                      "fav": out["unfolding"]["winner_favourite_summary"], "upsets": upsets[:8],
                      "coefA": coefs, "coefW": out["final_placement"]["winner_model_coefficients"],
                      "coefB": out["unfolding"]["coefficients"]}, indent=1, default=str))


if __name__ == "__main__":
    main()
