"""Completeness audit of the built tables, season by season.

Compares each season with what its Wikipedia infobox claims (episodes, contestants,
winner) and checks internal consistency (ranks, eliminations, lip syncs, judges).
Writes output/analysis/audit.json and output/analysis/audit.md.

    uv run python analysis/audit.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dragrace.names import norm_name  # noqa: E402

DB = Path("output/dragrace.duckdb")
OUT = Path("output/analysis")


def q(con, sql, *params):
    return con.execute(sql, params).fetchall()


def load_confirmed(path=Path("errata.yml")) -> set[tuple[str, str]]:
    import yaml
    if not path.exists():
        return set()
    return {(c["season_id"], c["check"]) for c in (yaml.safe_load(path.read_text()) or {}).get("confirm") or []}


def audit(con) -> dict:
    confirmed = load_confirmed()
    cur = con.execute("SELECT * FROM seasons ORDER BY franchise_id, number")
    cols = [d[0] for d in cur.description]
    seasons = [dict(zip(cols, row)) for row in cur.fetchall()]
    report = {}
    for s in seasons:
        sid = s["season_id"]
        issues: list[dict] = []

        def flag(kind, msg):
            if any(sid == c_sid and msg.startswith(check) for c_sid, check in confirmed):
                kind = "confirmed"
            issues.append({"kind": kind, "msg": msg})

        # Spin-off pages describe the whole series ("2022 – present"), so "present" alone
        # does not mean airing: a season is airing if it has no winner yet and its release
        # line is open-ended.
        release = (s.get("infobox_release") or "").lower()
        has_winner = q(con, "SELECT count(*) FROM appearances WHERE season_id=? AND is_winner", sid)[0][0] > 0
        airing = not has_winner and ("present" in release or "–" not in release)  # en dash: a date range

        # --- against the infobox
        if s["infobox_n_episodes"] and s["infobox_n_episodes"] != s["n_episodes"]:
            flag("mismatch", f"episodes: {s['n_episodes']} parsed, infobox says {s['infobox_n_episodes']}")
        if s["infobox_n_contestants"] and s["infobox_n_contestants"] != s["n_queens"]:
            flag("mismatch", f"contestants: {s['n_queens']} parsed, infobox says {s['infobox_n_contestants']}")
        winners = [r[0] for r in q(con, "SELECT name_as_billed FROM appearances WHERE season_id=? AND is_winner", sid)]
        if s["infobox_winner"] and not airing:
            box = norm_name(s["infobox_winner"])
            if not winners:
                flag("missing", f"no winner parsed; infobox says {s['infobox_winner']!r}")
            elif not all(norm_name(w) in box or box in norm_name(w) for w in winners):
                flag("mismatch", f"winner {winners} vs infobox {s['infobox_winner']!r}")
        elif not winners and not airing:
            flag("missing", "no winner")

        # --- dates
        if not s["premiere_date"]:
            flag("missing", "no air dates")
        n_undated = q(con, "SELECT count(*) FROM episodes WHERE season_id=? AND air_date IS NULL", sid)[0][0]
        if n_undated:
            flag("missing", f"{n_undated} episodes without air date")

        # --- appearances
        n_q = s["n_queens"]
        no_rank = q(con, "SELECT count(*) FROM appearances WHERE season_id=? AND final_rank IS NULL", sid)[0][0]
        unranked = [r[0] for r in q(con, """SELECT outcome FROM appearances WHERE season_id=? AND final_rank IS NULL""", sid)]
        unexplained = [o for o in unranked if not re.search(r"disqualif|—|n/a", (o or "").lower())]
        if unexplained and not airing:
            flag("missing", f"{len(unexplained)} of {n_q} queens without final rank: {unexplained}")
        elif unranked and not airing:
            flag("note", f"{len(unranked)} queen(s) unranked by Wikipedia: {unranked}")
        no_qid = q(con, "SELECT count(*) FROM appearances WHERE season_id=? AND queen_id IS NULL", sid)[0][0]
        if no_qid:
            flag("missing", f"{no_qid} appearances without queen_id")

        # --- results
        res_eps = q(con, "SELECT count(DISTINCT episode) FROM results WHERE season_id=?", sid)[0][0]
        if res_eps == 0:
            flag("missing", "no results (progress table)")
        no_res = q(con, """SELECT count(*) FROM appearances a WHERE season_id=? AND NOT EXISTS
                           (SELECT 1 FROM results r WHERE r.season_id=a.season_id AND r.queen_id=a.queen_id)""", sid)[0][0]
        if no_res:
            flag("missing", f"{no_res} queens with no results")
        elim_eps = [r[0] for r in q(con, """SELECT DISTINCT episode FROM results WHERE season_id=?
                                            AND outcome IN ('eliminated','quit','withdrew','disqualified') ORDER BY 1""", sid)]

        # --- lip syncs
        n_ls = q(con, "SELECT count(*) FROM lipsyncs WHERE season_id=?", sid)[0][0]
        ls_eps = {r[0] for r in q(con, "SELECT DISTINCT episode FROM lipsyncs WHERE season_id=?", sid)}
        if n_ls == 0:
            flag("missing", "no lip syncs")
        else:
            elim_no_ls = [e for e in elim_eps if e not in ls_eps and
                          q(con, """SELECT count(*) FROM results WHERE season_id=? AND episode=?
                                    AND outcome='eliminated'""", sid, e)[0][0]]
            if elim_no_ls:
                flag("gap", f"elimination episodes without a lip sync: {elim_no_ls}")
            no_part = q(con, """SELECT count(*) FROM lipsyncs l WHERE season_id=? AND NOT EXISTS
                                (SELECT 1 FROM lipsync_participants p WHERE p.lipsync_id=l.lipsync_id)""", sid)[0][0]
            if no_part:
                flag("missing", f"{no_part} lip syncs without participants")
            no_result = q(con, """SELECT count(*) FROM lipsync_participants p JOIN lipsyncs l USING (lipsync_id)
                                  WHERE l.season_id=? AND (p.result IS NULL OR p.result = 'no_result')""", sid)[0][0]
            if no_result:
                flag("note", f"{no_result} lip sync participants with no result (showcase or finale performances)")
            no_song = q(con, "SELECT count(*) FROM lipsyncs WHERE season_id=? AND (song IS NULL OR song='')", sid)[0][0]
            if no_song:
                flag("missing", f"{no_song} lip syncs without a song")

        # --- lip syncs agree with the progress table
        contra = q(con, """SELECT count(*) FROM lipsync_participants p JOIN lipsyncs l USING (lipsync_id)
            WHERE l.season_id=? AND p.eliminated AND p.queen_id IS NOT NULL AND NOT EXISTS (
              SELECT 1 FROM results r WHERE r.season_id=l.season_id AND r.episode=l.episode AND r.queen_id=p.queen_id
              AND r.outcome IN ('eliminated','quit','withdrew','disqualified','returned_lost'))""", sid)[0][0]
        if contra:
            flag("mismatch", f"{contra} lip sync eliminations not in the progress table")
        if s["format"] == "main":
            # in main seasons the eliminated queen lip synced, except judges' cuts before a final
            unlipsynced = [f"{r[1]} (e{r[0]})" for r in q(con, """
                SELECT r.episode, q.name FROM results r JOIN queens q USING (queen_id)
                WHERE r.season_id=? AND r.outcome='eliminated'
                AND r.episode < (SELECT max(episode) FROM results x WHERE x.season_id=r.season_id)
                AND EXISTS (SELECT 1 FROM lipsyncs l WHERE l.season_id=r.season_id AND l.episode=r.episode)
                AND NOT EXISTS (SELECT 1 FROM lipsync_participants p JOIN lipsyncs l USING (lipsync_id)
                                WHERE l.season_id=r.season_id AND l.episode=r.episode AND p.queen_id=r.queen_id)""", sid)]
            if unlipsynced:
                flag("gap", f"eliminated without lip syncing: {unlipsynced}")

        # --- judges and episode facts
        j_eps = q(con, "SELECT count(DISTINCT episode) FROM judges WHERE season_id=?", sid)[0][0]
        f_eps = q(con, "SELECT count(DISTINCT episode) FROM episode_facts WHERE season_id=?", sid)[0][0]
        if s["n_episodes"] and f_eps == 0:
            flag("missing", "no episode facts (summary bullets)")
        if s["n_episodes"] and j_eps < s["n_episodes"] * 0.5:
            # not always a gap: some franchises (Down Under) rarely had guest judges
            flag("note", f"guest judges for only {j_eps} of {s['n_episodes']} episodes")

        cov = con.execute("""
            SELECT avg((age IS NOT NULL)::int), avg((hometown IS NOT NULL)::int)
            FROM appearances WHERE season_id=?""", [sid]).fetchone()
        comp = con.execute("""
            SELECT count(*), avg((critique IS NULL AND outcome='safe')::int)
            FROM results WHERE season_id=? AND outcome IN ('win','high','safe','low','bottom','eliminated')""",
                           [sid]).fetchone()
        ctype = con.execute("""SELECT avg((challenge_type='other' OR challenge_type IS NULL)::int)
                               FROM episodes WHERE season_id=?""", [sid]).fetchone()[0]
        report[sid] = {
            "franchise_id": s["franchise_id"],
            "airing": airing,
            "n_episodes": s["n_episodes"], "n_queens": n_q, "n_lipsyncs": n_ls,
            "episodes_with_judges": j_eps,
            "share_age": round(cov[0] or 0, 2), "share_hometown": round(cov[1] or 0, 2),
            "share_safe_unknown": round(comp[1] or 0, 2),
            "share_challenge_untyped": round(ctype or 0, 2),
            "issues": issues,
        }
    return report


def to_markdown(rep: dict) -> str:
    lines = ["# Completeness audit", ""]
    n_issue = sum(1 for r in rep.values() if r["issues"])
    lines += [f"{len(rep)} seasons; {n_issue} with at least one issue.", ""]
    lines += ["| season | eps | queens | lip syncs | judged eps | age | hometown | safe unknown | untyped challenge | issues |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for sid, r in rep.items():
        iss = "; ".join(f"**{i['kind']}**: {i['msg']}" for i in r["issues"]) or ""
        air = " (airing)" if r["airing"] else ""
        lines.append(f"| {sid}{air} | {r['n_episodes']} | {r['n_queens']} | {r['n_lipsyncs']} | {r['episodes_with_judges']} "
                     f"| {r['share_age']:.0%} | {r['share_hometown']:.0%} | {r['share_safe_unknown']:.0%} "
                     f"| {r['share_challenge_untyped']:.0%} | {iss} |")
    return "\n".join(lines) + "\n"


def main():
    con = duckdb.connect(str(DB), read_only=True)
    rep = audit(con)
    # table-wide: keys that must be unique
    for table, key in [("results", "season_id, episode, queen_id, stage"), ("appearances", "season_id, queen_id"),
                       ("lipsyncs", "lipsync_id"), ("episodes", "season_id, episode")]:
        n = con.execute(f"SELECT count(*) FROM (SELECT 1 FROM {table} GROUP BY {key} HAVING count(*) > 1)").fetchone()[0]
        if n:
            print(f"[WARN] {table}: {n} duplicate keys on ({key})")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "audit.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False))
    (OUT / "audit.md").write_text(to_markdown(rep))
    kinds = {}
    for r in rep.values():
        for i in r["issues"]:
            kinds[i["kind"]] = kinds.get(i["kind"], 0) + 1
    print(f"{len(rep)} seasons, issues by kind: {kinds} -> {OUT}/audit.md")


if __name__ == "__main__":
    main()
