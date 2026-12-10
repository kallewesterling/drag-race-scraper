"""Strength by kind of challenge: is anyone especially good at Snatch Game, or sewing?

G. Each episode's placement (win > high > safe > low > bottom, as in season_sim.py's model
   E) is a rank-ordered logit whose score for a queen is her general strength plus her
   strength at that episode's kind of challenge:

       score(q, episode) = general[q] + specific[q, kind]

   One strength per queen across her whole career (every season, every franchise), so a
   queen's All Stars Snatch Game counts with her first one. Both parts are shrunk toward 0
   by normal priors (penalised likelihood, a ridge); their spreads are chosen on held-out
   episodes (one in five, by a fixed hash), including a spread of 0 for the specific part,
   which is the test: *do kinds of challenge matter beyond general strength at all?*
H. Does winning a given kind of challenge predict the crown, beyond the record? For main
   seasons, a conditional logit for the season's winner on the track-record rates (as in
   placement model A) plus "won a <kind> challenge", one kind at a time.

Writes output/analysis/challenges.json. Deterministic.

    uv run --group analysis python analysis/challenge_model.py
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from scipy import optimize

sys.path.insert(0, str(Path(__file__).resolve().parent))
import placement_model as pm  # noqa: E402

OUT = Path("output/analysis/challenges.json")
TIER = {"win": 0, "high": 1, "safe": 2, "low": 3, "bottom": 4}
KINDS = ["snatch_game", "design", "ball", "makeover", "acting", "comedy", "roast", "music",
         "rusical", "talent_show", "dance"]
LABEL = {"snatch_game": "Snatch Game", "design": "Design (sewing)", "ball": "Balls",
         "makeover": "Makeovers", "acting": "Acting", "comedy": "Comedy and stand-up", "roast": "Roasts",
         "music": "Music (girl groups, verses)", "rusical": "Rusicals", "talent_show": "Talent shows",
         "dance": "Dance", "other": "Everything else"}
GRID_G = [0.25, 0.35, 0.5, 0.7, 1.0]
GRID_S = [0.0, 0.1, 0.25, 0.5]
MEANINGFUL = 2.0   # held-out log-likelihood units: less than this is no evidence (about p = 0.05 for one parameter)


def held_out(key: str) -> bool:
    return int(hashlib.sha1(key.encode()).hexdigest(), 16) % 5 == 0


# ----------------------------------------------------------------------------- data

def episode_rows(con) -> pd.DataFrame:
    """One row per (queen, episode) competing, with her tier and the episode's kind."""
    seasons, apps, res = pm.load(con)
    kind = dict(((s, e), k) for s, e, k in con.execute("SELECT season_id, episode, challenge_type FROM episodes").fetchall())
    out = []
    for s in seasons.itertuples():
        if s.family == "excluded" or not s.completed:   # finished seasons only: no half-seasons, no spoilers
            continue
        r = res[res.season_id == s.season_id].sort_values(["episode", "queen_id"])
        status = dict.fromkeys(r.queen_id.unique(), True)
        for e, g in r.groupby("episode", sort=True):
            pred = not g.outcome.isin(pm.FINALE).any() and any(
                o in pm.COMPETITIVE and status[q] for q, o in zip(g.queen_id, g.outcome))
            for q, o, v in zip(g.queen_id, g.outcome, g.placement):
                if pred and status[q] and (o in pm.COMPETITIVE or o == "eliminated"):
                    k = kind.get((s.season_id, e)) or "other"
                    out.append({"season_id": s.season_id, "family": s.family, "episode": int(e), "queen_id": q,
                                "tier": 4 if o == "eliminated" else TIER.get(v, 2),
                                "kind": k if k in KINDS else "other"})
                if o in pm.OUT_EVENTS:
                    status[q] = False
                elif o == "returned":
                    status[q] = True
    return pd.DataFrame(out)


def stages(d: pd.DataFrame) -> pd.DataFrame:
    """Explode each episode's tiers into choice sets (as season_sim.model_rows)."""
    rows = []
    for (sid, e), g in d.groupby(["season_id", "episode"], sort=True):
        if len(g) < 2:
            continue
        for r in range(4):
            m = g[g.tier >= r]
            ch = m.tier == r
            if len(m) < 2 or not ch.any() or ch.all():
                continue
            rows.append(m.assign(group=f"{sid}|{e}|{r}", chosen=ch.astype(float), ep_key=f"{sid}|{e}"))
    return pd.concat(rows, ignore_index=True)


