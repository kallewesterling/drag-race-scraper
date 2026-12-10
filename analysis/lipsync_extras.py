"""Lip syncs, two more questions: does the record decide them, and does the song matter?

J. The record. The lip sync model (lipsync_model.py) gives each queen a strength and
   finds they barely differ. Here its Bradley-Terry fit gets one more covariate: the
   difference between the two queens' track-record scores *before that episode*, the win
   model's score (placement_model.py B, the shared fit: wins, highs, lows and bottoms
   so far, weighted). If judges keep the queen they rate higher, the better record should
   win more often than lip sync strength alone says. Tested on the lip sync model's own
   time split (fit on seasons premiering before 2023, tested on the rest).
K. The song. For songs used in at least MIN_USES decided two-queen lip syncs, does the
   share won by the queen with the better record differ between songs more than chance?
   A permutation test (song labels shuffled among those lip syncs, 5,000 times, fixed seed)
   on the spread of those shares (a chi-square statistic).

Writes output/analysis/lipsync_extras.json. Deterministic.

    uv run --group analysis python analysis/lipsync_extras.py      (after placement_model.py)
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
import lipsync_model as lm  # noqa: E402
import placement_model as pm  # noqa: E402

OUT = Path("output/analysis/lipsync_extras.json")
MIN_USES = 3
N_PERM, SEED = 5000, 20261210


def records_before(res: pd.DataFrame, seasons: pd.DataFrame) -> dict:
    """{(season, episode, queen): [wins, highs, lows, bottoms] before that episode}."""
    key = {"win": 0, "high": 1, "low": 2, "bottom": 3}
    out = {}
    for sid in seasons.season_id:
        r = res[res.season_id == sid].sort_values(["episode", "queen_id"])
        counts = {q: [0, 0, 0, 0] for q in r.queen_id.unique()}
        for e, g in r.groupby("episode", sort=True):
            for q in counts:
                out[(sid, int(e), q)] = list(counts[q])
            for q, o, v in zip(g.queen_id, g.outcome, g.placement):
                if o in pm.COMPETITIVE and v in key:
                    counts[q][key[v]] += 1
    return out


def main():
    con = duckdb.connect(str(lm.DB), read_only=True)
    parts, lipsyncs, names = lm.load(con)
    seasons, apps, res = pm.load(con)
    con.close()
    parts, _ = lm.merge_split_ties(parts)
    pairs, _ = lm.build_pairs(parts)
    coef = np.array([c["estimate"] for c in json.loads(Path(pm.OUT).read_text())["unfolding"]["coefficients"]["all"]])
    rec = records_before(res, seasons)

    def score(s, e, q):
        c = rec.get((s, int(e), q))
        return None if c is None else float(np.dot(coef, c))
    sa = [score(s, e, q) for s, e, q in zip(pairs.season_id, pairs.episode, pairs.a)]
    sb = [score(s, e, q) for s, e, q in zip(pairs.season_id, pairs.episode, pairs.b)]
    pairs["d_record"] = [x - y if x is not None and y is not None else np.nan for x, y in zip(sa, sb)]
    have = pairs.d_record.notna()
    p = pairs[have].reset_index(drop=True)

    # ---- J: raw, then in the model
    dec = p[(p.y != 0.5) & (p.d_record != 0)]
    raw = {}
    for stake in ("elimination", "win", "final", "all"):
        d = dec if stake == "all" else dec[dec.stake == stake]
        better_won = ((d.d_record > 0) & (d.y == 1)) | ((d.d_record < 0) & (d.y == 0))
        raw[stake] = {"n": int(len(d)), "better_record_won": round(float((better_won * d.weight).sum() / d.weight.sum()), 4)}

    queens = sorted(set(p.a) | set(p.b))
    idx = {q: i for i, q in enumerate(queens)}
    n = len(queens)
    elim = (p.stake == "elimination").to_numpy(float)

    def design(d):
        a, b, y, w, X = lm.design(d, idx)
        e = (d.stake == "elimination").to_numpy(float)
        Xr = np.column_stack([X, d.d_record.to_numpy() * e, d.d_record.to_numpy() * (1 - e)])
        return a, b, y, w, X, Xr

    a, b, y, w, X0, X1 = design(p)
    f0, _ = lm.choose_prior_sd(a, b, y, w, n, X0)
    f1, tab = lm.choose_prior_sd(a, b, y, w, n, X1)
    se = np.sqrt(np.diag(f1.cov))[n:]
    names_cov = lm.COVARIATES + ["record_gap_elimination", "record_gap_other"]
    effects = [{"name": k, "estimate": round(float(f1.beta[i]), 4), "lo": round(float(f1.beta[i] - 1.96 * se[i]), 4),
                "hi": round(float(f1.beta[i] + 1.96 * se[i]), 4)} for i, k in enumerate(names_cov)]
    # held out: the lip sync model's time split
    tr, te = p[p.premiere_date < lm.SPLIT_DATE], p[p.premiere_date >= lm.SPLIT_DATE]
    at, bt, yt, wt, X0t, X1t = design(tr)
    ae, be, ye, we, X0e, X1e = design(te)
    g0 = lm.fit_bt(at, bt, yt, wt, n, f0.prior_sd, X0t, laplace=False)
    g1 = lm.fit_bt(at, bt, yt, wt, n, f1.prior_sd, X1t, laplace=False)
    held = {"strength_only": lm._metrics(lm._sigmoid(g0.eta(ae, be, X0e)), ye, we),
            "strength_and_record": lm._metrics(lm._sigmoid(g1.eta(ae, be, X1e)), ye, we),
            "coin_flip": lm._metrics(np.full(len(ye), 0.5), ye, we)}
    held = {k: {"log_loss": v[0], "accuracy": v[1]} for k, v in held.items()}
    held["n_pairs"] = int(len(te))
    # what a typical gap means: one more win than her opponent, in an elimination lip sync
    one_win = float(1 / (1 + math.exp(-f1.beta[3] * coef[0])))
    one_bottom = float(1 / (1 + math.exp(f1.beta[3] * coef[3])))

    # ---- K: songs
    two = dec[(dec.groupby("lipsync_id").lipsync_id.transform("size") == 1)].copy()
    two["better_won"] = (((two.d_record > 0) & (two.y == 1)) | ((two.d_record < 0) & (two.y == 0))).astype(float)
    two["song_key"] = two.song.str.lower().str.strip() + " | " + two.artist.fillna("").str.lower().str.strip()
    uses = two.song_key.map(two.song_key.value_counts())
    rep = two[uses >= MIN_USES].reset_index(drop=True)
    rate = rep.better_won.mean()

    def chi(labels):
        g = pd.DataFrame({"k": labels, "x": rep.better_won.values}).groupby("k").x.agg(["sum", "size"])
        e = g["size"] * rate
        return float((((g["sum"] - e) ** 2) / (e * (1 - rate))).sum())
    obs = chi(rep.song_key.values)
    rng = np.random.default_rng(SEED)
    perm = np.array([chi(rng.permutation(rep.song_key.values)) for _ in range(N_PERM)])
    p_song = float((1 + (perm >= obs).sum()) / (N_PERM + 1))
    by_song = (rep.groupby("song_key").agg(song=("song", "first"), artist=("artist", "first"), n=("better_won", "size"),
                                            better_record_won=("better_won", "mean"))
               .sort_values(["n", "song"], ascending=[False, True]).reset_index(drop=True))

    effects = [x for x in effects if not (x["name"] == "assassin" and x["estimate"] == 0)]  # assassins have no record: no pairs left
    e = {x["name"]: x for x in effects}
    LIPSYNC_PREV = next((c["estimate"] for c in json.loads(lm.OUT.read_text())["effects"] if c.get("name") == "prev_lipsyncs_elimination"), float("nan"))
    re_ = e["record_gap_elimination"]
    findings = [
        {"title": "In the bottom, the better record usually survives",
         "text": (f"In {raw['elimination']['n']} elimination lip syncs between queens with different records, the one with "
                  f"the better record so far won {raw['elimination']['better_record_won']:.0%} of the time "
                  f"(lip syncs for the win: {raw['win']['better_record_won']:.0%} of {raw['win']['n']}). In the lip sync "
                  f"model, with each queen's lip sync strength allowed for, the record gap counts {re_['estimate']:+.2f} "
                  f"per point of the win model's score (95% interval {re_['lo']:+.2f} to {re_['hi']:+.2f}): one more "
                  f"challenge win than her opponent makes a queen about {one_win:.0%} likely to survive, one bottom fewer "
                  f"about {one_bottom:.0%}. With the record in the model, the lip sync model's \"more lip syncs, more losses\" "
                  f"effect shrinks from {LIPSYNC_PREV:+.2f} to {e['prev_lipsyncs_elimination']['estimate']:+.2f}: it was mostly the record.")},
        {"title": "So does the record predict the lip sync?",
         "text": (f"On lip syncs since 2023 that the model did not see, adding the record "
                  f"{'improves' if held['strength_and_record']['log_loss'] < held['strength_only']['log_loss'] else 'does not improve'} "
                  f"the prediction: log loss {held['strength_only']['log_loss']:.3f} → {held['strength_and_record']['log_loss']:.3f}, "
                  f"right {held['strength_only']['accuracy']:.0%} → {held['strength_and_record']['accuracy']:.0%} of the time "
                  f"(a coin: 0.693, 50%; {held['n_pairs']} pairs).")},
        ({"title": "No sign that the song matters, but few songs repeat",
          "text": (f"Only {by_song.shape[0]} songs were used in at least {MIN_USES} decided two-queen lip syncs between queens with "
                   f"different records ({len(rep)} lip syncs). Across them, the share won by the better record varies no more "
                   f"than chance would make it (permutation test, p = {p_song:.2f}); with so few repeats, a song effect would "
                   f"have to be large to show.")}
         if p_song > 0.05 else
         {"title": "Some songs favour the better record more than others",
          "text": (f"For the {by_song.shape[0]} songs used in at least {MIN_USES} decided two-queen lip syncs, the share won by "
                   f"the queen with the better record varies between songs more than chance would make it (permutation test, "
                   f"p = {p_song:.3f}).")}),
    ]
    out = {"meta": {"method": __doc__.split("\n\n")[1].strip() + "\n\n" + __doc__.split("\n\n")[2].strip(),
                    "fitted_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
                    "n_pairs": int(len(p)), "pairs_without_record": int((~have).sum()), "prior_sd": f1.prior_sd,
                    "win_model_coefficients": [round(float(c), 4) for c in coef]},
           "raw": raw, "effects": effects, "heldout": held,
           "songs": {"min_uses": MIN_USES, "n_songs": int(by_song.shape[0]), "n_lipsyncs": int(len(rep)),
                     "chi_square": round(obs, 3), "p_value": round(p_song, 4), "permutations": N_PERM,
                     "by_song": [{k: (round(float(v), 4) if isinstance(v, float) else (int(v) if isinstance(v, (np.integer,)) else v))
                                  for k, v in r.items() if k != "song_key"} for r in by_song.to_dict("records")]},
           "findings": findings}
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {OUT}")
    print(json.dumps({k: out[k] for k in ("raw", "effects", "heldout", "findings")}, indent=1, ensure_ascii=False))
    print(out["songs"]["n_songs"], out["songs"]["n_lipsyncs"], out["songs"]["p_value"])


if __name__ == "__main__":
    main()
