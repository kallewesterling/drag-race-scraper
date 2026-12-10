"""Should the win model share its weights across formats and franchises? The evidence.

Compares, leave-one-season-out on finished seasons, the win model (placement_model.py B,
before calibration) fitted:

  separate    main seasons and returning formats (All Stars, versus) fitted apart
  shared      one fit for every season (what the site uses since 2026-12-10)
  family_sd   shared, plus a returning-format deviation for each weight, shrunk toward 0
              with a normal prior of that spread
  franchise_sd  per family, plus a deviation for each franchise, shrunk the same way

Metric: the eventual winner's log loss per prediction point (co-winners' chances added),
as in `unfolding.cv`. A decision record, not part of the scheduled refresh: re-run it when
the model's features change. Writes output/analysis/pooling.json. Deterministic.

    uv run --group analysis python analysis/pooling_check.py
"""

from __future__ import annotations

import json
import sys
import warnings
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import placement_model as pm  # noqa: E402

warnings.filterwarnings("ignore", category=RuntimeWarning)   # standard errors are not used here
OUT = Path("output/analysis/pooling.json")
SDS = [0.1, 0.25, 0.5, 1.0]


def loso(t: pd.DataFrame, X: np.ndarray, l2, fit_rows=None) -> dict:
    """Held-out winner log loss per prediction point, by family."""
    fit_rows = np.ones(len(t), bool) if fit_rows is None else fit_rows
    ll = {"main": [], "returning": []}
    g, ch, sid_, win = t.group.values, t.chosen.values, t.season_id.values, t.is_winner.values
    for sid in sorted(t.season_id.unique()):
        te = sid_ == sid
        tr = ~te & fit_rows
        m = pm.GroupedLogit(l2).fit(X[tr], g[tr], ch[tr], sid_[tr])
        p = pm.set_softmax(X[te] @ m.coef_, g[te])
        fam = t.family.values[te][0]
        for gg in np.unique(g[te][win[te]]):
            ll[fam].append(-np.log(max(p[(g[te] == gg) & win[te]].sum(), 1e-12)))
    return {k: round(float(np.mean(v)), 4) for k, v in ll.items()}


def main():
    con = duckdb.connect(str(pm.DB), read_only=True)
    seasons, apps, res = pm.load(con)
    con.close()
    t, _ = pm.unfolding_table(seasons, apps, res, "placement")
    t = t[t.completed].reset_index(drop=True)
    t["franchise"] = t.season_id.map(seasons.set_index("season_id").franchise_id)
    X0 = t[pm.B_FEATS].to_numpy(float)
    out = {"shared": loso(t, X0, 1e-4)}
    # separate: each family's seasons predicted from its own family only
    sep = {}
    for fam in ("main", "returning"):
        rows = (t.family == fam).values
        sep[fam] = loso(t[rows].reset_index(drop=True), X0[rows], 1e-4)[fam]
    out["separate"] = sep
    ret = (t.family == "returning").values[:, None]
    Xf = np.hstack([X0, X0 * ret])
    out["family_sd"] = {str(sd): loso(t, Xf, np.r_[np.full(4, 1e-4), np.full(4, 1 / (2 * sd ** 2))]) for sd in SDS}
    fr = {}
    for sd in SDS:
        r = {}
        for fam in ("main", "returning"):
            tf = t[t.family == fam].reset_index(drop=True)
            frs = sorted(tf.franchise.unique())
            Xd = np.hstack([tf[pm.B_FEATS].to_numpy(float)] + [tf[pm.B_FEATS].to_numpy(float) * (tf.franchise.values == f)[:, None] for f in frs])
            r[fam] = loso(tf, Xd, np.r_[np.full(4, 1e-4), np.full(4 * len(frs), 1 / (2 * sd ** 2))])[fam]
        fr[str(sd)] = r
        print("franchise sd", sd, r, flush=True)
    out["franchise_sd"] = fr
    best_fr = {fam: min(v[fam] for v in fr.values()) for fam in ("main", "returning")}
    out["conclusion"] = (
        f"Held out, one shared fit predicts the winner better than separate fits: main {sep['main']:.3f} → "
        f"{out['shared']['main']:.3f}, returning {sep['returning']:.3f} → {out['shared']['returning']:.3f}. "
        f"Letting returning formats deviate only makes them worse (best of {SDS}: "
        f"{min(v['returning'] for v in out['family_sd'].values()):.3f}). Franchise deviations within a family don't help either "
        f"(best: main {best_fr['main']:.3f} against {sep['main']:.3f} pooled within main; returning {best_fr['returning']:.3f} "
        f"against {sep['returning']:.3f}).")
    out["meta"] = {"fitted_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
                   "metric": "held-out winner log loss per prediction point (lower is better), uncalibrated",
                   "n_seasons": int(t.season_id.nunique())}
    OUT.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