# ----------------------------------------------------------------------------- model

class SkillModel:
    """Rank-ordered logit with score general[q] + specific[q, kind], ridge-penalised."""

    def __init__(self, sd_general: float, sd_specific: float):
        self.sg, self.ss = sd_general, sd_specific

    def fit(self, d: pd.DataFrame, nq: int, nqk: int):
        d = d.sort_values("gid", kind="stable")
        self.q, self.qk = d.qi.to_numpy(), d.qki.to_numpy()
        y = d.chosen.to_numpy()
        gid = d.gid.to_numpy()
        starts = np.r_[0, np.flatnonzero(np.diff(gid)) + 1]
        g = np.repeat(np.arange(len(starts)), np.diff(np.r_[starts, len(gid)]))
        nch = np.add.reduceat(y, starts)
        use_s = self.ss > 0

        def unpack(x):
            return x[:nq], (x[nq:] if use_s else np.zeros(nqk))

        def f(x):
            a, b = unpack(x)
            s = a[self.q] + b[self.qk]
            m = np.maximum.reduceat(s, starts)
            e = np.exp(s - m[g])
            z = np.add.reduceat(e, starts)
            p = e / z[g]
            ll = (y * s).sum() - (nch * (np.log(z) + m)).sum()
            r = y - nch[g] * p
            ga = np.bincount(self.q, r, nq) - a / self.sg ** 2
            pen = (a @ a) / (2 * self.sg ** 2)
            if use_s:
                gb = np.bincount(self.qk, r, nqk) - b / self.ss ** 2
                pen += (b @ b) / (2 * self.ss ** 2)
                return -(ll - pen), -np.r_[ga, gb]
            return -(ll - pen), -ga

        x0 = np.zeros(nq + (nqk if use_s else 0))
        res = optimize.minimize(f, x0, jac=True, method="L-BFGS-B", options={"maxiter": 3000, "gtol": 1e-7})
        self.general, self.specific = unpack(res.x)
        # approximate standard deviations: diagonal of the penalised information
        s = self.general[self.q] + self.specific[self.qk]
        m = np.maximum.reduceat(s, starts)
        e = np.exp(s - m[g])
        p = e / np.add.reduceat(e, starts)[g]
        w = nch[g] * p * (1 - p)
        self.sd_general = 1 / np.sqrt(np.bincount(self.q, w, nq) + 1 / self.sg ** 2)
        self.sd_specific = (1 / np.sqrt(np.bincount(self.qk, w, nqk) + 1 / self.ss ** 2)) if use_s else np.zeros(nqk)
        return self

    def loglik(self, d: pd.DataFrame) -> float:
        s = self.general[d.qi.to_numpy()] + self.specific[d.qki.to_numpy()]
        out = 0.0
        for _, gg in pd.DataFrame({"g": d.gid.to_numpy(), "s": s, "y": d.chosen.to_numpy()}).groupby("g"):
            out += (gg.s[gg.y == 1] - np.logaddexp.reduce(gg.s.values)).sum()
        return out


# ------------------------------------------------------------------ does winning X predict the crown?

