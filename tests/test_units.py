from dragrace.codes import classify, parse_legend
from dragrace.html import soup_of, table_grid
from dragrace.names import CastResolver, split_names
from dragrace.parse import extract_critiques, fact_key, parse_rank, parse_song
from dragrace.html import Cell


def test_table_grid_expands_spans():
    t = soup_of("""<table>
      <tr><th rowspan=2>A</th><th colspan=2>B</th></tr>
      <tr><td>1</td><td>2</td></tr>
      <tr><td>x</td><td colspan=2 rowspan=2>y</td></tr>
      <tr><td>z</td></tr></table>""").table
    g = table_grid(t)
    assert [[c.text for c in row] for row in g] == [
        ["A", "B", "B"], ["A", "1", "2"], ["x", "y", "y"], ["z", "y", "y"]]
    assert g[3][2].origin == (2, 1)


def test_legend_and_classification_depend_on_season():
    legend = parse_legend([
        "TOP2 indicates that the contestant won the challenge, but lost the Lip Sync for Your Legacy.",
        "STAY indicates that the contestant won the initial lip sync to stay in the competition.",
        "WDR (Withdrew) indicates that Eureka was removed from the competition due to injury.",
    ])
    assert classify("TOP2", legend["TOP2"], "all_stars").won_challenge
    main = classify("TOP2", "the contestant was one of the two best performing in the challenge, "
                            "but lost the lip sync to win it.", "main")
    assert (main.outcome, main.won_challenge) == ("high", False)
    assert classify("STAY", legend["STAY"], "main").outcome == "safe"
    assert classify("WDR", legend["WDR"], "main").outcome == "withdrew"
    assert classify("ELIM", None, "main").in_bottom
    assert classify("Miss C", None, "main").award == "Miss C"
    assert classify("TOP2", None, "versus").outcome == "win"


def test_resolver_matches_short_and_renamed_names():
    r = CastResolver({"Trinity Taylor": ["Trinity Taylor", "Trinity the Tuck"],
                      "Kornbread": ['Kornbread "The Snack" Jeté'],
                      "Jade": ["Jade"], "Jade Jolie": ["Jade Jolie"]})
    assert r.resolve("Trinity the Tuck") == "Trinity Taylor"
    assert r.resolve("Kornbread") == "Kornbread"
    assert r.resolve("Jade") == "Jade"           # exact wins over prefix
    assert r.resolve("Nobody") is None and "Nobody" in r.misses
    assert r.find_in_text("Jade Jolie and Trinity the Tuck lip sync") == ["Jade Jolie", "Trinity Taylor"]


def test_critiques_split_on_while():
    r = CastResolver({n: [n] for n in ["Olivia Lux", "Symone", "Gottmik", "Kandy Muse"]})
    got = extract_critiques("Olivia Lux and Symone receive positive critiques, while Gottmik and "
                            "Kandy Muse receive negative critiques. Symone wins.", r)
    assert got == {"Olivia Lux": "positive", "Symone": "positive", "Gottmik": "negative", "Kandy Muse": "negative"}


def test_small_parsers():
    assert [parse_rank(x) for x in ["Winner", "Winners", "Runner-up", "Runners-up", "11th place", "Eliminated"]] == [1, 1, 2, 2, 11, None]
    assert fact_key("Mini-Challenge Winners") == "mini_challenge_winner"
    assert fact_key("Guest Judge(s)") == "guest_judge"
    assert fact_key("Farwell Message") == "farewell_message"
    assert split_names("A, B and C") == ["A", "B", "C"]
    td = soup_of('<td>"<a href="./Call_Me_Maybe">Call Me Maybe</a>"<br/>(<a href="./Carly_Rae_Jepsen">Carly Rae Jepsen</a>)</td>').td
    song = parse_song(Cell(td, False, (0, 0)))
    assert (song["song"], song["artist"], song["song_wiki"], song["artist_wikis"]) == (
        "Call Me Maybe", "Carly Rae Jepsen", "Call Me Maybe", ["Carly Rae Jepsen"])


def test_one_off_codes():
    # du-vtw-01: a planted mole who left once revealed
    assert classify("MOLE", "at the beginning of episode 2, Raven was revealed to be a mole", "versus").outcome == "withdrew"
    # mx-lr-01: eliminated, then saved by the Lotería twist: up for elimination, not out
    lot = classify("LOT", "the contestant was eliminated but saved by the judges using the Lotería Twist", "versus")
    assert lot.outcome == "bottom" and lot.in_bottom
    assert classify("LOT", None, "versus").outcome == "bottom"
