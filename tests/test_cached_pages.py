"""Integration checks against cached Wikipedia pages; skipped when nothing is cached."""

import pytest
import yaml

from dragrace.fetch import cache_path
from dragrace.parse import parse_season

REG = yaml.safe_load(open("seasons.yml"))
P2S = {s["page"]: s["season_id"] for s in REG["seasons"]}


def season(sid):
    s = next(s for s in REG["seasons"] if s["season_id"] == sid)
    path = cache_path(s["page"])
    if not path.exists():
        pytest.skip(f"{sid} not cached; run `drag-race-scrape fetch`")
    return parse_season(path.read_text(), sid, REG["franchises"][s["franchise_id"]]["format"], P2S)


def test_us09_known_facts():
    d = season("us-09")
    sasha = next(c for c in d.cast if c["name"] == "Sasha Velour")
    assert sasha["final_rank"] == 1 and sasha["wiki_title"] == "Sasha Velour"
    trinity = next(c for c in d.cast if c["name"] == "Trinity Taylor")
    assert trinity["wiki_title"] == "Trinity the Tuck"
    wins = {r["episode"] for r in d.results if r["cast_key"] == "Sasha Velour" and r["won_challenge"]}
    assert {4, 9} <= wins
    final = [p for p in d.lipsync_participants if p["lipsync_id"].startswith("us-09-e14")]
    assert {(p["name"], p["result"]) for p in final} >= {("Sasha Velour", "won")}


def test_all_stars_original_seasons_resolve():
    d = season("global-as-01")
    alyssa = next(c for c in d.cast if c["name"] == "Alyssa Edwards")
    assert alyssa["original_seasons"] == ["us-05", "us-as-02"]


def lipsync(d, ep):
    return {(p["name"], p["role"], p["result"]) for p in d.lipsync_participants
            if p["lipsync_id"].startswith(f"{d.season_id}-e{ep:02d}-")}


def test_assassin_not_displaced_by_bracketed_voters():
    # "Priyanka (Jessica, Jimbo)": the brackets name who voted, not who lip synced
    d = season("us-as-08")
    assert lipsync(d, 10) == {("Kandy Muse", "lipsyncer", "lost"), ("Priyanka", "assassin", "won")}
    assert not any("unresolved names" in w for w in d.warnings)


def test_elimination_picks_are_not_lip_syncers():
    # "Jimbo (Janey)": Janey is Jimbo's pick for elimination, not a lip syncer
    d = season("uk-vtw-01")
    assert {n for n, _, _ in lipsync(d, 1)} == {"Jimbo", "Pangina Heals"}


def test_all_stars_1_teams_link_to_the_queens_who_performed():
    # "Latrila (Manila)": team Latrila, Manila Luzon lip synced
    d = season("us-as-01")
    rows = {(p["team"], p["cast_key"], p["result"]) for p in d.lipsync_participants
            if p["lipsync_id"].startswith("us-as-01-e03-")}
    assert rows == {("Latrila", "Manila Luzon", "lost"), ("Rujubee", "Jujubee", "won")}
    assert all(p["cast_key"] for p in d.lipsync_participants)


def test_split_tie_rows_are_one_lip_sync():
    # US 5 e4: one row spanning two, result cell split: a double sashay
    d = season("us-05")
    assert lipsync(d, 4) == {("Honey Mahogany", "lipsyncer", "tie_lost"), ("Vivienne Pinay", "lipsyncer", "tie_lost")}
    # All Stars 4 finale: co-winners
    d = season("us-as-04")
    assert {r for _, _, r in lipsync(d, 10)} == {"tie_won"}
