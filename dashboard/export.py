"""Export the web dashboard's datasets from the built database and the model outputs.

Each dataset is a JSON file `{rows, meta}` in web/data/, which the static site in web/
loads. They are committed, so the site can be hosted as plain files. `meta` says what
each was made from and when; the code that made it is this file, in the repository.

    uv run python dashboard/export.py
"""

from __future__ import annotations

import json
import math
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import duckdb

from linked import csv_metadata, dataset_jsonld, inject_jsonld

DB = Path("output/dragrace.duckdb")
ANALYSIS = Path("output/analysis")
OUT = Path("web/data")
REPO = "https://github.com/kallewesterling/the-werkroom"
DOWNLOADS = Path("web/downloads")

# What one row of each table is: shown on the Data tab. Column meanings are in SCHEMA.md.
TABLES = {
    "seasons": "one season (dates, cast size, winner, Wikipedia revision)",
    "franchises": "one franchise: a country's show, an All Stars series or a versus series",
    "queens": "one queen, across all her seasons and franchises",
    "queen_images": "a queen's picture on Wikimedia Commons (from Wikidata), with its author and licence",
    "appearances": "one queen in one season (age, hometown, final placement)",
    "results": "one queen in one episode: the track record (per stage in multi-round finales)",
    "lipsyncs": "one lip sync (episode, song, artist)",
    "lipsync_participants": "one queen in one lip sync, with her result",
    "episodes": "one episode (title, air date, viewers, challenge, runway, summary)",
    "episode_facts": "one bullet from an episode summary on Wikipedia",
    "judges": "one judge on one episode",
    "placement_codes": "one code in a season's progress-table legend, as Wikipedia defines it",
}
MODELS = {
    "placement.json": "Placement and casting models: coefficients, cross-validation, win probabilities per episode",
    "lipsync.json": "Lip sync model: strength per queen, effects, validation, findings",
    "season_sim.json": "Episode model and season simulation: chance to reach the finale and to go home next, per episode",
    "challenges.json": "Strength by kind of challenge: career strengths, the specialist test, which kinds of win predict the crown",
    "fame.json": "Fame and casting: Wikipedia pageviews in the year after each finale, and the casting model with and without them",
    "lipsync_extras.json": "Lip syncs: does the record decide them, does the song matter",
    "pooling.json": "Should the win model share its weights across formats and franchises: held-out comparison",
    "audit.json": "Completeness audit of every season against its Wikipedia infobox",
}
NOTICE = """The Werkroom: Drag Race in Data

Derived from English Wikipedia's Drag Race season pages, by their contributors.
Licensed CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/): you may share
and adapt it, with attribution, under the same licence.

Built {built_at}. Column meanings: {repo}/blob/main/SCHEMA.md
Code that made it: {repo}

Use in research: welcome, no need to ask. Please cite
  Westerling, Kalle ({year}). The Werkroom: Drag Race in Data. Dataset, built {built_date}.
  https://doi.org/10.5281/zenodo.25055050
  (site: https://westerling.nu/the-werkroom/)
(also in {repo}/blob/main/CITATION.cff)
"""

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
               s.n_queens, s.n_episodes,
               -- the winner, or joint winners (All Stars 4: winner_id is then null, as in seasons)
               coalesce(q.name, (SELECT string_agg(qw.name, ', ' ORDER BY qw.name) FROM appearances a JOIN queens qw USING (queen_id)
                  WHERE a.season_id = s.season_id AND a.is_winner)) AS winner, s.winner_queen_id AS winner_id,
               (SELECT string_agg(q2.name, ', ' ORDER BY q2.name) FROM appearances a JOIN queens q2 USING (queen_id)
                  WHERE a.season_id = s.season_id AND a.final_rank = 2) AS runner_up,
               -- "Miss C" (the build maps the award code "MC" to it; see docs/decisions.md)
               (SELECT string_agg(DISTINCT q3.name, ', ' ORDER BY q3.name) FROM results r JOIN queens q3 USING (queen_id)
                  WHERE r.season_id = s.season_id AND r.award = 'Miss C') AS miss_congeniality,
               s.miss_congeniality_note,
               (SELECT count(*) FROM lipsyncs l WHERE l.season_id = s.season_id) AS n_lipsyncs,
               (SELECT count(DISTINCT p.lipsync_id) FROM lipsync_participants p JOIN lipsyncs l USING (lipsync_id)
                  WHERE l.season_id = s.season_id AND p.result IN ('tie_won', 'tie_lost')) AS n_ties,
               -- airing: nobody has won yet (not "no single winner": All Stars 4 had two)
               NOT EXISTS (SELECT 1 FROM appearances a WHERE a.season_id = s.season_id AND a.is_winner) AS airing
        FROM seasons s JOIN franchises f USING (franchise_id)
        LEFT JOIN queens q ON q.queen_id = s.winner_queen_id
        ORDER BY s.premiere_date, s.season_id""")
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

    # -- episodes: what each was (title, challenge and its kind, guest judges), for the search
    episodes = rows_of(con, """
        SELECT e.season_id, e.episode, trim(e.title) AS title, e.air_date, e.challenge_type,
               trim(e.main_challenge) AS main_challenge,
               (SELECT list(j.name ORDER BY j.name) FROM judges j
                 WHERE j.season_id = e.season_id AND j.episode = e.episode AND j.role = 'guest_judge') AS guest_judges
        FROM episodes e ORDER BY e.season_id, e.episode""")
    for r in episodes:
        if not r["guest_judges"]:
            r["guest_judges"] = []
    write("episodes", episodes, db, built_at)

    # -- one row per queen per season: her record in that season
    records = rows_of(con, """
        WITH r AS (
          SELECT * FROM results
          QUALIFY row_number() OVER (PARTITION BY season_id, episode, queen_id ORDER BY stage DESC) = 1),
        counts AS (
          SELECT season_id, queen_id,
                 count(*) FILTER (WHERE placement NOT IN ('guest', 'absent')) AS episodes,
                 count(*) FILTER (WHERE won_challenge) AS wins,
                 count(*) FILTER (WHERE placement = 'high') AS highs,
                 count(*) FILTER (WHERE placement = 'safe') AS safes,
                 count(*) FILTER (WHERE placement = 'low') AS lows,
                 count(*) FILTER (WHERE in_bottom) AS bottoms
          FROM r GROUP BY 1, 2),
        awards AS (
          SELECT season_id, queen_id, bool_or(award = 'Miss C') AS miss_congeniality FROM results GROUP BY 1, 2),
        ls AS (
          SELECT l.season_id, p.queen_id,
                 count(*) FILTER (WHERE p.result IN ('won', 'tie_won')) AS ls_won,
                 count(*) FILTER (WHERE p.result IN ('lost', 'tie_lost')) AS ls_lost
          FROM lipsync_participants p JOIN lipsyncs l USING (lipsync_id)
          WHERE p.queen_id IS NOT NULL GROUP BY 1, 2)
        SELECT a.season_id, a.queen_id, q.name, a.final_rank, a.is_winner, a.age,
               coalesce(c.episodes, 0) AS episodes, coalesce(c.wins, 0) AS wins, coalesce(c.highs, 0) AS highs,
               coalesce(c.safes, 0) AS safes, coalesce(c.lows, 0) AS lows, coalesce(c.bottoms, 0) AS bottoms,
               coalesce(ls.ls_won, 0) AS ls_won, coalesce(ls.ls_lost, 0) AS ls_lost,
               coalesce(aw.miss_congeniality, false) AS miss_congeniality, a.hometown
        FROM appearances a JOIN queens q USING (queen_id) JOIN seasons s USING (season_id)
        LEFT JOIN counts c USING (season_id, queen_id) LEFT JOIN awards aw USING (season_id, queen_id)
        LEFT JOIN ls USING (season_id, queen_id)
        ORDER BY s.premiere_date, s.season_id, a.final_rank NULLS LAST, q.name""")
    write("season_records", records, db, built_at)

    # -- every lip sync, with its queens and their results
    lipsyncs = rows_of(con, """
        SELECT l.lipsync_id, l.season_id, l.episode, l.seq, l.song, l.artist,
               list({'queen_id': p.queen_id, 'name': p.name, 'result': p.result, 'eliminated': p.eliminated}
                    ORDER BY p.result DESC, p.name) AS queens
        FROM lipsyncs l JOIN seasons s USING (season_id)
        LEFT JOIN lipsync_participants p USING (lipsync_id)
        GROUP BY l.lipsync_id, l.season_id, l.episode, l.seq, l.song, l.artist, s.premiere_date
        ORDER BY s.premiere_date, l.season_id, l.episode, l.seq""")
    write("lipsyncs", lipsyncs, db, built_at)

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
               (SELECT string_agg(a.season_id, ' ' ORDER BY s.premiere_date, a.season_id) FROM appearances a
                  JOIN seasons s USING (season_id) WHERE a.queen_id = c.queen_id) AS seasons
        FROM queen_careers c LEFT JOIN ls USING (queen_id)
        ORDER BY c.n_seasons DESC, c.challenge_wins DESC, c.queen_id""")
    write("careers", careers, db, built_at)

    # -- the same career counts, one row per queen per season: the page sums these, so it
    # can leave out seasons hidden as spoilers (web/js/spoilers.js)
    career_seasons = rows_of(con, """
        WITH ls AS (
          SELECT p.queen_id, l.season_id,
                 count(*) FILTER (WHERE p.result IN ('won', 'tie_won')) AS ls_wins,
                 count(*) FILTER (WHERE p.result IN ('lost', 'tie_lost')) AS ls_losses
          FROM lipsync_participants p JOIN lipsyncs l USING (lipsync_id)
          WHERE p.queen_id IS NOT NULL GROUP BY 1, 2),
        rs AS (
          SELECT queen_id, season_id,
                 count(*) FILTER (WHERE won_challenge) AS challenge_wins,
                 count(*) FILTER (WHERE in_bottom) AS bottoms
          FROM results GROUP BY 1, 2)
        -- cast: false for lip syncs in a season she was not cast in (a lip sync assassin)
        SELECT queen_id, q.name, season_id, s.franchise_id, a.queen_id IS NOT NULL AS cast,
               a.final_rank, coalesce(a.is_winner, false) AS is_winner,
               coalesce(rs.challenge_wins, 0) AS challenge_wins, coalesce(rs.bottoms, 0) AS bottoms,
               coalesce(ls.ls_wins, 0) AS lipsync_wins, coalesce(ls.ls_losses, 0) AS lipsync_losses
        FROM appearances a FULL JOIN ls USING (queen_id, season_id)
        JOIN seasons s USING (season_id) JOIN queens q USING (queen_id)
        LEFT JOIN rs USING (queen_id, season_id)
        ORDER BY s.premiere_date, season_id, a.final_rank NULLS LAST, q.name, queen_id""")
    write("career_seasons", career_seasons, db, built_at)

    # -- pictures (Wikimedia Commons via Wikidata), with the credit each licence asks for
    queen_images = rows_of(con, """
        SELECT queen_id, thumb_url, file_page_url, author, license, license_url
        FROM queen_images ORDER BY queen_id""")
    write("queen_images", queen_images, db, built_at)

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
        sim_path = ANALYSIS / "season_sim.json"
        sim = {s["season_id"]: s for s in json.loads(sim_path.read_text())["seasons"]} if sim_path.exists() else {}
        sim_at = {(sid, r["episode"], r["queen_id"]): r for sid, x in sim.items() for r in x["snapshots"]}
        unfold = []
        for s in m["unfolding"]["seasons"]:
            for qn in s["queens"]:
                for ep, p, lo, hi in zip(s["episodes"], qn["p_win"], qn["p_lo"], qn["p_hi"]):
                    if p is not None:
                        unfold.append({"season_id": s["season_id"], "queen_id": qn["queen_id"], "queen": qn["name"],
                                       "final_rank": qn.get("final_rank"), "episode": ep, "p_win": round(p, 4),
                                       "p_lo": round(lo, 4), "p_hi": round(hi, 4),
                                       "p_finale": sim_at.get((s["season_id"], ep, qn["queen_id"]), {}).get("p_finale"),
                                       "p_out_next": sim_at.get((s["season_id"], ep, qn["queen_id"]), {}).get("p_out_next")})
        write("frontrunners", unfold, src, built_at)
        write("placement_coefficients", [{k: clean(v) for k, v in c.items()}
                                         for c in m["final_placement"]["coefficients"]], src, built_at)
        write("casting_coefficients", [{k: clean(v) for k, v in c.items()}
                                       for c in m["all_stars_casting"]["coefficients"]], src, built_at)
        # every queen with a result in the season: the model's snapshots leave out queens who
        # never got past a prediction point (out in episode 1), but the page shows them
        names = dict(con.execute("SELECT season_id || '|' || queen_id, name_as_billed FROM appearances").fetchall())
        ranks = dict(con.execute("SELECT season_id || '|' || queen_id, final_rank FROM appearances").fetchall())
        whatif = []
        for s in m["unfolding"]["seasons"]:
            roster = [{"queen_id": q["queen_id"], "name": q["name"], "final_rank": q["final_rank"]} for q in s["queens"]]
            seen = {q["queen_id"] for q in roster}
            for ev in s["events"]:
                for qid in ev["codes"]:
                    if qid not in seen:
                        seen.add(qid)
                        k = f"{s['season_id']}|{qid}"
                        roster.append({"queen_id": qid, "name": names.get(k, qid),
                                       "final_rank": int(ranks[k]) if ranks.get(k) is not None else None})
            roster.sort(key=lambda q: (q["final_rank"] is None, q["final_rank"] or 0, q["name"]))
            whatif.append({"season_id": s["season_id"], "family": s["family"], "airing": s["airing"],
                           "coef": s["coef"], "temp": s["temp"], "chol": s["chol"],
                           **({k: sim[s["season_id"]][k] for k in ("ep", "el", "targets")} if s["season_id"] in sim else {}),
                           "pred": s["episodes"], "events": s["events"], "queens": roster})
        write("whatif", whatif, src, built_at)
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
        pool = ANALYSIS / "pooling.json"
        pool_card = ([{"title": "One model for every format", "text": json.loads(pool.read_text())["conclusion"]}]
                     if pool.exists() else [])
        write("placement_findings", [{"title": f["title"], "text": f["text"]} for f in m.get("findings", [])] + pool_card,
              src, built_at)
        # held-out calibration of the chance of winning, before and after the temperature
        cal = m["unfolding"]["calibration"]
        write("calibration", [{"family": fam, "version": ver, "from": b["from"], "to": b["to"], "n": b["n"],
                               "predicted": b["predicted"], "actual": b["actual"], "brier": c[fam]["brier"],
                               "winner_log_loss": c[fam]["winner_log_loss"]}
                              for ver, c in cal.items() for fam in ("main", "returning") for b in c[fam]["bins"]],
              src, built_at)
        if sim:
            sm = json.loads(sim_path.read_text())
            ssrc = f"{sim_path} (fitted {sm['meta'].get('fitted_at')}), from {db}"
            names = {"out_next": "Goes home in the next episode", "finale": "Reaches the finale"}
            rows = []
            for fam, c in sm["cv"].items():
                for k, label in names.items():
                    rows.append({"family": fam, "measure": k, "label": label, "model": c[k]["log_loss"],
                                 "baseline": c[k]["log_loss_baseline"], "brier": c[k]["brier"],
                                 "brier_baseline": c[k]["brier_baseline"], "n": c[k]["n"]})
                rows.append({"family": fam, "measure": "win", "label": "Wins the season (simulated)",
                             "model": c["win"]["simulated"]["log_loss"], "baseline": c["win"]["simulated"]["log_loss_baseline"],
                             "brier": c["win"]["simulated"]["brier"], "brier_baseline": c["win"]["simulated"]["brier_baseline"],
                             "n": c["win"]["simulated"]["n"], "win_model": c["win"]["win_model"]["log_loss"]})
            write("season_sim_cv", rows, ssrc, built_at)
            write("season_sim_findings", [{"title": f["title"], "text": f["text"]} for f in sm["findings"]], ssrc, built_at)

    ch = ANALYSIS / "challenges.json"
    if ch.exists():
        m = json.loads(ch.read_text())
        src = f"{ch} (fitted {m['meta'].get('fitted_at')}), from {db}"
        write("challenge_findings", [{"title": f["title"], "text": f["text"]} for f in m["findings"]], src, built_at)
        write("challenge_crown", m["crown_by_kind"], src, built_at)
        # career strengths: every row lists its seasons, so the spoiler filter can hide it
        write("strongest_queens", m["general_top"], src, built_at)
    fm = ANALYSIS / "fame.json"
    if fm.exists():
        m = json.loads(fm.read_text())
        src = f"{fm} (fitted {m['meta'].get('fitted_at')}, pageviews fetched {m['meta'].get('pageviews_fetched')}), from {db}"
        write("fame_findings", [{"title": f["title"], "text": f["text"]} for f in m["findings"]], src, built_at)
        write("fame_by_views", m["by_views"], src, built_at)
    lx = ANALYSIS / "lipsync_extras.json"
    if lx.exists():
        m = json.loads(lx.read_text())
        src = f"{lx} (fitted {m['meta'].get('fitted_at')}), from {db}"
        write("lipsync_extras_findings", [{"title": f["title"], "text": f["text"]} for f in m["findings"]], src, built_at)

    export_downloads(con, built_at)
    print(f"exported at {datetime.now(timezone.utc).isoformat(timespec='seconds')} -> {OUT}, {DOWNLOADS}")


