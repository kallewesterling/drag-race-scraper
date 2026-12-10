"""Wikidata links in the built tables: well-formed, unique per queen, and never a song
given its artist's item (what a redirect from a song without an article would do)."""

import re
from pathlib import Path

import duckdb
import pytest

DB = Path(__file__).resolve().parents[1] / "output/dragrace.duckdb"
QID = re.compile(r"^Q\d+$")


@pytest.fixture(scope="module")
def con():
    if not DB.exists():
        pytest.skip("not built")
    c = duckdb.connect(str(DB), read_only=True)
    if "wikidata_source" not in [r[0] for r in c.execute("DESCRIBE queens").fetchall()]:
        pytest.skip("built before Wikidata links")
    return c


def test_qids_are_well_formed(con):
    vals = [r[0] for r in con.execute("""
        SELECT wikidata_qid FROM queens UNION ALL SELECT wikidata_qid FROM seasons
        UNION ALL SELECT wikidata_qid FROM franchises UNION ALL SELECT wikidata_qid FROM judges
        UNION ALL SELECT song_qid FROM lipsyncs UNION ALL SELECT hometown_qid FROM appearances
        UNION ALL SELECT unnest(artist_qids) FROM lipsyncs UNION ALL SELECT unnest(network_qids) FROM seasons
        UNION ALL SELECT unnest(country_qids) FROM franchises""").fetchall() if r[0] is not None]
    assert vals and all(QID.match(v) for v in vals)


def test_every_franchise_and_season_is_linked(con):
    assert con.execute("SELECT count(*) FROM franchises WHERE wikidata_qid IS NULL").fetchone()[0] == 0
    assert con.execute("SELECT count(*) FROM seasons WHERE wikidata_qid IS NULL").fetchone()[0] == 0


def test_queen_links_are_unique_and_sourced(con):
    assert con.execute("SELECT count(*) FROM (SELECT wikidata_qid FROM queens WHERE wikidata_qid IS NOT NULL "
                       "GROUP BY 1 HAVING count(*) > 1)").fetchone()[0] == 0
    assert con.execute("SELECT count(*) FROM queens WHERE (wikidata_qid IS NULL) <> (wikidata_source IS NULL)").fetchone()[0] == 0
    sources = {r[0] for r in con.execute("SELECT DISTINCT wikidata_source FROM queens WHERE wikidata_source IS NOT NULL").fetchall()}
    assert sources <= {"wikipedia", "wikidata_season", "reviewed"}


def test_a_song_is_never_its_artist(con):
    assert con.execute("SELECT count(*) FROM lipsyncs WHERE song_qid IS NOT NULL "
                       "AND list_contains(artist_qids, song_qid)").fetchone()[0] == 0


def test_known_links(con):
    # regression anchors from the 2026-12-10 build
    assert con.execute("SELECT DISTINCT wikidata_qid FROM judges WHERE name = 'Graham Norton'").fetchall() == [("Q19154",)]
    assert con.execute("SELECT wikidata_qid, wikidata_source FROM queens WHERE queen_id = 'jinkx-monsoon'").fetchone()[1] == "wikipedia"
    # Susan (Belgium 1) has no English article: matched through Wikidata's list of participants
    assert con.execute("SELECT wikidata_qid, wikidata_source FROM queens WHERE queen_id = 'susan'").fetchone() == ("Q123347347", "wikidata_season")
    # a song and its artist get different items
    song, artists = con.execute("SELECT song_qid, artist_qids FROM lipsyncs WHERE song = 'Supermodel (You Better Work)' LIMIT 1").fetchone()
    assert song and artists and song not in artists