def crown_by_kind(con, eps: pd.DataFrame) -> list[dict]:
    seasons, apps, res = pm.load(con)
    t = pm.queen_season_table(seasons, apps, res, "placement")
    t = t[t.completed & t.final_rank.notna() & (t.family == "main")].copy()
    wins = eps[(eps.tier == 0) & (eps.family == "main")]
    out = []
    base = pm.winner_sets(t)
    m0 = pm.GroupedLogit().fit(base[pm.A_BASE], base.group, base.chosen, base.season_id)
    for k in KINDS:
        won = set(wins[wins.kind == k].season_id + "|" + wins[wins.kind == k].queen_id)
        tt = t.assign(won_k=[float(f"{s}|{q}" in won) for s, q in zip(t.season_id, t.queen_id)])
        n_won = int(tt.won_k.sum())
        if n_won < 15:
            continue
        w = pm.winner_sets(tt)
        feats = pm.A_BASE + ["won_k"]
        m = pm.GroupedLogit().fit(w[feats], w.group, w.chosen, w.season_id)
        b, se = m.coef_[-1], m.se_[-1]
        crowned = int(tt[(tt.won_k == 1) & tt.is_winner].shape[0])
        seasons_with = tt[tt.won_k == 1].season_id.nunique()
        out.append({"kind": k, "label": LABEL[k], "queens_who_won_one": n_won, "seasons": int(seasons_with),
                    "went_on_to_win": crowned, "share_crowned": round(crowned / n_won, 4),
                    "estimate": round(float(b), 4), "lo": round(float(b - 1.96 * se), 4), "hi": round(float(b + 1.96 * se), 4),
                    "loglik_gain": round(float(m.loglik_ - m0.loglik_), 3),
                    "meaning": "extra log-odds of winning the season for having won one, beyond the track-record rates"})
    out.sort(key=lambda r: -r["estimate"])
    return out


# ----------------------------------------------------------------------------- run

