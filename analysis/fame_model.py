"""Fame and All Stars casting: do Wikipedia pageviews predict who gets invited back?

The casting model (placement_model.py, D) sees only how a queen did on her season. Fans'
attention is the obvious thing it misses. A measure of it that exists for every season
since mid-2015 and was recorded at the time: her English Wikipedia article's pageviews
(Wikimedia's pageviews API, monthly, all agents but bots: "user").

I. For main-season queens in D (seasons at least three years old) whose finale was in
   August 2015 or later: views of her article in the 12 full months after her finale month
   (0 if there was no article then, or none at all). Queens cast in a returning season
   premiering within 15 months of their finale are left out, because their views in that
   window would already include the casting news. Then D's logistic regression with and
   without log10(1 + views), compared leave-one-season-out on the same queens.

Social media followers (Wikidata P8687) are not used: they are recorded at one recent date,
after any casting, so they would measure the result as much as the cause.

Network: Wikipedia's API (redirects) and Wikimedia's pageviews API, cached in
cache/pageviews.json (refreshed after 30 days). Writes output/analysis/fame.json.

    uv run --group analysis python analysis/fame_model.py      (after placement_model.py)
"""

from __future__ import annotations

import json
import math
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import quote

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import placement_model as pm  # noqa: E402
from dragrace import wikidata  # noqa: E402

OUT = Path("output/analysis/fame.json")
CACHE = Path("cache/pageviews.json")
WIKI_API = "https://en.wikipedia.org/w/api.php"
PV = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/{}/monthly/2015070100/{}"
FIRST = "2015-08-01"      # pageviews start in July 2015: finales from August on have a full window
WINDOW, CAST_GAP = 12, 15  # months of views after the finale; casts sooner than this are left out


def fetch(titles: list[str]) -> dict:
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    fresh = cache.get("fetched") and (date.today() - date.fromisoformat(cache["fetched"])).days < 30
    canon, views = cache.get("canonical", {}), cache.get("views", {}) if fresh else {}
    s = wikidata._session()
    todo = [t for t in titles if t not in canon]
    for i in range(0, len(todo), 50):
        r = s.get(WIKI_API, params={"action": "query", "titles": "|".join(todo[i:i + 50]), "redirects": 1,
                                    "format": "json", "formatversion": 2}, timeout=60)
        r.raise_for_status()
        q = r.json()["query"]
        norm = {n["from"]: n["to"] for n in q.get("normalized", [])}
        red = {n["from"]: n["to"] for n in q.get("redirects", [])}
        for t in todo[i:i + 50]:
            c = norm.get(t, t)
            canon[t] = red.get(c, c)
    end = date.today().replace(day=1).strftime("%Y%m%d00")
    need = sorted({canon[t] for t in titles} - set(views))
    for i, t in enumerate(need):
        r = s.get(PV.format(quote(t.replace(" ", "_"), safe=""), end), timeout=60)
        views[t] = {} if r.status_code == 404 else {x["timestamp"][:6]: x["views"] for x in r.json().get("items", [])}
        if r.status_code not in (200, 404):
            r.raise_for_status()
        time.sleep(0.05)
        if i % 100 == 99:
            print(f"  pageviews {i + 1} of {len(need)}", flush=True)
    CACHE.parent.mkdir(exist_ok=True)
    CACHE.write_text(json.dumps({"fetched": cache.get("fetched") if fresh else date.today().isoformat(),
                                 "canonical": canon, "views": views}, ensure_ascii=False))
    return {"canonical": canon, "views": views}


def window_views(monthly: dict, finale: str) -> int:
    start = pd.Period(finale[:7], "M") + 1
    return int(sum(monthly.get((start + k).strftime("%Y%m"), 0) for k in range(WINDOW)))


