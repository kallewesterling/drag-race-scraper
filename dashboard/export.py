"""Export the web dashboard's datasets from the built database and the model outputs.

Each dataset is a JSON file `{rows, meta}` in web/data/, which the static site in web/
loads. They are committed, so the site can be hosted as plain files. `meta` says what
each was made from and when; the code that made it is this file, in the repository.

    uv run python dashboard/export.py
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path

import duckdb

DB = Path("output/dragrace.duckdb")
ANALYSIS = Path("output/analysis")
OUT = Path("web/data")
REPO = "https://github.com/kallewesterling/drag-race-scraper"

PLACEMENT_LETTER = {"win": "W", "high": "H", "safe": "S", "low": "L", "bottom": "B", "eliminated": "E",
                    "winner": "★", "runner_up": "R", "quit": "Q", "withdrew": "Q", "disqualified": "D",
                    "returned": "+", "returned_lost": "−", "guest": "", "absent": "", "other": "?"}


def clean(v):
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    if hasattr(v, "isoformat"):
        return v.isoformat()
    return v


def rows_of(con, sql) -> list[dict]:
    cur = con.execute(sql)
    cols = [d[0] for d in cur.description]
    return [{c: clean(v) for c, v in zip(cols, r)} for r in cur.fetchall()]


def write(name: str, rows: list[dict], inputs: str, built_at: str) -> None:
    meta = {
        "input": inputs,
        "data_built": built_at,
        "made_by": f"{REPO}/blob/main/dashboard/export.py",
        "source": "English Wikipedia season pages (revision ids in seasons.wiki_revision)",
        "license": "CC BY-SA 4.0, as derived from Wikipedia: https://creativecommons.org/licenses/by-sa/4.0/",
    }
    (OUT / f"{name}.json").write_text(json.dumps({"rows": rows, "meta": meta}, ensure_ascii=False,
                                                 separators=(",", ":")) + "\n")
    print(f"{name}: {len(rows)} rows, {(OUT / f'{name}.json').stat().st_size // 1024} KB")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB), read_only=True)
    built_at = json.loads(Path("output/report.json").read_text())["built_at"]
    db = "output/dragrace.duckdb"

    # -- seasons: one row per season, for the timeline, the selector and the headline counts
    seasons = rows_of(con, """
        SELECT s.season_id, f.name AS franchise, s.franchise_id, s.country, s.format,
               s.number, year(s.premiere_date::DATE) AS year, s.premiere_date, s.finale_date,
               s.n_queens, s.n_episodes, q.name AS winner,
               (SELECT count(*) FROM lipsyncs l WHERE l.season_id = s.season_id) AS n_lipsyncs,
               s.winner_queen_id IS NULL AS airing
        FROM seasons s JOIN franchises f USING (franchise_id)
        LEFT JOIN queens q ON q.queen_id = s.winner_queen_id
        ORDER BY s.premiere_date""")
    for r in seasons:
        r["label"] = f"{r['franchise']} {'season ' + str(r['number']) if r['format'] == 'main' or r['number'] > 1 else ''}".strip()
    write("seasons", seasons, db, built_at)

    # -- headline counts
    summary = rows_of(con, """
        SELECT (SELECT count(*) FROM seasons) AS seasons,
               (SELECT count(*) FROM franchises) AS franchises,
               (SELECT count(*) FROM queens) AS queens,
               (SELECT count(*) FROM episodes) AS episodes,
               (SELECT count(*) FROM lipsyncs) AS lipsyncs,
               (SELECT min(year(premiere_date::DATE)) FROM seasons) AS first_year,
               (SELECT max(year(premiere_date::DATE)) FROM seasons) AS last_year,
               (SELECT count(*) FROM (SELECT queen_id FROM appearances a JOIN seasons s USING (season_id)
                 GROUP BY queen_id HAVING count(DISTINCT s.franchise_id) > 1)) AS multi_franchise_queens""")
    write("summary", summary, db, built_at)

    # -- track records: one row per queen per episode (the grid)
    grid = rows_of(con, """
        SELECT r.season_id, r.queen_id, q.name AS queen, a.final_rank, r.episode,
               r.placement
        FROM results r JOIN queens q USING (queen_id)
        LEFT JOIN appearances a USING (season_id, queen_id)
        WHERE r.placement NOT IN ('guest', 'absent')
        -- multi-round finales: keep each queen's last round of an episode (her result)
        QUALIFY row_number() OVER (PARTITION BY r.season_id, r.episode, r.queen_id ORDER BY r.stage DESC) = 1
        ORDER BY r.season_id, a.final_rank NULLS LAST, q.name, r.episode""")
    for r in grid:
        r["letter"] = PLACEMENT_LETTER.get(r["placement"], "?")
    write("track_records", grid, db, built_at)

    # -- careers across franchises
    careers = rows_of(con, """
        WITH ls AS (
          SELECT queen_id,
                 count(*) FILTER (WHERE result IN ('won', 'tie_won')) AS ls_wins,
                 count(*) FILTER (WHERE result IN ('lost', 'tie_lost')) AS ls_losses
          FROM lipsync_participants WHERE queen_id IS NOT NULL GROUP BY 1)
        SELECT c.queen_id, c.name, c.n_seasons, c.n_franchises, c.best_rank, c.n_titles,
               c.challenge_wins, c.bottoms,
               coalesce(ls.ls_wins, 0) AS lipsync_wins, coalesce(ls.ls_losses, 0) AS lipsync_losses,
               (SELECT string_agg(a.season_id, ' ' ORDER BY s.premiere_date) FROM appearances a
                  JOIN seasons s USING (season_id) WHERE a.queen_id = c.queen_id) AS seasons
        FROM queen_careers c LEFT JOIN ls USING (queen_id)
        ORDER BY c.n_seasons DESC, c.challenge_wins DESC""")
    write("careers", careers, db, built_at)

    # -- model outputs, when present
    lip = ANALYSIS / "lipsync.json"
    if lip.exists():
        m = json.loads(lip.read_text())
        src = f"{lip} (fitted {m['meta'].get('fitted_at')}), from {db}"
        write("lipsync_ratings", [{k: clean(v) if not isinstance(v, list) else " ".join(map(str, v))
                                   for k, v in q.items()} for q in m["queens"]], src, built_at)
        write("lipsync_effects", [{k: clean(v) for k, v in e.items()} for e in m["effects"]], src, built_at)
        write("lipsync_findings", [{"title": f["title"], "text": f["text"]} for f in m.get("findings", [])],
              src, built_at)

    pl = ANALYSIS / "placement.json"
    if pl.exists():
        m = json.loads(pl.read_text())
        src = f"{pl} (fitted {m['meta'].get('fitted_at')}), from {db}"
        unfold = []
        for s in m["unfolding"]["seasons"]:
            for qn in s["queens"]:
                for ep, p in zip(s["episodes"], qn["p_win"]):
                    if p is not None:
                        unfold.append({"season_id": s["season_id"], "queen_id": qn["queen_id"], "queen": qn["name"],
                                       "final_rank": qn.get("final_rank"), "episode": ep, "p_win": round(p, 4)})
        write("frontrunners", unfold, src, built_at)
        write("placement_coefficients", [{k: clean(v) for k, v in c.items()}
                                         for c in m["final_placement"]["coefficients"]], src, built_at)
        write("casting_coefficients", [{k: clean(v) for k, v in c.items()}
                                       for c in m["all_stars_casting"]["coefficients"]], src, built_at)
        write("winner_favourite_from", [{k: clean(v) for k, v in r.items()}
                                        for r in m["unfolding"]["winner_favourite_from"]], src, built_at)
        write("upsets", [{k: clean(v) for k, v in r.items()} for r in m["unfolding"]["upsets"]], src, built_at)
        cast = m["all_stars_casting"]["cv"].get("cast_share_by_placement", {})
        write("casting_by_placement", [{"placement": k, "share_cast": v["share"], "n": v["n"]} for k, v in cast.items()],
              src, built_at)
        hl = m["high_low_value"]
        labels = {"mean_spearman": "Order agrees with the true order (mean Spearman)",
                  "top_pick_is_winner": "Top pick is the winner (share of seasons)",
                  "winner_log_loss": "Winner log loss (lower is better)"}
        write("high_low_value", [{"metric": k, "label": lab, "codes_only": hl["codes_only"][k],
                                  "with_critiques": hl["with_critiques"][k]} for k, lab in labels.items()],
              src, built_at)
        write("placement_findings", [{"title": f["title"], "text": f["text"]} for f in m.get("findings", [])],
              src, built_at)

    print(f"exported at {datetime.now(timezone.utc).isoformat(timespec='seconds')} -> {OUT}")


if __name__ == "__main__":
    main()
