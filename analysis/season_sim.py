"""Episode model and season simulation: who reaches the finale, who goes home next.

The win model (placement_model.py, model B) answers one question: given the record so
far, who wins? This adds a model of each episode and plays the rest of a season out:

E. Episode placement: a rank-ordered (Plackett-Luce) logit over the tiers of an episode,
   win > high > safe > low > bottom (the eliminated queen is in the bottom), on her record
   so far as rates: wins, highs, lows and bottoms divided by (competitive episodes + 2).
F. Elimination: among the bottom queens of an episode with an elimination, who goes
   home (conditional logit, same rates).
S. Simulation, from any point of a season: each later episode is drawn from E (Gumbel
   noise on the scores gives a Plackett-Luce ranking; tier sizes by the rule in
   `tier_sizes`), the eliminated from F, as many as the season really lost then (its count
   of queens left after each episode); the finale is model B's calibrated chance among
   the finalists. Repeated N_SIMS times: P(reaches the finale), P(goes home next episode),
   and a simulated P(wins).

Fitted per family (main, returning) leave-one-season-out, like model B. Airing seasons
use the fit on all completed seasons, and after their last aired episode lose one queen
per episode until the franchise's usual number of finalists.

web/js/whatif-engine.js (simulate) plays the same simulation in the browser for any
scenario; tests/test_whatif_engine.py checks the two agree within simulation noise.

    uv run --group analysis python analysis/season_sim.py      (after placement_model.py)
"""

from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import placement_model as pm  # noqa: E402

OUT = Path("output/analysis/season_sim.json")
TIER = {"win": 0, "high": 1, "safe": 2, "low": 3, "bottom": 4}
FEATS = ["win_r", "high_r", "low_r", "bottom_r"]
N_SIMS = 4000
SEED = 20261210


def rates(c: np.ndarray) -> np.ndarray:
    """counts [..., (wins, highs, lows, bottoms, n)] -> rates [..., 4]"""
    return c[..., :4] / (c[..., 4:5] + 2.0)