def main():
    import statsmodels.api as sm
    from sklearn.metrics import roc_auc_score

    con = duckdb.connect(str(pm.DB), read_only=True)
    seasons, apps, res = pm.load(con)
    title = dict(con.execute("SELECT queen_id, wiki_title FROM queens WHERE wiki_title IS NOT NULL").fetchall())
    con.close()
    qs = pm.queen_season_table(seasons, apps, res, "placement")
    t = pm.casting_table(seasons, apps, res, qs)
    t = t.merge(seasons[["season_id", "finale_date"]], on="season_id")
    t = t[t.finale_date.notna() & (t.finale_date >= FIRST)].copy()

    pv = fetch(sorted({title[q] for q in t.queen_id if q in title}))
    t["views_12m"] = [window_views(pv["views"].get(pv["canonical"].get(title.get(q, ""), ""), {}), f) if q in title else 0
                      for q, f in zip(t.queen_id, t.finale_date)]
    # cast again so soon that the casting news is in the window
    ret = seasons[seasons.family == "returning"][["season_id", "premiere_date"]]
    ret_apps = apps.merge(ret, on="season_id")
    first_return = ret_apps.groupby("queen_id").premiere_date.min()
    gap = [(pd.Period(first_return[q][:7], "M") - pd.Period(f[:7], "M")).n if q in first_return.index and first_return[q] > f else None
           for q, f in zip(t.queen_id, t.finale_date)]
    t["months_to_return"] = gap
    soon = t.months_to_return.notna() & (t.months_to_return < CAST_GAP)
    n_soon = int(soon.sum())
    t = t[~soon].copy()
    t["log_views"] = np.log10(1 + t.views_12m)
    t["had_article"] = (t.views_12m > 0).astype(float)

    base = pm.D_FEATS
    with_fame = base + ["log_views"]
    groups = pd.factorize(t.season_id, sort=True)[0]
    y = t.cast_later.values
    fits, oof = {}, {}
    t["log_views_if_article"] = np.where(t.views_12m > 0, t.log_views - t[t.views_12m > 0].log_views.mean(), 0.0)
    split = base + ["had_article", "log_views_if_article"]
    variants = (("record", base), ("record_and_fame", with_fame), ("fame_only", ["log_views", "log_years"]),
                ("record_and_article", base + ["had_article"]), ("record_article_and_views", split))
    for name, feats in variants:
        X = sm.add_constant(t[feats].astype(float))
        fits[name] = sm.Logit(y, X).fit(disp=0, cov_type="cluster", cov_kwds={"groups": groups})
        p = np.zeros(len(t))
        for sid in sorted(t.season_id.unique()):
            te = (t.season_id == sid).values
            f = sm.Logit(y[~te], sm.add_constant(t.loc[~te, feats].astype(float))).fit(disp=0)
            p[te] = f.predict(sm.add_constant(t.loc[te, feats].astype(float), has_constant="add"))
        oof[name] = p
    ll = lambda p: float(-np.mean(y * np.log(np.clip(p, 1e-9, 1)) + (1 - y) * np.log(np.clip(1 - p, 1e-9, 1))))
    cv = {k: {"auc": round(float(roc_auc_score(y, p)), 4), "log_loss": round(ll(p), 4)} for k, p in oof.items()}
    ms = fits["record_article_and_views"]
    cs = ms.conf_int()
    split_coef = {n: {"estimate": round(float(ms.params[n]), 4), "lo": round(float(cs.loc[n, 0]), 4), "hi": round(float(cs.loc[n, 1]), 4),
                      "odds_ratio": round(math.exp(float(ms.params[n])), 3)} for n in ("had_article", "log_views_if_article")}
    m = fits["record_and_fame"]
    ci = m.conf_int()
    b, lo, hi = (float(m.params["log_views"]), float(ci.loc["log_views", 0]), float(ci.loc["log_views", 1]))
    coefs = [{"name": n, "estimate": round(float(m.params[n]), 4), "lo": round(float(ci.loc[n, 0]), 4),
              "hi": round(float(ci.loc[n, 1]), 4),
              "meaning": (pm.D_MEANING.get(n) or "log10(1 + English Wikipedia views in the 12 months after her finale)")
              + f"; log-odds (odds ratio {math.exp(float(m.params[n])):.2f})"} for n in with_fame]
    # descriptive: views and casting, by thirds of views among queens with an article
    art = t[t.views_12m > 0]
    terc = pd.qcut(art.views_12m, 3, labels=["least viewed third", "middle third", "most viewed third"])
    by = [{"group": "no article then", "n": int((t.views_12m == 0).sum()), "share_cast": round(float(t[t.views_12m == 0].cast_later.mean()), 4),
           "median_views": 0}]
    for k, g in art.groupby(terc, observed=True):
        by.append({"group": str(k), "n": int(len(g)), "share_cast": round(float(g.cast_later.mean()), 4),
                   "median_views": int(g.views_12m.median())})
    # within placement: winners and finalists excluded, does fame still separate?
    mid = t[t.rank_pct > 0.25]
    mid_hi = mid[mid.log_views >= mid.log_views.median()]
    mid_lo = mid[mid.log_views < mid.log_views.median()]
    ratio = math.exp(b)   # log_views is log10, so this is per tenfold rise in views
    art_c, vw_c = split_coef["had_article"], split_coef["log_views_if_article"]
    findings = [
        {"title": "A Wikipedia article, not its readers, marks who comes back",
         "text": (f"Of {len(t)} main-season queens with a finale since August 2015 (seasons at least three years old), "
                  f"{by[0]['n']} had no English Wikipedia article in the year after their finale; {by[0]['share_cast']:.0%} of them "
                  f"were cast again in All Stars or a versus season, against "
                  f"{min(b['share_cast'] for b in by[1:]):.0%}–{max(b['share_cast'] for b in by[1:]):.0%} of those with one, "
                  f"whether their article was little read (median {by[1]['median_views']:,} views that year) or much "
                  f"({by[3]['median_views']:,}). With the record held equal, having an article multiplies the odds by "
                  f"{art_c['odds_ratio']:.0f} (95% interval {math.exp(art_c['lo']):.0f} to {math.exp(art_c['hi']):.0f}); among "
                  f"queens with one, each tenfold rise in views by {vw_c['odds_ratio']:.2f} ({math.exp(vw_c['lo']):.2f} to "
                  f"{math.exp(vw_c['hi']):.2f}).")},
        {"title": "What the article stands for",
         "text": (f"Held out, adding the article to the record lifts the casting model's AUC from {cv['record']['auc']:.2f} to "
                  f"{cv['record_and_article']['auc']:.2f} (with views as well: {cv['record_article_and_views']['auc']:.2f}). "
                  "An article in that first year means someone thought her notable: press, a career outside the show, a "
                  "following. That is what casting seems to reward; how many people read about her adds nothing measurable.")},
    ]
    out = {"meta": {"method": __doc__.split("\n\n")[1].strip() + "\n\n" + __doc__.split("\n\n")[2].strip(),
                    "fitted_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
                    "pageviews_fetched": json.loads(CACHE.read_text())["fetched"],
                    "n": int(len(t)), "n_cast": int(y.sum()), "n_seasons": int(t.season_id.nunique()),
                    "left_out_cast_within_window": n_soon, "with_article": int((t.views_12m > 0).sum()),
                    "source": "Wikimedia pageviews API (https://wikimedia.org/api/rest_v1/), agent=user, monthly"},
           "coefficients": coefs, "article_and_views": split_coef, "cv": cv, "by_views": by, "findings": findings,
           "queens": [{"season_id": s, "queen_id": q, "views_12m": int(v), "cast_later": bool(c)}
                      for s, q, v, c in zip(t.season_id, t.queen_id, t.views_12m, t.cast_later)]}
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {OUT}")
    print(json.dumps({k: out[k] for k in ("meta", "cv", "by_views", "findings")}, indent=1, ensure_ascii=False))
    print([(c["name"], c["estimate"], c["lo"], c["hi"]) for c in coefs])


if __name__ == "__main__":
    main()