def export_downloads(con, built_at: str) -> None:
    """The full tables (CSV, Parquet, zipped, DuckDB) and model outputs, for the Data tab."""
    if DOWNLOADS.exists():
        shutil.rmtree(DOWNLOADS)
    (DOWNLOADS / "csv").mkdir(parents=True)
    (DOWNLOADS / "parquet").mkdir()
    (DOWNLOADS / "models").mkdir()
    notice = NOTICE.format(built_at=built_at, repo=REPO, year=str(built_at)[:4], built_date=str(built_at)[:10])
    (DOWNLOADS / "README.txt").write_text(notice)
    rows = []
    for name, what in TABLES.items():
        csv, pq = Path(f"output/csv/{name}.csv"), Path(f"output/parquet/{name}.parquet")
        shutil.copy(csv, DOWNLOADS / "csv" / csv.name)
        shutil.copy(pq, DOWNLOADS / "parquet" / pq.name)
        cols = [r[0] for r in con.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = ? ORDER BY ordinal_position", [name]).fetchall()]
        rows.append({"kind": "table", "name": name, "description": what,
                     "rows": con.execute(f"SELECT count(*) FROM {name}").fetchone()[0], "columns": ", ".join(cols),
                     "csv": f"downloads/csv/{csv.name}", "csv_bytes": csv.stat().st_size,
                     "parquet": f"downloads/parquet/{pq.name}", "parquet_bytes": pq.stat().st_size})
    # linked data: CSVW metadata beside the CSVs (so it is in the zip too)
    (DOWNLOADS / "csv" / "csv-metadata.json").write_text(
        json.dumps(csv_metadata(con, TABLES, built_at), indent=1, ensure_ascii=False))
    for fmt in ("csv", "parquet"):
        z = DOWNLOADS / f"drag-race-{fmt}.zip"
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("README.txt", notice)
            for f in sorted((DOWNLOADS / fmt).iterdir()):
                zf.write(f, f"drag-race-{fmt}/{f.name}")
        rows.append({"kind": "bundle", "name": z.name, "description": f"All {len(TABLES)} tables as {fmt.upper() if fmt == 'csv' else 'Parquet'}",
                     "file": f"downloads/{z.name}", "bytes": z.stat().st_size})
    shutil.copy(DB, DOWNLOADS / "drag-race.duckdb")
    rows.append({"kind": "bundle", "name": "drag-race.duckdb", "description": "Every table and view, as one DuckDB database",
                 "file": "downloads/drag-race.duckdb", "bytes": (DOWNLOADS / "drag-race.duckdb").stat().st_size})
    for name, what in MODELS.items():
        src = ANALYSIS / name
        if src.exists():
            shutil.copy(src, DOWNLOADS / "models" / name)
            rows.append({"kind": "model", "name": name, "description": what,
                         "file": f"downloads/models/{name}", "bytes": src.stat().st_size})
    for f in sorted(OUT.glob("*.json")):
        if f.name == "downloads.json":
            continue
        rows.append({"kind": "dashboard", "name": f.stem, "file": f"data/{f.name}", "bytes": f.stat().st_size,
                     "rows": len(json.loads(f.read_text())["rows"])})
    write("downloads", rows, f"output/csv, output/parquet, {DB}, {ANALYSIS}", built_at)

    # linked data: a schema.org Dataset description in the page's <head>
    cols = ["seasons", "franchises", "queens", "lipsyncs", "first_year", "last_year"]
    summary = dict(zip(cols, con.execute("""
        SELECT (SELECT count(*) FROM seasons), (SELECT count(*) FROM franchises), (SELECT count(*) FROM queens),
               (SELECT count(*) FROM lipsyncs), (SELECT min(year(premiere_date::DATE)) FROM seasons),
               (SELECT max(year(premiere_date::DATE)) FROM seasons)""").fetchone()))
    countries = [c for (c,) in con.execute("SELECT DISTINCT country FROM franchises WHERE country IS NOT NULL ORDER BY 1").fetchall()]
    inject_jsonld(Path("web/index.html"), dataset_jsonld(summary, rows, built_at, countries))


if __name__ == "__main__":
    main()