def tier_sizes(cur: int, k: int) -> tuple[int, int, int, int]:
    """(wins, highs, lows, bottoms) in a simulated episode with `cur` queens and `k` going home.
    One winner; bottom k + 1 (two when nobody goes home); up to two highs and two lows from
    the rest, half each. Same rule in the engine."""
    b = min(cur - 1, k + 1 if k else 2)
    rest = max(0, cur - 1 - b)
    h = min(2, rest // 2)
    lo = min(2, (rest - h) // 2)
    return 1, h, lo, b


# ----------------------------------------------------------------------------- data

def walk(rows: pd.DataFrame, col: str = "placement") -> list[dict]:
    """Every prediction episode of a season (as placement_model.season_records): who
    competed, their record before it, their tier in it, who went home, and how many
    queens were left after it."""
    rows = rows.sort_values(["episode", "queen_id"])
    queens = sorted(rows.queen_id.unique())
    counts = {q: [0, 0, 0, 0, 0] for q in queens}
    key = {"win": 0, "high": 1, "low": 2, "bottom": 3}
    status = dict.fromkeys(queens, True)
    out = []
    for e, g in rows.groupby("episode", sort=True):
        pred = not g.outcome.isin(pm.FINALE).any() and any(
            o in pm.COMPETITIVE and status[q] for q, o in zip(g.queen_id, g.outcome))
        if pred:
            tier, gone = {}, []
            for q, o, v in zip(g.queen_id, g.outcome, g[col]):
                if status[q] and (o in pm.COMPETITIVE or o == "eliminated"):
                    tier[q] = 4 if o == "eliminated" else TIER.get(v, 2)
                    if o == "eliminated":
                        gone.append(q)
            before = {q: list(counts[q]) for q in tier}
            active_before = [q for q in queens if status[q]]
        for q, o, v in zip(g.queen_id, g.outcome, g[col]):
            if o in pm.COMPETITIVE:
                counts[q][4] += 1
                if v in key:
                    counts[q][key[v]] += 1
            if o in pm.OUT_EVENTS:
                status[q] = False
            elif o == "returned":
                status[q] = True
        if pred:
            out.append({"episode": int(e), "tier": tier, "before": before, "gone": gone,
                        "active_before": active_before, "left": int(sum(status.values())),
                        "active_after": [q for q in queens if status[q]],
                        "after": {q: list(counts[q]) for q in queens if status[q]}})
    return out


def model_rows(walks: dict[str, list[dict]]) -> tuple[pd.DataFrame, pd.DataFrame]:
    rank, elim = [], []
    for sid, eps in walks.items():
        for ep in eps:
            qs = list(ep["tier"])
            if len(qs) < 2:
                continue
            X = rates(np.array([ep["before"][q] for q in qs], float))
            tiers = np.array([ep["tier"][q] for q in qs])
            for r in range(4):
                m = tiers >= r
                ch = tiers == r
                if m.sum() < 2 or not ch[m].any() or ch[m].all():
                    continue
                for i in np.flatnonzero(m):
                    rank.append([sid, f"{sid}|{ep['episode']}|{r}", float(ch[i]), *X[i]])
            bottom = tiers == 4
            gone = np.array([q in ep["gone"] for q in qs])
            if gone.any() and bottom.sum() > gone.sum():
                for i in np.flatnonzero(bottom):
                    elim.append([sid, f"{sid}|{ep['episode']}", float(gone[i]), *X[i]])
    cols = ["season_id", "group", "chosen", *FEATS]
    return pd.DataFrame(rank, columns=cols), pd.DataFrame(elim, columns=cols)


def fit(d: pd.DataFrame) -> pm.GroupedLogit:
    return pm.GroupedLogit().fit(d[FEATS], pd.factorize(d.group)[0], d.chosen, d.season_id)


# ------------------------------------------------------------------------ simulation

def simulate(counts: np.ndarray, targets: list[int], ep_coef, el_coef, b_coef, b_temp,
             rng: np.random.Generator, n_sims: int = N_SIMS) -> dict:
    """Play the rest of a season from `counts` (queens still in x 5) through the future
    episodes' counts of queens left (`targets`), then the finale.
    Returns per queen P(finale), P(out in the next episode) (None if the next is the
    finale) and P(wins)."""
    Q = len(counts)
    C = np.repeat(counts[None].astype(float), n_sims, 0)
    alive = np.ones((n_sims, Q), bool)
    out_next = None
    gumbel = lambda: -np.log(-np.log(rng.uniform(1e-12, 1.0, (n_sims, Q))))
    cur = Q
    for j, target in enumerate(targets):
        k = max(0, min(cur - 1, cur - target))
        w, h, lo, b = tier_sizes(cur, k)
        perf = rates(C) @ ep_coef + gumbel()
        perf[~alive] = -np.inf
        pos = np.argsort(np.argsort(-perf, axis=1, kind="stable"), axis=1, kind="stable")
        live = pos < cur
        bottom = live & (pos >= cur - b)
        gone = np.zeros_like(alive)
        if k:
            v = rates(C) @ el_coef + gumbel()
            v[~bottom] = -np.inf
            top = np.argsort(-v, axis=1, kind="stable")[:, :k]
            np.put_along_axis(gone, top, True, axis=1)
        C[..., 0] += pos == 0
        C[..., 1] += (pos >= 1) & (pos < 1 + h)
        C[..., 2] += (pos >= cur - b - lo) & (pos < cur - b)
        C[..., 3] += bottom & ~gone
        C[..., 4] += live & ~gone
        alive &= ~gone
        if j == 0:
            out_next = gone.mean(0)
        cur -= k
    s = (C[..., :4] @ np.asarray(b_coef)) * float(pm.temperature(b_temp, cur))
    s[~alive] = -np.inf
    s -= s.max(1, keepdims=True)
    e = np.exp(s)
    p_win = (e / e.sum(1, keepdims=True)).mean(0)
    return {"p_finale": alive.mean(0), "p_out_next": out_next, "p_win": p_win}


def usual_finalists(seasons: pd.DataFrame, walks: dict, sid: str) -> int:
    s = seasons.set_index("season_id")
    same = [x for x in seasons[(seasons.franchise_id == s.franchise_id[sid]) & seasons.completed].sort_values("premiere_date").season_id
            if walks.get(x)]
    if not same:
        same = [x for x in seasons[(seasons.family == s.family[sid]) & seasons.completed].sort_values("premiere_date").season_id
                if walks.get(x)]
    return walks[same[-1]][-1]["left"]


# ----------------------------------------------------------------------------- run

def main():
    con = duckdb.connect(str(pm.DB), read_only=True)
    seasons, apps, res = pm.load(con)
    con.close()
    B = {s["season_id"]: s for s in json.loads(Path(pm.OUT).read_text())["unfolding"]["seasons"]}
    walks = {s.season_id: walk(res[res.season_id == s.season_id]) for s in seasons.itertuples() if s.family != "excluded"}
    walks = {k: v for k, v in walks.items() if v}
    rank, elim = model_rows(walks)
    fam = seasons.set_index("season_id").family
    comp = seasons.set_index("season_id").completed
    winners = set(apps[apps.is_winner].season_id + "|" + apps[apps.is_winner].queen_id)
    rng = np.random.default_rng(SEED)

    fits, params, out_seasons, evals = {}, {}, [], []
    for f in ("main", "returning"):
        done = [s for s in walks if fam[s] == f and comp[s]]
        rk, el = rank[rank.season_id.isin(done)], elim[elim.season_id.isin(done)]
        fits[f] = (fit(rk), fit(el))
        for sid in sorted(s for s in walks if fam[s] == f):
            if comp[sid]:
                m_ep, m_el = fit(rk[rk.season_id != sid]), fit(el[el.season_id != sid])
            else:
                m_ep, m_el = fits[f]
            eps = walks[sid]
            targets = [ep["left"] for ep in eps]
            if not comp[sid]:
                fin = usual_finalists(seasons, walks, sid)
                while targets[-1] > fin:
                    targets.append(targets[-1] - 1)
            params[sid] = {"ep": [round(float(c), 6) for c in m_ep.coef_], "el": [round(float(c), 6) for c in m_el.coef_],
                           "targets": targets}
            b = B[sid]
            # snapshots: before the first episode, then after each (the win model's points)
            snaps = [(0, eps[0]["active_before"], {q: [0] * 5 for q in eps[0]["active_before"]})]
            snaps += [(ep["episode"], ep["active_after"], ep["after"]) for ep in eps]
            rows = []
            for i, (e, qs, cnt) in enumerate(snaps):
                fut = targets[i:]
                r = simulate(np.array([cnt[q] for q in qs], float), fut, m_ep.coef_, m_el.coef_, b["coef"], b["temp"], rng)
                for j, q in enumerate(qs):
                    rows.append({"episode": e, "queen_id": q, "p_finale": round(float(r["p_finale"][j]), 4),
                                 "p_out_next": None if r["p_out_next"] is None else round(float(r["p_out_next"][j]), 4),
                                 "p_win_sim": round(float(r["p_win"][j]), 4)})
                    if comp[sid] and i < len(eps):
                        nxt = eps[i] if i < len(eps) else None
                        evals.append({"season_id": sid, "family": f, "i": i, "n": len(qs), "queen_id": q,
                                      "p_finale": r["p_finale"][j], "p_out_next": r["p_out_next"][j], "p_win_sim": r["p_win"][j],
                                      "finalist": q in eps[-1]["active_after"], "out_next": q in nxt["gone"],
                                      "n_out_next": len(nxt["gone"]), "n_final": eps[-1]["left"],
                                      "winner": f"{sid}|{q}" in winners})
            out_seasons.append({"season_id": sid, "family": f, "airing": not bool(comp[sid]), **params[sid], "snapshots": rows})
        print(f"{f}: simulated {len([s for s in walks if fam[s] == f])} seasons", flush=True)

    ev = pd.DataFrame(evals)
    # model B's own (calibrated) chance at the same points, for comparison
    bwin = {(s, e, q["queen_id"]): p for s, x in B.items() for q in x["queens"] for e, p in zip(x["episodes"], q["p_win"])}
    snap_ep = {(sid, i): (0 if i == 0 else walks[sid][i - 1]["episode"]) for sid in walks for i in range(len(walks[sid]) + 1)}
    ev["p_win_b"] = [bwin.get((s, snap_ep[(s, i)], q)) for s, i, q in zip(ev.season_id, ev.i, ev.queen_id)]

    def scores(d, p, y, base):
        p = d[p].clip(1e-6, 1 - 1e-6)
        yy = d[y].astype(float)
        ll = -(yy * np.log(p) + (1 - yy) * np.log(1 - p)).mean()
        bb = d[base].clip(1e-6, 1 - 1e-6)
        ll0 = -(yy * np.log(bb) + (1 - yy) * np.log(1 - bb)).mean()
        return {"brier": round(float(((d[p.name] - yy) ** 2).mean()), 5), "log_loss": round(float(ll), 4),
                "brier_baseline": round(float(((d[base] - yy) ** 2).mean()), 5), "log_loss_baseline": round(float(ll0), 4),
                "n": int(len(d))}

    def bins(d, p, y):
        b = pd.cut(d[p], [0, .05, .1, .2, .3, .4, .5, .6, .7, .8, .9, 1.0001], right=False)
        g = d.groupby(b, observed=True).agg(n=(p, "size"), predicted=(p, "mean"), actual=(y, "mean"))
        return [{"from": float(i.left), "to": min(float(i.right), 1.0), "n": int(r.n),
                 "predicted": round(float(r.predicted), 4), "actual": round(float(r.actual), 4)} for i, r in g.iterrows()]

    cv = {}
    for f in ("main", "returning"):
        d = ev[ev.family == f].copy()
        d["base_out"] = d.n_out_next / d.n
        d["base_fin"] = d.n_final / d.n
        d["base_win"] = 1 / d.n
        nx = d[d.n_out_next > 0]
        early = d[d.n > d.n_final]
        wb = d[d.p_win_b.notna()]
        cv[f] = {
            "out_next": {**scores(nx, "p_out_next", "out_next", "base_out"), "bins": bins(nx, "p_out_next", "out_next"),
                         "favourite_to_go_went": round(float(nx.loc[nx.groupby(["season_id", "i"]).p_out_next.idxmax()].out_next.mean()), 4),
                         "random_pick_went": round(float(nx.groupby(["season_id", "i"]).base_out.first().mean()), 4),
                         "baseline_note": "baseline: every queen equally likely (queens going home / queens left)"},
            "finale": {**scores(early, "p_finale", "finalist", "base_fin"), "bins": bins(early, "p_finale", "finalist"),
                       "baseline_note": "baseline: finalists / queens left"},
            "win": {"simulated": scores(wb, "p_win_sim", "winner", "base_win"), "win_model": scores(wb, "p_win_b", "winner", "base_win"),
                    "note": "the simulation's chance of winning against model B's, at the same points"},
        }
    coefs = {f: {"episode": pm.coef_table(FEATS, m_ep), "elimination": pm.coef_table(FEATS, m_el)} for f, (m_ep, m_el) in fits.items()}
    meaning = {"win_r": "wins so far / (competitive episodes + 2)", "high_r": "highs so far / (episodes + 2)",
               "low_r": "lows so far / (episodes + 2)", "bottom_r": "bottoms survived so far / (episodes + 2)"}
    for f in coefs.values():
        for k, tab in f.items():
            for c in tab:
                c["meaning"] = meaning[c["name"]] + ("; log-odds of a better placement per unit" if k == "episode"
                                                     else "; log-odds of going home from the bottom per unit")
    m = cv["main"]
    findings = [
        {"title": "Who goes home next is hard to call, but not random",
         "text": (f"In main seasons it did not see, the queen the simulation thought likeliest to go home did go home in "
                  f"{m['out_next']['favourite_to_go_went']:.0%} of episodes with an elimination; a queen picked at random, "
                  f"{m['out_next']['random_pick_went']:.0%}. Log loss {m['out_next']['log_loss']:.3f} against "
                  f"{m['out_next']['log_loss_baseline']:.3f} if every queen were equally likely.")},
        {"title": "Reaching the finale is easier to see coming",
         "text": (f"Its chances of reaching the finale, at every point before the last episode, score a Brier "
                  f"{m['finale']['brier']:.3f} against {m['finale']['brier_baseline']:.3f} for an equal share, and they "
                  f"mean what they say: queens given 60–70% made the finale "
                  + next((f"{b['actual']:.0%}" for b in m['finale']['bins'] if b['from'] == 0.6), "–")
                  + " of the time (main seasons, held out).")},
        {"title": "Simulating the season doesn't beat the win model at its own question",
         "text": (f"For the winner, the simulation's log loss is {m['win']['simulated']['log_loss']:.3f} and the win model's "
                  f"{m['win']['win_model']['log_loss']:.3f} (lower is better), so the site keeps the win model's chance "
                  f"and uses the simulation for the finale and the next elimination.")},
    ]
    out = {"meta": {"method": __doc__.split("\n\n")[1].strip(), "n_sims": N_SIMS, "seed": SEED,
                    "fitted_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
                    "tier_rule": tier_sizes.__doc__.split("\n", 1)[1].strip()},
           "coefficients": coefs, "cv": cv, "findings": findings, "seasons": out_seasons}
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {OUT}")
    print(json.dumps({"cv": {f: {k: {kk: vv for kk, vv in v.items() if kk != "bins"} for k, v in c.items()} for f, c in cv.items()},
                      "coef": {f: {k: [(c["name"], c["estimate"], c["lo"], c["hi"]) for c in t] for k, t in x.items()} for f, x in coefs.items()}},
                     indent=1, default=str))


if __name__ == "__main__":
    main()
