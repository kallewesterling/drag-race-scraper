"""Parse one season's Wikipedia page into row dicts for the tidy tables.

Queens are referred to by a season-local `cast_key` (the billed name) here; `build.py`
turns cast keys into global `queen_id`s once every season has been parsed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from bs4 import Tag

from .codes import classify, parse_legend
from .html import (
    Cell,
    clean_text,
    find_section,
    own_tables,
    soup_of,
    table_grid,
    wiki_links,
    wiki_title,
)
from .names import CastResolver, norm_name, split_names


@dataclass
class SeasonData:
    season_id: str
    infobox: dict = field(default_factory=dict)
    cast: list[dict] = field(default_factory=list)          # one row per queen
    results: list[dict] = field(default_factory=list)       # queen x episode
    legend: list[dict] = field(default_factory=list)        # code -> description
    episodes: list[dict] = field(default_factory=list)
    facts: list[dict] = field(default_factory=list)         # bullet points under each episode
    judges: list[dict] = field(default_factory=list)
    critiques: list[dict] = field(default_factory=list)     # queen x episode, from summaries
    lipsyncs: list[dict] = field(default_factory=list)
    lipsync_participants: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    resolver: CastResolver | None = None


def parse_season(html: str, season_id: str, season_format: str, page_to_season: dict[str, str]) -> SeasonData:
    soup = soup_of(html)
    data = SeasonData(season_id)
    data.infobox = parse_infobox(soup)

    sec = find_section(soup, "contestants")
    if sec is None or not own_tables(sec):
        data.warnings.append("no contestants table")
        return data
    data.cast = parse_contestants(own_tables(sec)[0], season_id, page_to_season)
    resolver = CastResolver({c["cast_key"]: c["_names"] for c in data.cast})
    data.resolver = resolver

    sec = find_section(soup, lambda t: "progress" in t)
    if sec is not None and own_tables(sec):
        parse_progress(sec, data, season_format, resolver)
    else:
        data.warnings.append("no contestant progress table")

    sec = find_section(soup, lambda t: t.startswith("lip sync"))
    if sec is not None and own_tables(sec):
        parse_lipsyncs(own_tables(sec)[0], data, resolver)
    else:
        data.warnings.append("no lip syncs table")

    tables = soup.find_all("table", class_="wikiepisodetable")
    if tables:
        parse_episodes(tables, data, resolver)
    else:
        data.warnings.append("no episodes table")

    parse_ratings(soup, data)
    if resolver.misses:
        data.warnings.append(f"unresolved names: {sorted(resolver.misses)}")
    return data


# --------------------------------------------------------------------------- infobox

def parse_infobox(soup) -> dict:
    box = soup.find("table", class_="infobox")
    if box is None:
        return {}
    out, links = {}, {}
    for tr in box.find_all("tr"):
        th, td = tr.find("th", class_="infobox-label"), tr.find("td", class_="infobox-data")
        if th and td:
            out[clean_text(th)] = clean_text(td)
            links[clean_text(th)] = wiki_links(td)
    out["_links"] = links   # label -> article titles linked in that row (networks, for Wikidata)
    return out


# --------------------------------------------------------------------------- contestants

PLACE_RE = re.compile(r"(\d+)\s*(?:st|nd|rd|th)\b", re.I)


def parse_rank(outcome: str) -> int | None:
    o = outcome.lower()
    if re.search(r"\b(co-)?winners?\b", o) and "runner" not in o:  # "Winners": All Stars 4
        return 1
    if "runner" in o:
        return 2
    m = PLACE_RE.search(o)
    return int(m.group(1)) if m else None


def parse_contestants(table: Tag, season_id: str, page_to_season: dict[str, str]) -> list[dict]:
    grid = table_grid(table)
    if not grid:
        return []
    header = [c.text if c else "" for c in grid[0]]
    name_col = next((i for i, h in enumerate(header) if h.lower().startswith("contestant")), 0)
    rows: dict[tuple[int, int], dict] = {}
    for row in grid[1:]:
        first = row[name_col]
        if first is None or not first.text or first.text == header[name_col]:
            continue
        key = first.origin
        rec = rows.get(key)
        if rec is None:
            name = re.sub(r"\s*\(.*?\)$", "", first.text).strip()
            link = next((wiki_title(a) for a in first.el.find_all("a") if wiki_title(a)), None)
            if link and link in page_to_season:
                link = None
            rec = rows[key] = {
                "season_id": season_id,
                "cast_key": name,
                "name": name,
                "wiki_title": link,
                "age": None,
                "hometown": None,
                "hometown_wiki": None,
                "outcome": None,
                "final_rank": None,
                "original_seasons": [],
                "original_placements": [],
                "extra": {},
                "_names": [name] + ([link, re.sub(r"\s*\(.*\)$", "", link)] if link else []),
                "_cells": set(),
            }
        for col, cell in enumerate(row):
            if col == name_col or cell is None or (cell.origin, col) in rec["_cells"]:
                continue
            rec["_cells"].add((cell.origin, col))
            h = header[col].lower()
            text = cell.text
            if h == "age":
                m = re.search(r"\d+", text)
                rec["age"] = int(m.group()) if m else None
            elif h in ("hometown", "city", "home town", "hometown/city"):
                rec["hometown"] = text
                rec["hometown_wiki"] = (cell.links or [None])[0]
            elif h == "outcome":
                rec["outcome"] = text
                rec["final_rank"] = parse_rank(text)
            elif h.startswith("original season") or h.startswith("winning season"):
                linked = [page_to_season.get(t) for t in cell.links]
                rec["original_seasons"].append(next((s for s in linked if s), None) or
                                               next((f"wiki:{t}" for t in cell.links if "Drag Race" in t), text))
            elif h.startswith("original placement"):
                rec["original_placements"].append(text)
            elif text:
                rec["extra"][header[col]] = text
    for rec in rows.values():
        del rec["_cells"]
    return list(rows.values())


# --------------------------------------------------------------------------- progress

def parse_progress(sec: Tag, data: SeasonData, season_format: str, resolver: CastResolver) -> None:
    # Most pages use legend boxes; some (e.g. Latina Royale) a definition list of "X indicates ..."
    legend_texts = [clean_text(d) for d in sec.find_all("div", class_="legend")]
    legend_texts += [t for t in (clean_text(d) for d in sec.select("dl > dd")) if " indicate" in t]
    legend = parse_legend(legend_texts)
    data.legend = [{"season_id": data.season_id, "code": k, "description": v} for k, v in legend.items()]

    grid = table_grid(own_tables(sec)[0])
    corner = grid[0][0]
    n_head = sum(1 for row in grid if row[0] is not None and row[0].origin == corner.origin)
    episode_cols: dict[int, int] = {}
    extra_cols: dict[int, str] = {}
    for col in range(1, len(grid[0])):
        labels = [grid[r][col].text if grid[r][col] else "" for r in range(n_head)]
        m = re.match(r"^(\d+)", labels[-1])
        if m and labels[0].lower() not in ("points", "stars", "badges", "team"):
            episode_cols[col] = int(m.group(1))
        else:
            extra_cols[col] = labels[0]

    by_key = {c["cast_key"]: c for c in data.cast}
    for row in grid[n_head:]:
        if row[0] is None or not row[0].is_header:
            continue
        name = row[0].text
        key = resolver.resolve(name)
        if key is None:
            data.warnings.append(f"progress: unknown contestant {name!r}")
            continue
        for col, label in extra_cols.items():
            if row[col] is not None and row[col].text:
                by_key[key]["extra"][label] = row[col].text
        seen: set = set()
        stages: dict[int, int] = {}  # a finale or award can take several columns of one episode
        for col, ep in episode_cols.items():
            cell = row[col]
            if cell is None or (cell.origin, ep) in seen:
                continue
            seen.add((cell.origin, ep))
            code = cell.text
            p = classify(code, legend.get(code), season_format, cell.style)
            if p.outcome == "absent":
                continue
            stages[ep] = stages.get(ep, 0) + 1
            data.results.append({
                "season_id": data.season_id,
                "episode": ep,
                "stage": stages[ep],
                "cast_key": key,
                "code": code,
                "code_description": p.description,
                "outcome": p.outcome,
                "won_challenge": p.won_challenge,
                "in_bottom": p.in_bottom,
                "award": p.award,
            })


# --------------------------------------------------------------------------- lip syncs

PARTICIPANT_HEAD = re.compile(r"contestant|top|bottom|lip sync|assassin|challenge winner|host|team|queens|slaysian|vs", re.I)


PLACEHOLDERS = {"vs", "none", "nobody", "n/a", "tba", "tbd", "—", "-", "–"}


def _names_in(cell: Cell | None, resolver: CastResolver, outsiders: bool = False,
              known_outsiders: set[str] = frozenset()) -> list[tuple[str | None, str]]:
    """(cast_key or None, name as written) for each name in a cell.

    Parentheticals are dropped first: in a cell such as "Priyanka (Jessica, Jimbo)" they
    name other queens (here, who voted for the elimination), not lip syncers.

    With outsiders=True (lip sync assassins, hosts) names not in the cast are expected and
    are not recorded as misses; build.py links them to queens from other seasons by name.
    Names in known_outsiders (outsiders already seen in this lip sync, e.g. an assassin
    named again in the Winner column) are not recorded as misses either.
    """
    if cell is None:
        return []
    text = re.sub(r"\s*\([^()]*\)", "", cell.text or "").strip()
    if not text or text.lower().strip(".") in PLACEHOLDERS:
        return []
    keys = resolver.find_in_text(text)
    if keys:
        return [(k, k) for k in keys]
    names = [n for n in split_names(text) if n.lower().strip(".") not in PLACEHOLDERS]
    if outsiders:
        return [(None, n) for n in names]
    return [(None, n) if n in known_outsiders else (resolver.resolve(n), n) for n in names]


def _team_cell(cell: Cell | None, teams: dict[str, list[str]], resolver: CastResolver):
    """For a team lip sync cell such as "Latrila (Manila)": (team, [(cast_key, name)]).

    The bracket names the team mate(s) who performed. Without one, every member counts.
    Returns None when the cell is not a team name.
    """
    if cell is None or not teams:
        return None
    m = re.match(r"^\s*([^()]+?)\s*(?:\(([^()]*)\))?\s*$", cell.text or "")
    if not m or norm_name(m.group(1)) not in teams:
        return None
    team = m.group(1)
    members = teams[norm_name(team)]
    performers = [k for k in (resolver.resolve(n) for n in split_names(m.group(2) or "")) if k in members]
    return team, [(k, k) for k in (performers or members)]


def parse_song(cell: Cell | None) -> dict:
    if cell is None:
        return {"song": None, "artist": None, "song_wiki": None, "artist_wikis": []}
    text = cell.text
    m = re.match(r'^\s*"(.+?)"\s*(?:\((.*)\))?', text)
    song, artist = (m.group(1), m.group(2)) if m else (text, None)
    song_wiki, artist_wikis = None, []
    for a in cell.el.find_all("a"):
        t = wiki_title(a)
        if not t:
            continue
        if song_wiki is None and clean_text(a) in song:
            song_wiki = t
        elif t not in artist_wikis:
            artist_wikis.append(t)
    return {"song": song, "artist": artist, "song_wiki": song_wiki, "artist_wikis": artist_wikis}


def parse_lipsyncs(table: Tag, data: SeasonData, resolver: CastResolver) -> None:
    grid = table_grid(table)
    if not grid:
        return
    def layout(header_row: list[Cell | None]):
        header = [c.text if c else "" for c in header_row]
        low = [h.lower() for h in header]
        ep_col = next((i for i, h in enumerate(low) if h.startswith("episode")), 0)
        song_col = next((i for i, h in enumerate(low) if h.startswith("song")), None)
        after_song = [(i, h) for i, h in enumerate(low) if song_col is None or i > song_col]
        win_col = next((i for i, h in after_song if h.startswith("winner")), None)
        elim_col = next((i for i, h in after_song if h.startswith("eliminated")), None)
        other_cols = {i: header[i] for i, h in enumerate(low)
                      if song_col is not None and i > song_col and i not in (win_col, elim_col)}
        part_cols = [i for i in range(len(header))
                     if i not in (ep_col, song_col, win_col, elim_col) and i not in other_cols]
        assassin_cols = {i for i in part_cols if "assassin" in low[i] or low[i] == "host"}
        part_header = " / ".join(dict.fromkeys(header[i] for i in part_cols))
        return ep_col, song_col, win_col, elim_col, other_cols, part_cols, assassin_cols, part_header

    ep_col, song_col, win_col, elim_col, other_cols, part_cols, assassin_cols, part_header = layout(grid[0])
    teams: dict[str, list[str]] = {}  # team seasons (All Stars 1): team -> cast keys
    for c in data.cast:
        if c["extra"].get("Team"):
            teams.setdefault(norm_name(c["extra"]["Team"]), []).append(c["cast_key"])
    # A tie is often one row whose participant and song cells span two rows, with the result
    # cell split in two (a name in each). Rows sharing those spanning cells are one lip sync.
    recs: list[dict] = []
    for row in grid[1:]:
        cells = [c for c in row if c is not None]
        if cells and all(c.is_header for c in cells) and len({c.origin for c in cells}) > 1:
            # a header row partway down (e.g. "Final contestants ... Winner") changes the columns
            ep_col, song_col, win_col, elim_col, other_cols, part_cols, assassin_cols, part_header = layout(row)
            continue
        if not cells or all(c.is_header for c in cells) or len({c.origin for c in cells}) == 1:
            continue  # a full-width note row
        ep_text = row[ep_col].text if row[ep_col] else ""
        m = re.match(r"^(\d+)", ep_text)
        if not m:
            continue
        ep = int(m.group(1))
        song_origin = row[song_col].origin if song_col is not None and row[song_col] else None
        span_key = (ep, song_origin, tuple(row[i].origin if row[i] else None for i in part_cols))
        for i in (win_col, elim_col, *other_cols):
            if i is not None and row[i] is not None and row[i].origin == song_origin:
                row[i] = None
        win_cell = row[win_col] if win_col is not None else None
        elim_cell = row[elim_col] if elim_col is not None else None
        if recs and song_origin is not None and recs[-1]["span_key"] == span_key:
            prev = recs[-1]  # second half of a split tie: add its result cells
            for k, c in (("win_cells", win_cell), ("elim_cells", elim_cell)):
                if c is not None and all(c.origin != x.origin for x in prev[k]):
                    prev[k].append(c)
            continue
        participants: list[tuple[str | None, str, str]] = []
        seen_cells: set = set()
        performers: dict[str, list[tuple[str, str]]] = {}  # team -> the team mates who performed
        for i in part_cols:
            if row[i] is None or row[i].origin in seen_cells:
                continue
            seen_cells.add(row[i].origin)
            role = "assassin" if i in assassin_cols else "lipsyncer"
            team = _team_cell(row[i], teams, resolver)
            if team:
                performers[team[0]] = team[1]
                participants.append((None, team[0], role))
                continue
            for key, name in _names_in(row[i], resolver, outsiders=role == "assassin"):
                if all(p[1] != name for p in participants):
                    participants.append((key, name, role))
        recs.append({
            "span_key": span_key, "ep": ep, "participants": participants, "performers": performers,
            "win_col": win_col, "elim_col": elim_col, "part_header": part_header,
            "win_cells": [win_cell] if win_cell is not None else [],
            "elim_cells": [elim_cell] if elim_cell is not None else [],
            "song": parse_song(row[song_col] if song_col is not None else None),
            "other": {other_cols[i]: row[i].text for i in other_cols if row[i] is not None and row[i].text},
        })

    for seq, rec in enumerate(recs, start=1):
        ep, participants, performers = rec["ep"], rec["participants"], rec["performers"]
        lipsync_id = f"{data.season_id}-e{ep:02d}-{seq:02d}"
        outside = {n for k, n, _ in participants if k is None}  # assassins, hosts and teams
        winners = {n for c in rec["win_cells"] for _, n in _names_in(c, resolver, known_outsiders=outside)}
        losers = {n for c in rec["elim_cells"] for _, n in _names_in(c, resolver, known_outsiders=outside)}
        win_text = " / ".join(c.text for c in rec["win_cells"] if c.text) or None
        elim_text = " / ".join(c.text for c in rec["elim_cells"] if c.text) or None
        data.lipsyncs.append({
            "lipsync_id": lipsync_id,
            "season_id": data.season_id,
            "episode": ep,
            "seq": seq,
            **rec["song"],
            "participant_header": rec["part_header"],
            "winner_text": win_text,
            "eliminated_text": elim_text,
            "other": rec["other"],
        })
        win_col, elim_col = rec["win_col"], rec["elim_col"]
        names = [p[1] for p in participants]
        for key, name, role in participants:
            if len(names) == 1:
                result = "no_result"  # a solo performance (e.g. Spain 4's semifinal): nobody to beat
            elif win_col is not None and winners & set(names):
                result = "tie_won" if len(winners & set(names)) == len(names) else ("won" if name in winners else "lost")
            elif elim_col is not None:
                if not losers & set(names):
                    result = "tie_won"
                elif len(losers & set(names)) == len(names):
                    result = "tie_lost"
                else:
                    result = "lost" if name in losers else "won"
            else:
                result = "no_result"  # a showcase or finale performance; the table names no winner
            for member_key, member_name in performers.get(name, [(key, name)]):
                data.lipsync_participants.append({
                    "lipsync_id": lipsync_id,
                    "cast_key": member_key,
                    "name": member_name,
                    "team": name if name in performers else None,
                    "role": role,
                    "result": result,
                    "eliminated": name in losers,
                })


# --------------------------------------------------------------------------- episodes

FACT_KEYS: list[tuple[str, str]] = [
    (r"^guest judges?$|^guest judge\(s\)$", "guest_judge"),
    (r"^(alternating|alternative) (judges?|judge\(s\))$", "alternating_judge"),
    (r"^(alternating|guest) coach(es)?$", "coach"),
    (r"^special guests?$", "special_guest"),
    (r"^guest hosts?$", "guest_host"),
    (r"^mini ?challenge winners?$", "mini_challenge_winner"),
    (r"^mini ?challenge prizes?$", "mini_challenge_prize"),
    (r"^mini ?challenges?$", "mini_challenge"),
    (r"^(main|maxi) challenge winners?$|^challenge winners?$", "challenge_winner"),
    (r"^(main |maxi )?challenge prizes?$", "challenge_prize"),
    (r"^(main|maxi) challenges?$", "main_challenge"),
    (r"^runway (theme|category)s?$", "runway_theme"),
    (r"^runway winners?$", "runway_winner"),
    (r"^runway prizes?$", "runway_prize"),
    (r"^top (two|three|four)$", "top"),
    (r"^bottom (two|three|four)( teams)?$|^bottom$", "bottom"),
    (r"^lip ?sync songs?$", "lip_sync_song"),
    (r"^lip ?sync for (your|the) .* winners?$|^lip ?sync winners?$", "lip_sync_winner"),
    (r"^eliminated$", "eliminated"),
    (r"^fare?well messages?$", "farewell_message"),
    (r"^miss congeniality$", "miss_congeniality"),
    (r"^runners? ?up$", "runner_up"),
    (r"^winner$", "winner"),
]


def fact_key(raw: str) -> str:
    k = raw.lower().replace("–", " ").replace("-", " ").strip(" :")
    k = re.sub(r"\s+", " ", k)
    for pat, name in FACT_KEYS:
        if re.search(pat, k):
            return name
    return re.sub(r"[^a-z0-9]+", "_", k).strip("_")


CRITIQUE_PATTERNS = [
    (re.compile(r"positive critiques?|judges highlight|receive praise|best of the week|top of the week", re.I), "positive"),
    (re.compile(r"negative critiques?|worst of the week", re.I), "negative"),
]


def extract_critiques(summary: str, resolver: CastResolver) -> dict[str, str]:
    """cast_key -> positive/negative from sentences like 'A and B receive positive critiques'."""
    out: dict[str, str] = {}
    for sentence in re.split(r"(?<=[.!?])\s+", summary):
        for clause in re.split(r";|,? while |,? whereas |, and (?=[^,]+ receive)", sentence):
            for pat, label in CRITIQUE_PATTERNS:
                if pat.search(clause):
                    for key in resolver.find_in_text(clause):
                        out.setdefault(key, label)
    return out


def _episode_columns(table: Tag) -> dict[str, int]:
    head = table.find("tr")
    cols = {}
    for i, th in enumerate(head.find_all("th")):
        t = clean_text(th).lower()
        if "overall" in t:
            cols["overall"] = i
        elif t.startswith("no.") or t.startswith("no "):
            cols.setdefault("number", i)
        elif t.startswith("title"):
            cols["title"] = i
        elif "date" in t:
            cols["air_date"] = i
        elif "viewers" in t:
            cols["viewers"] = i
    return cols


def parse_episodes(tables: list[Tag], data: SeasonData, resolver: CastResolver) -> None:
    for table in tables:
        cols = _episode_columns(table)
        rows = [tr for tr in table.find_all("tr") if tr.find_parent("table") is table]
        current = None
        for tr in rows[1:]:
            classes = tr.get("class") or []
            if "vevent" in classes:
                cells = tr.find_all(["th", "td"], recursive=False)
                def col(name, cols=cols, cells=cells):
                    i = cols.get(name)
                    return cells[i] if i is not None and i < len(cells) else None
                num_text = clean_text(col("number") or col("overall"))
                m = re.search(r"\d+", num_text)
                if not m:
                    continue
                date_el = tr.find(class_="published") or tr.find(class_="dtstart")
                overall = re.search(r"\d+", clean_text(col("overall"))) if "overall" in cols else None
                current = {
                    "season_id": data.season_id,
                    "episode": int(m.group()),
                    "episode_overall": int(overall.group()) if overall else None,
                    "title": clean_text(col("title")).strip('"“”'),
                    "air_date": clean_text(date_el) if date_el else None,
                    "air_date_text": re.sub(r"\(.*?\)", "", clean_text(col("air_date"))).strip() or None,
                    "summary": None,
                }
                data.episodes.append(current)
            elif "expand-child" in classes and current is not None:
                desc = tr.find("td", class_="description") or tr
                box = desc.find(class_="shortSummaryText") or desc
                paras = [clean_text(p) for p in box.find_all("p") if p.find_parent("li") is None]
                current["summary"] = "\n\n".join(p for p in paras if p) or None
                _parse_facts(box, current, data, resolver)
                if current["summary"]:
                    for key, label in extract_critiques(current["summary"], resolver).items():
                        data.critiques.append({
                            "season_id": data.season_id, "episode": current["episode"],
                            "cast_key": key, "critique": label,
                        })


def _parse_facts(box: Tag, episode: dict, data: SeasonData, resolver: CastResolver) -> None:
    for li in box.find_all("li"):
        b = li.find("b")
        if b is None:
            continue
        key_raw = clean_text(b).rstrip(":").strip()
        full = clean_text(li)
        value = full[len(clean_text(b)):].lstrip(" :").strip() if full.startswith(clean_text(b)) else full
        key = fact_key(key_raw)
        data.facts.append({
            "season_id": data.season_id,
            "episode": episode["episode"],
            "key": key,
            "key_raw": key_raw,
            "value": value,
            "links": wiki_links(li),
        })
        if key in ("guest_judge", "alternating_judge", "special_guest", "guest_host", "coach"):
            anchors = {clean_text(a): wiki_title(a) for a in li.find_all("a") if wiki_title(a)}
            for name in split_names(value):
                data.judges.append({
                    "season_id": data.season_id,
                    "episode": episode["episode"],
                    "role": key,
                    "name": name,
                    "wiki_title": anchors.get(name),
                })


# --------------------------------------------------------------------------- ratings

def parse_ratings(soup, data: SeasonData) -> None:
    sec = find_section(soup, "ratings", "television ratings", "viewership")
    if sec is None:
        return
    tables = sec.find_all("table", class_="wikitable")
    if not tables:
        return
    grid = table_grid(tables[0])
    if not grid:
        return
    header = [c.text.lower() if c else "" for c in grid[0]]
    ep_col = next((i for i, h in enumerate(header) if h.startswith("episode") or h.startswith("no")), None)
    v_col = next((i for i, h in enumerate(header) if "viewers" in h and "dvr" not in h), None)
    if ep_col is None or v_col is None:
        return
    by_ep = {e["episode"]: e for e in data.episodes}
    for row in grid[1:]:
        if row[ep_col] is None or row[v_col] is None:
            continue
        m = re.match(r"^(\d+)", row[ep_col].text)
        v = re.search(r"\d+(?:\.\d+)?", row[v_col].text.replace(",", ""))
        if m and v and int(m.group(1)) in by_ep:
            by_ep[int(m.group(1))]["viewers"] = float(v.group())
            by_ep[int(m.group(1))]["viewers_unit"] = header[v_col]
