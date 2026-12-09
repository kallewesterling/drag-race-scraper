"""Lip sync strength: a Bradley–Terry model with a Gaussian prior on queen strengths.

    uv run --group analysis python analysis/lipsync_model.py

Reads output/dragrace.duckdb, writes output/analysis/lipsync.json.
Method, choices and results: docs/models/lipsync.md.

Model, for a pair (a, b) compared in one lip sync:

    logit P(a beats b) = theta_a - theta_b
                         + b_assassin * assassin
                         + b_prev_elim  * (prev_a - prev_b) * [elimination lip sync]
                         + b_prev_other * (prev_a - prev_b) * [any other lip sync]

theta ~ N(0, prior_sd^2) per queen, prior_sd chosen by the Laplace approximation to the
marginal likelihood. assassin is +1 when a is the lip sync assassin, -1 when b is.
prev_x = lip syncs queen x already did earlier in the same season. Fit = MAP (Newton
on the exact gradient and Hessian), uncertainty = Laplace (inverse Hessian at the MAP).
Deterministic: no random numbers are drawn.
"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")       # small problem: single-threaded BLAS
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import json  # noqa: E402
import math  # noqa: E402
from dataclasses import dataclass  # noqa: E402
from datetime import datetime, timezone  # noqa: E402
from pathlib import Path  # noqa: E402

import duckdb  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import statsmodels.api as sm  # noqa: E402
from scipy import optimize, stats  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "output" / "dragrace.duckdb"
OUT = ROOT / "output" / "analysis" / "lipsync.json"

SPLIT_DATE = "2023-01-01"          # validation: train on seasons premiering before this
MIN_RANKED = 4                     # decided lip syncs needed to be ranked
PRIOR_GRID = [0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.5]
BETA_SD = 2.0                      # weak prior on the covariates
COVARIATES = ["assassin", "prev_lipsyncs_elimination", "prev_lipsyncs_other"]
STAKES = ["elimination", "win", "final", "return", "other"]
TOP, BOTTOM = {"won", "tie_won"}, {"lost", "tie_lost"}


# ---------------------------------------------------------------------------
# fitting
# ---------------------------------------------------------------------------

@dataclass
class Fit:
    theta: np.ndarray            # queen strengths (not centred)
    beta: np.ndarray             # covariate effects
    cov: np.ndarray | None       # Laplace covariance of [theta, beta]
    prior_sd: float
    loglik: float
    log_evidence: float | None
    converged: bool

    def eta(self, a, b, X=None):
        e = self.theta[a] - self.theta[b]
        if X is not None and X.shape[1]:
            e = e + X @ self.beta
        return e

    @property
    def x(self):
        return np.concatenate([self.theta, self.beta])


def _design_matrix(a, b, X, n):
    m = len(a)
    D = np.zeros((m, n + X.shape[1]))
    D[np.arange(m), a] += 1
    D[np.arange(m), b] -= 1
    D[:, n:] = X
    return D


def _objective(x, D, y, w, prec):
    eta = D @ x
    ll = -(w * (y * np.logaddexp(0, -eta) + (1 - y) * np.logaddexp(0, eta))).sum()
    p = 0.5 * (1 + np.tanh(eta / 2))          # overflow-free logistic
    nlp = -ll + 0.5 * (prec * x * x).sum()
    grad = -D.T @ (w * (y - p)) + prec * x
    return nlp, grad, ll, p


def fit_bt(a, b, y, w=None, n_queens=None, prior_sd=1.0, X=None, laplace=True, x0=None) -> Fit:
    """MAP Bradley–Terry fit with a N(0, prior_sd^2) prior on strengths.

    a, b: integer queen indices of each pair; y: 1 if a won, 0 if b won, 0.5 for a tie;
    w: pair weights (default 1); X: covariates (pairs x k, signed from a's side).
    """
    a, b = np.asarray(a, int), np.asarray(b, int)
    y = np.asarray(y, float)
    m = len(a)
    w = np.ones(m) if w is None else np.asarray(w, float)
    n = int(max(a.max(), b.max()) + 1) if n_queens is None else n_queens
    X = np.zeros((m, 0)) if X is None else np.asarray(X, float).reshape(m, -1)
    D = _design_matrix(a, b, X, n)
    prec = np.concatenate([np.full(n, prior_sd ** -2), np.full(X.shape[1], BETA_SD ** -2)])
    x0 = np.zeros(n + X.shape[1]) if x0 is None else x0

    def hess(x):
        p = 0.5 * (1 + np.tanh((D @ x) / 2))
        return (D.T * (w * p * (1 - p))) @ D + np.diag(prec)

    res = optimize.minimize(lambda x: _objective(x, D, y, w, prec)[:2], x0, jac=True,
                            hess=hess, method="trust-exact", options={"gtol": 1e-6})
    _, _, ll, _ = _objective(res.x, D, y, w, prec)
    theta, beta = res.x[:n].copy(), res.x[n:].copy()
    cov = logev = None
    if laplace:
        H = hess(res.x)
        cov = np.linalg.inv(H)
        _, logdet = np.linalg.slogdet(H)
        # log marginal likelihood (Laplace), dropping terms that do not depend on prior_sd
        logev = float(ll - 0.5 * (theta ** 2).sum() / prior_sd ** 2 - n * math.log(prior_sd)
                      - 0.5 * logdet)
    return Fit(theta, beta, cov, prior_sd, float(ll), logev, bool(res.success))


def centred(fit: Fit, n: int):
    """Ratings centred on the average queen, with Laplace standard errors of the contrast."""
    theta = fit.theta - fit.theta.mean()
    S = fit.cov[:n, :n]
    var = np.diag(S) - 2 * S.mean(axis=1) + S.mean()
    return theta, np.sqrt(np.maximum(var, 0))


def choose_prior_sd(a, b, y, w, n, X, grid=PRIOR_GRID):
    """Empirical Bayes: the prior_sd on the grid with the highest Laplace evidence."""
    best, table = None, []
    for sd in grid:
        f = fit_bt(a, b, y, w, n, sd, X)
        table.append((sd, f.log_evidence))
        if best is None or f.log_evidence > best.log_evidence:
            best = f
    return best, table


# ---------------------------------------------------------------------------
# data
# ---------------------------------------------------------------------------

def load(con):
    parts = con.sql("""
        SELECT p.lipsync_id, p.queen_id, p.role, p.result, l.season_id, l.episode, l.seq,
               l.song, l.artist, l.participant_header AS header, l.eliminated_text,
               s.format, s.franchise_id, s.premiere_date, e.air_date, r.outcome AS ep_outcome
        FROM lipsync_participants p
        JOIN lipsyncs l USING (lipsync_id)
        JOIN seasons s USING (season_id)
        LEFT JOIN episodes e ON e.season_id = l.season_id AND e.episode = l.episode
        LEFT JOIN (SELECT season_id, episode, queen_id, string_agg(outcome, ',') AS outcome
                   FROM results GROUP BY ALL) r     -- results can hold 2 rows per queen-episode
               ON r.season_id = l.season_id AND r.episode = l.episode AND r.queen_id = p.queen_id
        WHERE p.queen_id IS NOT NULL
        ORDER BY l.season_id, l.episode, l.seq, p.queen_id""").df()
    lipsyncs = con.sql("""SELECT l.*, s.format, s.franchise_id, s.premiere_date
                          FROM lipsyncs l JOIN seasons s USING (season_id)""").df()
    names = dict(con.sql("SELECT queen_id, name FROM queens").fetchall())
    return parts, lipsyncs, names


def stake_of(header: str, outcomes: list[str]) -> str:
    """What was at stake, from the column heading and the lip syncers' episode results."""
    h = (header or "").lower().strip()
    oc = {o for x in outcomes if isinstance(x, str) for o in x.split(",")}
    if (h.startswith(("final", "semifinal")) or "top 2" in h or "top two" in h
            or oc & {"winner", "runner_up"}):
        return "final"
    if h.startswith("eliminated") or oc & {"returned", "returned_lost"}:
        return "return"
    if "top" in h or "challenge winner" in h or "(elimination)" in h or (oc and oc <= {"win", "high"}):
        return "win"
    if "bottom" in h or oc & {"bottom", "eliminated", "quit", "low", "disqualified"}:
        return "elimination"
    return "other"


def merge_split_ties(parts):
    """Two rows for one lip sync (same episode and song, same two queens, opposite
    results) are one tie written as two lines: a double sashay when both rows name an
    eliminated queen, else a double shantay. Returns (parts, merged id pairs)."""
    parts = parts.copy()
    merged = []
    keyed = parts.groupby("lipsync_id").agg(
        season_id=("season_id", "first"), episode=("episode", "first"),
        song=("song", "first"), qs=("queen_id", lambda s: tuple(sorted(s))),
        res=("result", lambda s: tuple(sorted(s))))
    for _, grp in keyed.groupby(["season_id", "episode", "song", "qs"]):
        if len(grp) != 2 or len(grp.qs.iloc[0]) != 2 or any(r != ("lost", "won") for r in grp.res):
            continue
        first, second = sorted(grp.index)
        r1 = parts.loc[parts.lipsync_id == first].set_index("queen_id").result
        r2 = parts.loc[parts.lipsync_id == second].set_index("queen_id").result
        if not (r1 != r2.reindex(r1.index)).all():
            continue
        out = parts.loc[parts.lipsync_id.isin([first, second])].groupby("lipsync_id").eliminated_text.first()
        both_out = all(isinstance(v, str) and v.strip() for v in out)
        parts = parts[parts.lipsync_id != second]
        parts.loc[parts.lipsync_id == first, "result"] = "tie_lost" if both_out else "tie_won"
        merged.append([first, second])
    return parts, merged


def build_pairs(parts):
    """One row per compared pair. Each lip sync has total weight 1, spread evenly over its
    pairs. A tie (double shantay / sashay) is a pair with y = 0.5."""
    decided = parts[parts.result != "no_result"].sort_values(["season_id", "episode", "seq", "queen_id"])
    prev = decided.groupby(["season_id", "queen_id"]).cumcount()
    prev = dict(zip(zip(decided.lipsync_id, decided.queen_id), prev))
    rows, dropped = [], []
    for lid, grp in decided.groupby("lipsync_id", sort=True):
        top = grp[grp.result.isin(TOP)]
        bot = grp[grp.result.isin(BOTTOM)]
        pairs = [(t, o, 1.0) for t in top.itertuples() for o in bot.itertuples()]
        for side in (top, bot):
            tied = list(side[side.result.str.startswith("tie")].itertuples())
            pairs += [(tied[i], tied[j], 0.5) for i in range(len(tied)) for j in range(i + 1, len(tied))]
        if not pairs:
            dropped.append(lid)
            continue
        first = grp.iloc[0]
        stake = stake_of(first.header, list(grp[grp.role == "lipsyncer"].ep_outcome))
        for p, q, y in pairs:
            rows.append(dict(
                lipsync_id=lid, season_id=first.season_id, franchise_id=first.franchise_id,
                format=first.format, premiere_date=first.premiere_date,
                date=first.air_date or first.premiere_date,
                episode=first.episode, seq=first.seq, stake=stake, song=first.song, artist=first.artist,
                a=p.queen_id, b=q.queen_id, y=y,
                assassin=int(p.role == "assassin") - int(q.role == "assassin"),
                dprev=prev[(lid, p.queen_id)] - prev[(lid, q.queen_id)],
                weight=1.0 / len(pairs)))
    return pd.DataFrame(rows), dropped


def design(pairs, idx):
    a = pairs.a.map(idx).to_numpy()
    b = pairs.b.map(idx).to_numpy()
    elim = (pairs.stake == "elimination").to_numpy(float)
    X = np.column_stack([pairs.assassin.to_numpy(float),
                         pairs.dprev.to_numpy(float) * elim,
                         pairs.dprev.to_numpy(float) * (1 - elim)])
    return a, b, pairs.y.to_numpy(float), pairs.weight.to_numpy(float), X


def _sigmoid(e):
    return 0.5 * (1 + np.tanh(np.asarray(e) / 2))


# ---------------------------------------------------------------------------
# validation
# ---------------------------------------------------------------------------

def _metrics(p, y, w):
    p = np.clip(p, 1e-9, 1 - 1e-9)
    ll = -(w * (y * np.log(p) + (1 - y) * np.log(1 - p))).sum() / w.sum()
    dec = y != 0.5
    hit = np.where(p[dec] == 0.5, 0.5, ((p[dec] > 0.5) == (y[dec] == 1)).astype(float))
    acc = (w[dec] * hit).sum() / w[dec].sum()
    return round(float(ll), 4), round(float(acc), 4)


def _record_prob(rec, a, b):
    """Win record so far, smoothed: (wins + ties/2 + 1) / (lip syncs + 2), compared BT-style."""
    def r(q):
        wn, n = rec.get(q, (0.0, 0.0))
        return (wn + 1) / (n + 2)
    ra, rb = r(a), r(b)
    return ra / (ra + rb)


def _update_record(rec, df):
    for t in df.itertuples():
        for q, s in ((t.a, t.y), (t.b, 1 - t.y)):
            wn, n = rec.get(q, (0.0, 0.0))
            rec[q] = (wn + s * t.weight, n + t.weight)


def validate(pairs):
    pairs = pairs.sort_values(["date", "season_id", "episode", "seq"]).reset_index(drop=True)
    train = pairs[pairs.premiere_date < SPLIT_DATE]
    test = pairs[pairs.premiere_date >= SPLIT_DATE].copy()
    queens = sorted(set(pairs.a) | set(pairs.b))
    idx = {q: i for i, q in enumerate(queens)}
    n = len(queens)

    a, b, y, w, X = design(train, idx)
    fit, evidence = choose_prior_sd(a, b, y, w, n, X)
    ta, tb, ty, tw, tX = design(test, idx)
    preds = {"coin_flip": np.full(len(test), 0.5)}
    preds["model_before_2023"] = _sigmoid(fit.eta(ta, tb, tX))
    preds["model_before_2023_no_covariates"] = _sigmoid(fit.theta[ta] - fit.theta[tb])
    rec_static = {}
    _update_record(rec_static, train)
    preds["record_before_2023"] = np.array([_record_prob(rec_static, t.a, t.b) for t in test.itertuples()])

    # updating: before each test air date, refit on every lip sync aired earlier
    p_upd, p_rec = np.empty(len(test)), np.empty(len(test))
    x0 = fit.x
    test["_pos"] = np.arange(len(test))
    for date, grp in test.groupby("date", sort=True):
        past = pairs[pairs.date < date]
        pa, pb, py, pw, pX = design(past, idx)
        f = fit_bt(pa, pb, py, pw, n, fit.prior_sd, pX, laplace=False, x0=x0)
        x0 = f.x
        ga, gb, _, _, gX = design(grp, idx)
        p_upd[grp._pos] = _sigmoid(f.eta(ga, gb, gX))
        rec = {}
        _update_record(rec, past)
        p_rec[grp._pos] = [_record_prob(rec, t.a, t.b) for t in grp.itertuples()]
    preds["record_so_far"] = p_rec
    preds["model_updating"] = p_upd

    ll, acc = {}, {}
    for name, p in preds.items():
        ll[name], acc[name] = _metrics(p, ty, tw)
    seen = np.array([(t.a in rec_static) and (t.b in rec_static) for t in test.itertuples()])
    by_stake = {}
    for s in STAKES:
        m = (test.stake == s).to_numpy()
        if m.sum() >= 10:
            by_stake[s] = dict(n_pairs=int(m.sum()), **{
                k: dict(zip(("log_loss", "accuracy"), _metrics(preds[k][m], ty[m], tw[m])))
                for k in ("coin_flip", "record_so_far", "model_updating")})
    return {
        "split": f"Train: lip syncs from seasons premiering before {SPLIT_DATE}. Test: seasons "
                 f"premiering on or after it. '_before_2023' predictions use only the training fit; "
                 f"'_so_far' and 'updating' use every lip sync aired before the test lip sync's "
                 f"air date (any franchise), refitting the model each air date. Each lip sync "
                 f"weighs 1; ties count in log-loss (y = 0.5) but not in accuracy.",
        "n_test": int(test.lipsync_id.nunique()),
        "n_test_pairs": int(len(test)),
        "n_train": int(train.lipsync_id.nunique()),
        "prior_sd_train": fit.prior_sd,
        "prior_sd_evidence_train": [dict(prior_sd=s, log_evidence=round(e, 3)) for s, e in evidence],
        "covariates_train": {c: round(float(v), 3) for c, v in zip(COVARIATES, fit.beta)},
        "log_loss": ll, "accuracy": acc,
        "share_test_pairs_both_queens_seen_before_2023": round(float(seen.mean()), 3),
        "both_seen_before_2023": {k: dict(zip(("log_loss", "accuracy"), _metrics(p[seen], ty[seen], tw[seen])))
                                  for k, p in preds.items()},
        "by_stake": by_stake,
    }


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def _ci(est, se):
    return round(float(est - 1.96 * se), 3), round(float(est + 1.96 * se), 3)


def main():
    con = duckdb.connect(str(DB), read_only=True)
    raw, lipsyncs, names = load(con)
    parts, merged = merge_split_ties(raw)
    pairs, dropped = build_pairs(parts)
    queens = sorted(set(pairs.a) | set(pairs.b))
    idx = {q: i for i, q in enumerate(queens)}
    n = len(queens)

    a, b, y, w, X = design(pairs, idx)
    fit, evidence = choose_prior_sd(a, b, y, w, n, X)
    rating, se = centred(fit, n)
    beta_se = np.sqrt(np.diag(fit.cov)[n:])

    # sensitivity fits
    sens = {}
    for label, kw in {
        "every_pair_weight_1": dict(w=None, X=X, keep=slice(None)),
        "ties_dropped": dict(w=w, X=X, keep=y != 0.5),
        "no_covariates": dict(w=w, X=None, keep=slice(None)),
    }.items():
        k = kw["keep"]
        ww = None if kw["w"] is None else kw["w"][k]
        XX = None if kw["X"] is None else kw["X"][k]
        f, ev = choose_prior_sd(a[k], b[k], y[k], ww, n, XX)
        r = f.theta - f.theta.mean()
        sens[label] = dict(prior_sd=f.prior_sd,
                           corr_with_main=round(float(np.corrcoef(r, rating)[0, 1]), 3),
                           max_abs_diff=round(float(np.abs(r - rating).max()), 3),
                           covariates={c: round(float(v), 3) for c, v in zip(COVARIATES, f.beta)})
    # fixed wider prior, to show what the ranking looks like when strength is allowed to vary more
    f_wide = fit_bt(a, b, y, w, n, 0.5, X)
    r_wide, se_wide = centred(f_wide, n)

    # per-queen records over the lip syncs used
    used = parts[parts.lipsync_id.isin(set(pairs.lipsync_id)) & (parts.result != "no_result")]
    rec = used.assign(win=used.result == "won", loss=used.result == "lost",
                      tie=used.result.str.startswith("tie")).groupby("queen_id").agg(
        n_lipsyncs=("lipsync_id", "nunique"), wins=("win", "sum"), losses=("loss", "sum"),
        ties=("tie", "sum"), seasons=("season_id", lambda s: sorted(set(s))))
    qrows = []
    for q in queens:
        i = idx[q]
        r = rec.loc[q]
        lo, hi = _ci(rating[i], se[i])
        qrows.append(dict(queen_id=q, name=names.get(q, q), rating=round(float(rating[i]), 3),
                          se=round(float(se[i]), 3), lo=lo, hi=hi,
                          n_lipsyncs=int(r.n_lipsyncs), wins=int(r.wins), losses=int(r.losses),
                          ties=int(r.ties), seasons=r.seasons,
                          ranked=bool(r.n_lipsyncs >= MIN_RANKED),
                          rating_prior_sd_0_5=round(float(r_wide[i]), 3)))
    qdf = pd.DataFrame(qrows).sort_values(["rating", "queen_id"], ascending=[False, True])
    ranked = qdf[qdf.ranked]
    wide_rank = qdf[qdf.ranked].sort_values("rating_prior_sd_0_5", ascending=False)

    # effects
    meanings = {
        "assassin": "Extra log-odds of winning for the lip sync assassin, beyond her rating. "
                    "0 = assassins win as often as their strength predicts.",
        "prev_lipsyncs_elimination": "Change in log-odds of winning an elimination lip sync per lip "
                                     "sync the queen already did earlier in the same season (relative "
                                     "to her opponent). Negative = repeat lip syncers go home more.",
        "prev_lipsyncs_other": "The same for every other lip sync (for the win, finale, return, smackdown).",
    }
    effects = []
    for j, c in enumerate(COVARIATES):
        lo, hi = _ci(fit.beta[j], beta_se[j])
        effects.append(dict(name=c, estimate=round(float(fit.beta[j]), 3), lo=lo, hi=hi,
                            scale="log-odds", meaning=meanings[c]))
    effects.append(dict(name="queen_strength_sd", estimate=fit.prior_sd, lo=None, hi=None, scale="log-odds",
                        meaning="Spread (sd) of lip sync strength between queens, chosen by marginal "
                                "likelihood (empirical Bayes). A queen 2 sd above average beats an "
                                f"average queen {_sigmoid(2 * fit.prior_sd):.1%} of the time."))

    # Q2: assassins
    ass = used[used.role == "assassin"]
    ass_counts = ass.result.value_counts().to_dict()
    ass_pairs = pairs[pairs.assassin != 0]
    aa, ab, _, _, aX = design(ass_pairs, idx)
    sgn = ass_pairs.assassin.to_numpy()
    ass_y = np.where(sgn > 0, ass_pairs.y, 1 - ass_pairs.y)
    noass = pairs.assassin.to_numpy() == 0
    f_na = fit_bt(a[noass], b[noass], y[noass], w[noass], n, fit.prior_sd, X[noass][:, 1:], laplace=False)
    eta_na = (f_na.theta[aa] - f_na.theta[ab] + aX[:, 1:] @ f_na.beta) * sgn
    p_expected = float(_sigmoid(eta_na).mean())
    ass_rate = float(ass_y.mean())
    j_ass = COVARIATES.index("assassin")

    # repeat lip syncers
    dec = pairs[(pairs.dprev != 0) & (pairs.y != 0.5)]
    more_wins = (dec.dprev > 0) == (dec.y == 1)
    rep_by_stake = more_wins.groupby(dec.stake).agg(["mean", "size"])

    # Q3: placement in main seasons vs rating
    app = con.sql("""
        WITH r AS (
            SELECT season_id, queen_id,
                   count(*) FILTER (WHERE outcome IN ('win','high','safe','low','bottom','eliminated')) AS n_ep,
                   count(*) FILTER (WHERE won_challenge) AS wins,
                   count(*) FILTER (WHERE placement = 'high') AS highs,
                   count(*) FILTER (WHERE in_bottom) AS bottoms
            FROM results GROUP BY ALL)
        SELECT a.season_id, a.queen_id, a.final_rank, a.is_winner, s.n_queens, r.*
        FROM appearances a JOIN seasons s USING (season_id) JOIN r USING (season_id, queen_id)
        WHERE s.format = 'main' AND a.final_rank IS NOT NULL""").df()
    app["rating"] = app.queen_id.map(dict(zip(qdf.queen_id, qdf.rating)))
    insea = set(zip(pairs.season_id, pairs.a)) | set(zip(pairs.season_id, pairs.b))
    app = app[np.array([(s, q) in insea for s, q in zip(app.season_id, app.queen_id)]) & (app.n_ep > 0)].copy()
    app["placement_score"] = (1 - (app.final_rank - 1) / (app.n_queens.clip(lower=2) - 1)).clip(0, 1)
    for c in ("wins", "highs", "bottoms"):
        app[f"{c}_per_episode"] = app[c] / app.n_ep
    sd_rating = float(app.rating.std())
    app["rating_z"] = (app.rating - app.rating.mean()) / sd_rating     # per sd of rating
    rho, rho_p = stats.spearmanr(app.rating, app.placement_score)
    cols = ["rating_z", "wins_per_episode", "highs_per_episode", "bottoms_per_episode"]
    groups = pd.factorize(app.season_id)[0]
    ols = sm.OLS(app.placement_score, sm.add_constant(app[cols])).fit(
        cov_type="cluster", cov_kwds={"groups": groups})
    ols0 = sm.OLS(app.placement_score, sm.add_constant(app[cols[1:]])).fit()
    logit = sm.Logit(app.is_winner.astype(float), sm.add_constant(app[cols])).fit(disp=0)
    win_mean = app.groupby("is_winner").rating_z.mean()

    # findings data
    ls_used = lipsyncs[lipsyncs.lipsync_id.isin(set(pairs.lipsync_id))].copy()
    ls_used["tie"] = ls_used.lipsync_id.isin(set(pairs[pairs.y == 0.5].lipsync_id))
    ls_used["era"] = pd.cut(ls_used.premiere_date.str[:4].astype(int), [2008, 2014, 2018, 2022, 2026],
                            labels=["2009-14", "2015-18", "2019-22", "2023-26"])
    tie_by_era = ls_used.groupby("era", observed=True).tie.agg(["mean", "size"])
    tie_by_fr = ls_used.groupby("franchise_id").tie.agg(["mean", "size"])
    tie_by_fr = tie_by_fr[tie_by_fr["size"] >= 15].sort_values("mean", ascending=False)
    all_ls = lipsyncs[lipsyncs.song.notna() & (lipsyncs.song != "TBA")].assign(
        song=lambda d: d.song.str.strip(), artist=lambda d: d.artist.fillna("").str.strip())
    songs = all_ls.groupby(["song", "artist"]).size().sort_values(ascending=False).head(8)
    songs_multi = int((all_ls.groupby(["song", "artist"]).size() > 1).sum())
    artists = (all_ls.artist.fillna("").str.split(r"\s+(?:and|&|feat\.|ft\.|featuring|with|x)\s+|,\s*", regex=True)
               .explode().str.strip())
    artists = artists[artists != ""].value_counts().head(8)

    validation = validate(pairs)
    vl, va = validation["log_loss"], validation["accuracy"]

    n_excl0 = int(((ranked.lo > 0) | (ranked.hi < 0)).sum())
    top = ranked.head(10)
    notes = [
        f"Lip syncs used: {pairs.lipsync_id.nunique()} of {len(lipsyncs)} rows in `lipsyncs` "
        f"({len(merged)} ties written as two rows were merged into one; the rest have no comparable "
        f"pair: showcase/no-result performances, single-queen rows, one unaired lip sync).",
        "Pairs: every winner against every loser of the same lip sync; queens tied together "
        "(double shantay or sashay) form a pair with outcome 1/2. Winners are not compared with "
        "each other, nor losers with each other, unless tied.",
        "Weights: each lip sync carries total weight 1, split evenly over its pairs (a 1-vs-3 "
        "smackdown gives three pairs of weight 1/3), because one performance judged once is one "
        "observation, not three.",
        f"rating is on the log-odds scale, centred on the average of all {n} queens who lip synced; "
        "two queens 0.1 apart: the stronger wins about 52.5% when nothing else differs.",
        f"prior_sd is the empirical-Bayes choice over the grid {PRIOR_GRID}. It is small: lip sync "
        "outcomes carry little evidence of a lasting, queen-specific strength.",
        f"Ranked queens have at least {MIN_RANKED} decided lip syncs ({int(qdf.ranked.sum())} queens); "
        f"{n_excl0} of them have a 95% interval that excludes 0.",
        "rating_prior_sd_0_5 is the same model with a fixed, wider prior (sd 0.5): it ranks almost "
        "the same way but spreads ratings more. Use rating for claims; the wider version only for display.",
        "seasons lists the seasons in which the queen lip synced (assassins: the season they appeared "
        "in as assassin).",
        "Sensitivity (prior sd re-chosen each time): " + "; ".join(
            f"{k}: sd {v['prior_sd']}, correlation with main ratings {v['corr_with_main']}"
            for k, v in sens.items()) + ".",
    ]

    findings = [
        dict(title="Repeat lip syncers go home",
             text=f"In elimination lip syncs, each earlier lip sync in the same season changes a queen's "
                  f"log-odds of winning by {fit.beta[1]:+.2f} (95% {_ci(fit.beta[1], beta_se[1])[0]:+.2f} to "
                  f"{_ci(fit.beta[1], beta_se[1])[1]:+.2f}), after her own strength. Raw: when one queen has lip "
                  f"synced more often this season, she wins only {more_wins.mean():.0%} of {len(dec)} decided "
                  f"pairs ({rep_by_stake.loc['elimination', 'mean']:.0%} of {int(rep_by_stake.loc['elimination', 'size'])} "
                  f"in elimination lip syncs, {rep_by_stake.loc['final', 'mean']:.0%} of "
                  f"{int(rep_by_stake.loc['final', 'size'])} in finales). The judges weigh the whole track record, "
                  f"not just the performance.",
             numbers=dict(effect_elimination=round(float(fit.beta[1]), 3),
                          effect_elimination_ci=list(_ci(fit.beta[1], beta_se[1])),
                          effect_other=round(float(fit.beta[2]), 3),
                          effect_other_ci=list(_ci(fit.beta[2], beta_se[2])),
                          raw_share_more_experienced_wins=round(float(more_wins.mean()), 3),
                          raw_n=int(len(dec)),
                          raw_by_stake={k: dict(share=round(float(v["mean"]), 3), n=int(v["size"]))
                                        for k, v in rep_by_stake.iterrows()})),
        dict(title="Assassins win about as often as expected",
             text=f"Lip sync assassins (US All Stars 5, 6 and 8) won {ass_counts.get('won', 0)}, lost "
                  f"{ass_counts.get('lost', 0)} and tied {ass_counts.get('tie_won', 0) + ass_counts.get('tie_lost', 0)} "
                  f"of {len(ass_pairs)} decided lip syncs ({ass_rate:.0%}, ties as halves). Ratings fitted "
                  f"without those lip syncs predicted {p_expected:.0%}. Assassin effect "
                  f"{fit.beta[j_ass]:+.2f} log-odds (95% {_ci(fit.beta[j_ass], beta_se[j_ass])[0]:+.2f} to "
                  f"{_ci(fit.beta[j_ass], beta_se[j_ass])[1]:+.2f}): no evidence either way.",
             numbers=dict(won=int(ass_counts.get("won", 0)), lost=int(ass_counts.get("lost", 0)),
                          tied=int(ass_counts.get("tie_won", 0) + ass_counts.get("tie_lost", 0)),
                          n=int(len(ass_pairs)), win_rate=round(ass_rate, 3),
                          expected_without_assassin_lipsyncs=round(p_expected, 3),
                          effect=round(float(fit.beta[j_ass]), 3),
                          effect_ci=list(_ci(fit.beta[j_ass], beta_se[j_ass])))),
        dict(title="Lip sync strength and placement",
             text=f"Among {len(app)} main-season queens who lip synced, rating and placement go together "
                  f"(Spearman {rho:.2f}). With challenge wins, highs and bottoms per episode held fixed, "
                  f"one sd of rating is worth {ols.params['rating_z']:+.3f} on a 0-1 placement scale "
                  f"(95% {ols.conf_int().loc['rating_z', 0]:+.3f} to {ols.conf_int().loc['rating_z', 1]:+.3f}); "
                  f"season winners average {win_mean.get(True, np.nan):+.2f} sd. R² rises from {ols0.rsquared:.2f} "
                  f"to {ols.rsquared:.2f}. Partly mechanical: losing a lip sync ends a run, so winning them "
                  f"is how a queen places higher.",
             numbers=dict(n=int(len(app)), spearman=round(float(rho), 3), spearman_p=float(f"{rho_p:.3g}"),
                          rating_sd=round(sd_rating, 3),
                          ols_coefs={k: round(float(v), 4) for k, v in ols.params.items()},
                          ols_rating_ci=[round(float(v), 4) for v in ols.conf_int().loc["rating_z"]],
                          ols_r2=round(float(ols.rsquared), 3), ols_r2_without_rating=round(float(ols0.rsquared), 3),
                          logit_winner_rating_z=round(float(logit.params["rating_z"]), 3),
                          logit_winner_rating_z_ci=[round(float(v), 3) for v in logit.conf_int().loc["rating_z"]],
                          logit_winner_coefs={k: round(float(v), 3) for k, v in logit.params.items()},
                          mean_rating_z_winners=round(float(win_mean.get(True, np.nan)), 3),
                          mean_rating_z_others=round(float(win_mean.get(False, np.nan)), 3))),
        dict(title="Double shantays and sashays",
             text="Share of lip syncs ending in a tie, by era of the season's premiere: " + ", ".join(
                 f"{e} {r['mean']:.0%} of {int(r['size'])}" for e, r in tie_by_era.iterrows()) +
                  ". Most tie-happy franchises (15+ lip syncs): " + ", ".join(
                 f"{f} {r['mean']:.0%}" for f, r in tie_by_fr.head(3).iterrows()) + ".",
             numbers=dict(by_era={str(e): dict(share=round(float(r["mean"]), 3), n=int(r["size"]))
                                  for e, r in tie_by_era.iterrows()},
                          by_franchise={f: dict(share=round(float(r["mean"]), 3), n=int(r["size"]))
                                        for f, r in tie_by_fr.iterrows()})),
        dict(title="Most lip-synced songs and artists",
             text="Songs: " + "; ".join(f"{s} ({ar}) {c}" for (s, ar), c in songs.head(5).items()) +
                  f". {songs_multi} songs were used more than once. Artists: " +
                  "; ".join(f"{ar} {c}" for ar, c in artists.head(5).items()) + ".",
             numbers=dict(songs=[dict(song=s, artist=ar, n=int(c)) for (s, ar), c in songs.items()],
                          songs_used_more_than_once=songs_multi,
                          artists=[dict(artist=ar, n=int(c)) for ar, c in artists.items()])),
        dict(title="Veterans are more predictable",
             text=f"Only {validation['share_test_pairs_both_queens_seen_before_2023']:.0%} of test pairs "
                  f"had two queens who had lip synced before 2023 (mostly All Stars and versus seasons). On "
                  f"those, the better pre-2023 record picks the winner "
                  f"{validation['both_seen_before_2023']['record_before_2023']['accuracy']:.0%} of the time "
                  f"(log-loss {validation['both_seen_before_2023']['record_before_2023']['log_loss']:.3f}). "
                  f"Some lasting strength exists among returning queens; within a main season it is swamped.",
             numbers=dict(share_pairs=validation["share_test_pairs_both_queens_seen_before_2023"],
                          **validation["both_seen_before_2023"])),
        dict(title="Past results barely predict the next lip sync",
             text=f"On {validation['n_test']} lip syncs from 2023 on, the updating model's log-loss is "
                  f"{vl['model_updating']:.3f} against {vl['coin_flip']:.3f} for a coin flip, and it picks "
                  f"the winner {va['model_updating']:.0%} of the time. Picking the queen with the better "
                  f"win record so far is right {va['record_so_far']:.0%} of the time.",
             numbers=dict(log_loss=vl, accuracy=va)),
    ]

    out = dict(
        meta=dict(method="Bradley-Terry (logistic on rating differences) with a Gaussian prior on queen "
                         "ratings (sd by empirical Bayes), MAP fit, Laplace (inverse Hessian) uncertainty. "
                         "Covariates: assassin; earlier lip syncs in the same season (elimination / other).",
                  fitted_at=datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
                  n_lipsyncs=int(pairs.lipsync_id.nunique()), n_pairs=int(len(pairs)), n_queens=n,
                  prior_sd=fit.prior_sd, min_lipsyncs_ranked=MIN_RANKED, notes=notes,
                  n_ranked=int(qdf.ranked.sum()), n_ranked_interval_excludes_0=n_excl0,
                  prior_sd_evidence=[dict(prior_sd=s, log_evidence=round(e, 3)) for s, e in evidence],
                  converged=fit.converged, sensitivity=sens,
                  stake_counts={k: int(v) for k, v in pairs.drop_duplicates("lipsync_id").stake.value_counts().items()},
                  n_tied_lipsyncs=int(pairs[pairs.y == 0.5].lipsync_id.nunique()),
                  n_multi_queen_lipsyncs=int((pairs.groupby("lipsync_id").size() > 1).sum()),
                  merged_split_ties=merged, dropped_no_pair=dropped,
                  top10_prior_sd_0_5=list(wide_rank.head(10).queen_id)),
        queens=qdf.to_dict(orient="records"),
        effects=effects,
        validation=validation,
        findings=findings,
    )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False, default=_jsonable) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)}: {n} queens, {len(pairs)} pairs, prior_sd {fit.prior_sd}")
    print(top[["name", "rating", "lo", "hi", "n_lipsyncs", "wins", "losses", "ties"]].to_string(index=False))
    for e in effects:
        print(e["name"], e["estimate"], e["lo"], e["hi"])
    print(json.dumps(vl), json.dumps(va))


def _jsonable(o):
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    raise TypeError(type(o))


if __name__ == "__main__":
    main()