def main():
    con = duckdb.connect(str(pm.DB), read_only=True)
    eps = episode_rows(con)
    names = dict(con.execute("SELECT queen_id, name FROM queens").fetchall())
    st = stages(eps)
    qi = {q: i for i, q in enumerate(sorted(st.queen_id.unique()))}
    qk_keys = sorted(set(zip(st.queen_id, st.kind)))
    qki = {k: i for i, k in enumerate(qk_keys)}
    st["qi"] = st.queen_id.map(qi)
    st["qki"] = [qki[(q, k)] for q, k in zip(st.queen_id, st.kind)]
    st["gid"] = pd.factorize(st.group, sort=True)[0]
    test = st.ep_key.map(held_out)
    tr, te = st[~test], st[test]
    grid = []
    for sg in GRID_G:
        for ss in GRID_S:
            m = SkillModel(sg, ss).fit(tr, len(qi), len(qki))
            grid.append({"sd_general": sg, "sd_specific": ss, "heldout_loglik": round(float(m.loglik(te)), 2)})
            print(grid[-1], flush=True)
    best = max(grid, key=lambda g: g["heldout_loglik"])
    best_general_only = max((g for g in grid if g["sd_specific"] == 0), key=lambda g: g["heldout_loglik"])
    zero = SkillModel(1e-9, 0.0).fit(tr, len(qi), len(qki))   # nobody differs: the baseline
    m = SkillModel(best["sd_general"], best["sd_specific"]).fit(st, len(qi), len(qki))

    # per kind: the strongest queens at it (general + specific), among those who did one
    counts = eps.groupby(["queen_id", "kind"]).agg(n=("tier", "size"), wins=("tier", lambda t: int((t == 0).sum())),
                                                  bottoms=("tier", lambda t: int((t == 4).sum()))).reset_index()
    cnt = {(r.queen_id, r.kind): r for r in counts.itertuples()}
    top, specific_top = {}, {}
    for k in KINDS:
        rows = []
        for (q, kk), i in qki.items():
            if kk != k:
                continue
            c = cnt[(q, k)]
            tot = m.general[qi[q]] + m.specific[i]
            sd = float(np.hypot(m.sd_general[qi[q]], m.sd_specific[i]))
            rows.append({"queen_id": q, "name": names.get(q, q), "strength": round(float(tot), 3),
                         "lo": round(float(tot - 1.645 * sd), 3), "hi": round(float(tot + 1.645 * sd), 3),
                         "specific": round(float(m.specific[i]), 3), "general": round(float(m.general[qi[q]]), 3),
                         "challenges": int(c.n), "wins": int(c.wins), "bottoms": int(c.bottoms)})
        rows.sort(key=lambda r: (-r["strength"], r["queen_id"]))
        top[k] = rows[:10]
        specific_top[k] = sorted(rows, key=lambda r: (-r["specific"], r["queen_id"]))[:5]
    spread = {k: round(float(np.std([m.specific[i] for (q, kk), i in qki.items() if kk == k])), 4) for k in KINDS + ["other"]}
    general = sorted(({"queen_id": q, "name": names.get(q, q), "general": round(float(m.general[i]), 3),
                       "lo": round(float(m.general[i] - 1.645 * m.sd_general[i]), 3),
                       "hi": round(float(m.general[i] + 1.645 * m.sd_general[i]), 3),
                       "episodes": int((eps.queen_id == q).sum()),
                       "seasons": sorted(eps[eps.queen_id == q].season_id.unique().tolist())}
                      for q, i in qi.items()), key=lambda r: (-r["general"], r["queen_id"]))[:25]

    crown = crown_by_kind(con, eps)
    gain = best["heldout_loglik"] - best_general_only["heldout_loglik"]
    n_te = int(te.chosen.sum())
    general_gain = best_general_only["heldout_loglik"] - zero.loglik(te)
    findings = [
        {"title": "Specialists exist" if gain >= MEANINGFUL else "No queen is a specialist, as far as the data can tell",
         "text": (f"Give every queen one strength for her whole career, and the episodes the model did not see are predicted "
                  f"better than if all queens were equal (held-out log likelihood {zero.loglik(te):.1f} → "
                  f"{best_general_only['heldout_loglik']:.1f}, over {n_te} choices). Add a separate strength for each kind of "
                  f"challenge (Snatch Game, sewing, acting, …) and it "
                  + (f"improves further ({best['heldout_loglik']:.1f})." if gain >= MEANINGFUL else
                     f"barely moves ({best['heldout_loglik']:.1f}): who does well in one kind of challenge does about as well "
                     f"in the others. The Snatch Game queen and the seamstress are, mostly, just the strong queen."))},
    ]
    if crown:
        c0 = crown[0]
        sg = next((c for c in crown if c["kind"] == "snatch_game"), None)
        findings.append({"title": "Does a Snatch Game win predict the crown?",
                         "text": ((f"{sg['went_on_to_win']} of {sg['queens_who_won_one']} main-season Snatch Game winners won their season "
                                   f"({sg['share_crowned']:.0%}). Beyond what the rest of the record says, a Snatch Game win adds "
                                   f"{sg['estimate']:+.2f} to the log-odds of winning (95% interval {sg['lo']:+.2f} to {sg['hi']:+.2f})"
                                   + (": not distinguishable from any other win." if sg['lo'] < 0 < sg['hi'] else ".") + " ")
                                  if sg else "")
                                 + (lambda sig: (f"Of the {len(crown)} kinds tested, only "
                                    + ", ".join(f"{c['label'].lower()} ({c['estimate']:+.2f}, {c['lo']:+.2f} to {c['hi']:+.2f})" for c in sig)
                                    + f" stand{'s' if len(sig) == 1 else ''} out; with {len(crown)} tests, one such result is "
                                    "about as likely as not by chance alone.") if sig else
                                    f"None of the {len(crown)} kinds tested stands out from wins in general.")(
                                     [c for c in crown if c["lo"] > 0 or c["hi"] < 0])})
    out = {"meta": {"method": __doc__.split("\n\n")[1].strip(), "fitted_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
                    "n_placements": int(len(eps)), "n_queens": len(qi), "n_choice_sets": int(st.gid.nunique()),
                    "kinds": {k: LABEL[k] for k in KINDS + ["other"]},
                    "intervals": "90%, from the diagonal of the penalised information (approximate)",
                    "note": ("challenge_type is a keyword heuristic (dragrace/challenges.py); 'other' includes episodes it could not "
                             "classify. Strength is on the log-odds scale of the episode ranking: +1 multiplies the odds of "
                             "placing above an average queen by e (2.7).")},
           "selection": {"grid": grid, "chosen": best, "best_without_specific": best_general_only,
                         "heldout_loglik_no_differences": round(zero.loglik(te), 2), "heldout_choices": n_te},
           "specific_spread": spread, "general_top": general, "top_by_kind": top, "most_specialised": specific_top,
           "crown_by_kind": crown, "findings": findings}
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {OUT}")
    print(json.dumps({"selection": out["selection"], "spread": spread, "crown": crown, "findings": findings,
                      "snatch": top["snatch_game"][:5], "design": top["design"][:5], "general": general[:8]}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
