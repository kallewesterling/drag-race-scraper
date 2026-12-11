"""Build the review queue (review/queue.json) from the built tables and Wikidata.

Run after a build:  uv run python tools/review/make_queue.py

Kinds of item:
  judge, song, artist   no Wikipedia link, so no Wikidata item: candidates from a Wikidata
                        search, kept only if of the right kind (person or group; musical
                        work). A song candidate whose performer is the lip sync's artist is
                        marked and listed first.
  queen_link            a queen linked by hand in wikidata.yml: confirm or reject
  duplicate             a queen with two Wikidata items (her article's and her season's)
  conflict              a placement code that contradicts the episode summary's critique
  mc_code               an "MC" code with no legend entry: what does it mean?
  miss_congeniality     a season with no Miss Congeniality in our data: was there one?

Answers go to review/answers.jsonl (tools/review/serve.py). Wikidata answers are read by
the build (dragrace/build.py, load_review_answers); the others are for the next working
session to apply. Items already answered are left out by the server, not here.
"""

from __future__ import annotations

import difflib
import json
import re
import sys
import time
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dragrace import wikidata  # noqa: E402
from dragrace.names import norm_name  # noqa: E402

DB = ROOT / "output/dragrace.duckdb"
OUT = ROOT / "review/queue.json"
SEARCH_CACHE = ROOT / "cache/wikidata_search.json"
API = "https://www.wikidata.org/w/api.php"
WD = "https://www.wikidata.org/wiki/"


def session():
    s = wikidata._session()
    s.headers["Accept"] = "application/json"
    return s


def search(s, terms: set[str]) -> dict[str, list[dict]]:
    cache = json.loads(SEARCH_CACHE.read_text()) if SEARCH_CACHE.exists() else {}
    todo = sorted(t for t in terms if t and t not in cache)
    for i, t in enumerate(todo):
        r = s.get(API, params={"action": "wbsearchentities", "search": t, "language": "en", "uselang": "en",
                               "type": "item", "limit": 7, "format": "json"}, timeout=30)
        r.raise_for_status()
        cache[t] = [{"id": x["id"], "label": x.get("label", ""), "description": x.get("description", "")}
                    for x in r.json().get("search", [])]
        time.sleep(0.1)
        if i % 50 == 49:
            print(f"  searched {i + 1} of {len(todo)}", flush=True)
            SEARCH_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1))
    SEARCH_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1))
    return {k: v for k, v in cache.items() if not k.startswith("~")}   # "~" keys: fuzzy_search


def fuzzy_search(s, terms: set[str]) -> dict[str, list[str]]:
    """Wikidata full-text search with fuzzy terms ("Name~"): finds spelling variants that the
    prefix search misses (Luca Tomassini -> Luca Tommassini). Cached like search()."""
    cache = json.loads(SEARCH_CACHE.read_text()) if SEARCH_CACHE.exists() else {}
    todo = sorted(t for t in terms if t and "~" + t not in cache)
    for i, t in enumerate(todo):
        r = s.get(API, params={"action": "query", "list": "search", "srsearch": f"{t}~", "srlimit": 10,
                               "srnamespace": 0, "format": "json"}, timeout=30)
        r.raise_for_status()
        cache["~" + t] = [h["title"] for h in r.json().get("query", {}).get("search", [])]
        time.sleep(0.1)
        if i % 50 == 49:
            print(f"  fuzzy-searched {i + 1} of {len(todo)}", flush=True)
            SEARCH_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1))
    SEARCH_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1))
    return {t: cache.get("~" + t, []) for t in terms if t}


def close(a: str, b: str) -> bool:
    """A different spelling of the same name: same number of words, nearly the same letters."""
    a, b = norm_name(a or ""), norm_name(b or "")
    return a != b and len(a.split()) == len(b.split()) and difflib.SequenceMatcher(None, a, b).ratio() >= 0.9


# bulk-imported scholarly items: never a guest judge
SCHOLAR = re.compile(r"researcher|orcid|scientist|scholar|professor|academic", re.I)


def entities(s, ids: set[str]) -> dict[str, dict]:
    out = {}
    ids = sorted(i for i in ids if i)
    for i in range(0, len(ids), 50):
        r = s.get(API, params={"action": "wbgetentities", "ids": "|".join(ids[i:i + 50]), "languages": "en",
                               "props": "labels|descriptions|claims|sitelinks", "format": "json"}, timeout=60)
        r.raise_for_status()
        out.update(r.json().get("entities", {}))
    return out


def label(e: dict | None) -> str:
    return ((e or {}).get("labels", {}).get("en") or {}).get("value", "")


def claim_ids(e: dict, prop: str) -> list[str]:
    return [c["mainsnak"]["datavalue"]["value"]["id"] for c in e.get("claims", {}).get(prop, [])
            if c["mainsnak"].get("datavalue", {}).get("type") == "wikibase-entityid"]


def year(e: dict, prop: str = "P577") -> str:
    for c in e.get("claims", {}).get(prop, []):
        t = c["mainsnak"].get("datavalue", {}).get("value", {}).get("time")
        if t:
            return t[1:5]
    return ""


def enwiki(e: dict) -> str | None:
    t = e.get("sitelinks", {}).get("enwiki", {}).get("title")
    return "https://en.wikipedia.org/wiki/" + t.replace(" ", "_") if t else None


MUSIC = re.compile(r"sing|music|band|rapper|\bdj\b|group|duo|trio|artist|performer|composer|songwriter|drag|producer|idol|entertainer|actress|actor", re.I)


# A guest judge is a living person of a plausible age when the episode airs. Judges with
# known birth years were 17 to 89 at broadcast (2026-12-11), so the bounds leave margin.
MIN_AGE, MAX_AGE = 16, 100


def _when(e: dict, prop: str) -> tuple[int, str] | None:
    """(precision, ISO date) of a date claim; None if less precise than a year
    (Wikidata's "20th century" reads as 1901)."""
    for c in e.get("claims", {}).get(prop, []):
        v = c["mainsnak"].get("datavalue", {}).get("value", {})
        if v.get("time") and v.get("precision", 0) >= 9:
            return v["precision"], v["time"][1:11]
    return None


def implausible(e: dict, first_air: str, last_air: str) -> str | None:
    """Why this person can't have judged episodes aired first_air..last_air, or None."""
    born, died = _when(e, "P569"), _when(e, "P570")
    if born:
        age = int(last_air[:4]) - int(born[1][:4])
        if age > MAX_AGE or int(first_air[:4]) - int(born[1][:4]) < MIN_AGE:
            return f"born {born[1][:4]}"
    if died:
        precise = died[0] >= 11
        if (precise and died[1] < first_air) or (not precise and int(died[1][:4]) < int(first_air[:4])):
            return f"died {died[1][:4] if not precise else died[1]}"
    return None


def same(a: str, b: str) -> bool:
    return norm_name(a or "") == norm_name(b or "")


def fame(e: dict) -> int:
    return len(e.get("sitelinks", {}))


COMMONS = "https://commons.wikimedia.org/w/api.php"
PHOTO_TYPES = {"image/jpeg", "image/png", "image/webp"}


def _commons(s, **params):
    r = s.get(COMMONS, params={"action": "query", "format": "json", "formatversion": 2, **params}, timeout=60)
    r.raise_for_status()
    return r.json()


def _members(s, cat: str, typ: str) -> list[str]:
    out, cont = [], {}
    while True:
        j = _commons(s, list="categorymembers", cmtitle=cat, cmtype=typ, cmlimit=500, **cont)
        out += [m["title"] for m in j["query"]["categorymembers"]]
        if "continue" not in j:
            return out
        cont = j["continue"]


def photo_items(s, q, seasons) -> list[dict]:
    """queen_photo items: for each queen without a picture whose own category on Commons we
    can find, up to 8 photos from it to choose from (or none)."""
    missing = q("""SELECT q.queen_id, q.name, list(a.season_id ORDER BY a.season_id) FROM queens q
                   JOIN appearances a USING (queen_id) LEFT JOIN queen_images i USING (queen_id)
                   WHERE i.queen_id IS NULL GROUP BY 1, 2 ORDER BY 2""")
    by_name = {norm_name(n): (qid, n, sids) for qid, n, sids in missing}
    cats: dict[str, str] = {}
    for franchise_cat in _members(s, "Category:Drag Race contestants", "subcat"):
        for cat in _members(s, franchise_cat, "subcat"):
            hit = by_name.get(norm_name(re.sub(r"\s*\(.*\)$", "", cat.split(":", 1)[1])))
            if hit:
                cats.setdefault(hit[0], cat)
    # a category of her exact name, filed under drag queens or Drag Race
    rest = [(qid, n) for qid, n, _ in missing if qid not in cats]
    for i in range(0, len(rest), 50):
        chunk = rest[i:i + 50]
        j = _commons(s, prop="categoryinfo|categories", cllimit="max", redirects=1,
                     titles="|".join(f"Category:{n}" for _, n in chunk))
        for page in j["query"].get("pages", []):
            parents = " ".join(c["title"].lower() for c in page.get("categories", []))
            if (page.get("categoryinfo") or {}).get("files") and any(k in parents for k in ("drag queen", "drag race", "rupaul")):
                hit = by_name.get(norm_name(page["title"].split(":", 1)[1]))
                if hit:
                    cats.setdefault(hit[0], page["title"])
    items = []
    for qid_, cat in sorted(cats.items()):
        _, name, sids = by_name[next(k for k, v in by_name.items() if v[0] == qid_)]
        def photos(c):
            j = _commons(s, generator="categorymembers", gcmtitle=c, gcmtype="file", gcmlimit=30,
                         prop="imageinfo", iiprop="url|mime", iiurlwidth=240)
            return sorted((p for p in j.get("query", {}).get("pages", [])
                           if (p.get("imageinfo") or [{}])[0].get("mime") in PHOTO_TYPES), key=lambda p: p["title"])
        files = photos(cat)
        if len(files) < 8:   # photos are often filed one level down (by event or year)
            for sub in _members(s, cat, "subcat")[:5]:
                files += [f for f in photos(sub) if f["title"] not in {x["title"] for x in files}]
        files = files[:8]
        if not files:
            continue
        items.append({"id": f"queen_photo:{qid_}", "kind": "queen_photo", "title": name,
                      "question": "Which of these photos shows her best (in drag, face visible)? It goes in a circle on her page, credited.",
                      "context": [", ".join(seasons[x] for x in sids), f"From {cat} on Wikimedia Commons"],
                      "links": [{"label": f"{cat} on Commons", "url": "https://commons.wikimedia.org/wiki/" + cat.replace(" ", "_")}],
                      "options": [{"value": f["title"].split(":", 1)[1], "label": f["title"].split(":", 1)[1][:60],
                                   "thumb": f["imageinfo"][0]["thumburl"].split("?")[0],
                                   "commons": f["imageinfo"][0]["descriptionurl"]} for f in files],
                      "none": "None of these is her, or none is good"})
    return items


def main():
    con = duckdb.connect(str(DB), read_only=True)
    q = lambda sql, *a: con.execute(sql, list(a)).fetchall()
    seasons = {sid: f"{name} {num}" if n > 1 or fmt == "main" else name
               for sid, name, num, n, fmt in q("""SELECT s.season_id, f.name, s.number,
                   count(*) OVER (PARTITION BY s.franchise_id), f.format FROM seasons s JOIN franchises f USING (franchise_id)""")}
    page = dict(q("SELECT season_id, wiki_page FROM seasons"))
    wp = lambda sid: "https://en.wikipedia.org/wiki/" + page[sid].replace(" ", "_")
    items = []

    # ---------- judges, songs, artists without an item
    judges = q("""SELECT j.name, list(DISTINCT j.season_id ORDER BY j.season_id), count(*),
                         min(e.air_date)::VARCHAR, max(e.air_date)::VARCHAR
                  FROM judges j LEFT JOIN episodes e USING (season_id, episode)
                  WHERE j.wikidata_qid IS NULL GROUP BY 1 ORDER BY 3 DESC, 1""")
    songs = q("""SELECT song, artist, list(DISTINCT lipsync_id ORDER BY lipsync_id), any_value(artist_qids)
                 FROM lipsyncs WHERE song IS NOT NULL AND song_qid IS NULL GROUP BY 1, 2 ORDER BY count(*) DESC, 1""")
    artists = q("""SELECT artist, list(DISTINCT lipsync_id ORDER BY lipsync_id) FROM lipsyncs
                   WHERE artist IS NOT NULL AND (artist_qids IS NULL OR len(list_filter(artist_qids, lambda x: x IS NOT NULL)) = 0)
                   GROUP BY 1 ORDER BY count(*) DESC, 1""")
    s = session()
    print("searching Wikidata…", flush=True)
    found = search(s, {n for n, *_ in judges} | {t for t, *_ in songs} | {a for a, _ in artists})
    fuzzy = fuzzy_search(s, {n for n, *_ in judges} | {a for a, _ in artists})
    cand_ids = {c["id"] for v in found.values() for c in v} | {c for v in fuzzy.values() for c in v}
    kinds = wikidata.kinds(cand_ids)
    ents = entities(s, {c for c in cand_ids if {"performer", "musical_work"} & set(kinds.get(c, []))})
    perf_ids = {p for e in ents.values() for p in claim_ids(e, "P175")}
    perf = entities(s, perf_ids - set(ents))
    perf.update(ents)

    def option(cid, extra=""):
        e = ents.get(cid, {})
        detail = " · ".join(x for x in [(e.get("descriptions", {}).get("en") or {}).get("value", ""), extra] if x)
        return {"value": cid, "label": label(e) or cid, "detail": detail, "url": WD + cid, "wiki": enwiki(e)}

    ruled_out = []
    for name, sids, n, first_air, last_air in judges:
        cands = []
        for c in found.get(name, []):
            if "performer" not in kinds.get(c["id"], []) or not same(c["label"], name):
                continue
            why = implausible(ents.get(c["id"], {}), first_air, last_air) if first_air else None
            if why:
                ruled_out.append(f"{name}: {c['id']} ({why})")
                continue
            cands.append(c["id"])
        cands.sort(key=lambda c: -fame(ents.get(c, {})))
        spelled = {}
        for c in fuzzy.get(name, []):   # spelling variants, after the exact matches
            e = ents.get(c, {})
            if c in cands or "performer" not in kinds.get(c, []) or not close(label(e), name) \
                    or SCHOLAR.search((e.get("descriptions", {}).get("en") or {}).get("value", "")):
                continue
            why = implausible(e, first_air, last_air) if first_air else None
            if why:
                ruled_out.append(f"{name}: {c} ({why})")
                continue
            cands.append(c)
            spelled[c] = label(e)
        if not cands:
            continue
        items.append({"id": f"judge:{norm_name(name)}", "kind": "judge", "title": name,
                      "question": "Which Wikidata item is this guest judge?",
                      "context": [f"Judged {n} episode{'s' if n > 1 else ''}: " + ", ".join(seasons[x] for x in sids)],
                      "links": [{"label": f"{seasons[sids[0]]} on Wikipedia", "url": wp(sids[0])}],
                      "options": [option(c, f"≈ spelled “{spelled[c]}”" if c in spelled else "") for c in cands],
                      "none": "None of these"})
    for title, artist, ids, artist_qids in songs:
        aq = {a for a in (artist_qids or []) if a}
        cands = []
        for c in found.get(title, []):
            if "musical_work" not in kinds.get(c["id"], []):
                continue
            if not same(c["label"], title) or "album" in (c.get("description") or "").lower():
                continue
            by = claim_ids(ents.get(c["id"], {}), "P175")
            names = ", ".join(label(perf.get(p)) or p for p in by)
            match = bool(aq & set(by)) or any(same(label(perf.get(p)), artist) for p in by)
            if by and not match:
                continue
            if not by and not (artist and norm_name(artist.split(" ft")[0].split(" feat")[0]) in norm_name(c.get("description") or "")):
                continue   # no performer recorded: the description must name the artist
            o = option(c["id"], " · ".join(x for x in [f"by {names}" if names else "", year(ents.get(c['id'], {}))] if x))
            o["match"] = match
            if match:
                o["detail"] = "✓ same artist · " + o["detail"]
            cands.append(o)
        if not cands:
            continue
        cands.sort(key=lambda o: not o["match"])
        sids = sorted({i.rsplit("-e", 1)[0] for i in ids})
        items.append({"id": f"song:{norm_name(title)}|{norm_name(artist or '')}", "kind": "song",
                      "title": f"“{title}”" + (f" by {artist}" if artist else ""),
                      "question": "Which Wikidata item is this lip sync song?",
                      "context": [f"Lip synced {len(ids)} time{'s' if len(ids) > 1 else ''}: " + ", ".join(seasons[x] for x in sids)],
                      "links": [{"label": f"{seasons[sids[0]]} on Wikipedia", "url": wp(sids[0])}],
                      "options": cands, "none": "None of these"})
    for artist, ids in artists:
        cands = sorted((c["id"] for c in found.get(artist, []) if "performer" in kinds.get(c["id"], [])
                        and same(c["label"], artist) and MUSIC.search(c.get("description") or "")),
                       key=lambda c: -fame(ents.get(c, {})))
        desc = lambda c: (ents.get(c, {}).get("descriptions", {}).get("en") or {}).get("value", "")
        spelled = {c: label(ents.get(c, {})) for c in fuzzy.get(artist, [])
                   if c not in cands and "performer" in kinds.get(c, []) and close(label(ents.get(c, {})), artist)
                   and MUSIC.search(desc(c))}
        cands += list(spelled)
        if not cands:
            continue
        sids = sorted({i.rsplit("-e", 1)[0] for i in ids})
        items.append({"id": f"artist:{norm_name(artist)}", "kind": "artist", "title": artist,
                      "question": "Which Wikidata item is this lip sync artist?",
                      "context": [f"{len(ids)} lip sync{'s' if len(ids) > 1 else ''}: " + ", ".join(seasons[x] for x in sids)],
                      "links": [{"label": f"{seasons[sids[0]]} on Wikipedia", "url": wp(sids[0])}],
                      "options": [option(c, f"≈ spelled “{spelled[c]}”" if c in spelled else "") for c in cands],
                      "none": "None of these"})

    # ---------- queens linked by hand, and queens with two items
    import yaml
    hand = (yaml.safe_load((ROOT / "wikidata.yml").read_text()) or {}).get("queens", {})
    qe = entities(s, set(hand.values()) | {"Q121603053", "Q117217293", "Q142352799", "Q142311981"})
    for qid_, item in hand.items():
        name, sids = q("SELECT q.name, list(a.season_id) FROM queens q JOIN appearances a USING (queen_id) WHERE queen_id = ? GROUP BY 1", qid_)[0]
        e = qe.get(item, {})
        items.append({"id": f"queen_link:{qid_}", "kind": "queen_link", "title": name,
                      "question": "Is this Wikidata item the queen from this season?",
                      "context": [", ".join(seasons[x] for x in sids)],
                      "links": [{"label": f"{seasons[sids[0]]} on Wikipedia", "url": wp(sids[0])}],
                      "options": [{"value": item, "label": f"Yes: {label(e) or item}",
                                   "detail": (e.get("descriptions", {}).get("en") or {}).get("value", ""), "url": WD + item, "wiki": enwiki(e)}],
                      "none": "No, a different person"})
    for qid_, a, b in [("robin-fierce", "Q121603053", "Q117217293"), ("katana", "Q142352799", "Q142311981")]:
        name, sids = q("SELECT q.name, list(a.season_id) FROM queens q JOIN appearances a USING (queen_id) WHERE queen_id = ? GROUP BY 1", qid_)[0]
        opts = [{"value": x, "label": f"{why}: {label(qe.get(x)) or x}", "detail": (qe.get(x, {}).get("descriptions", {}).get("en") or {}).get("value", ""),
                 "url": WD + x, "wiki": enwiki(qe.get(x, {}))} for x, why in [(a, "Linked from her Wikipedia article"), (b, f"Listed as a {seasons[sids[0]]} participant")]]
        items.append({"id": f"duplicate:{qid_}", "kind": "duplicate", "title": name,
                      "question": "Wikidata has two items for her. Which should we use? (If they're the same person, they can be merged on Wikidata.)",
                      "context": [", ".join(seasons[x] for x in sids)], "links": [],
                      "options": opts, "none": "They're different people"})

    # ---------- photos for queens without one: the files in her own category on Commons
    # (under "Drag Race contestants", or a category of her name filed under drag queens)
    items += photo_items(s, q, seasons)

    # ---------- data questions
    report = json.loads((ROOT / "output/report.json").read_text())
    for c in report.get("critique_conflicts", []):
        m = re.match(r"(\S+) e(\d+) (.+?): (\S+) but (positive|negative) critique", c)
        if not m:
            continue
        sid, ep, who, code, crit = m.groups()
        facts = q("SELECT key_raw, value FROM episode_facts WHERE season_id = ? AND episode = ? AND key IN "
                  "('top', 'bottom', 'challenge_winner', 'eliminated', 'main_challenge') ORDER BY key", sid, int(ep))
        desc = q("SELECT description FROM placement_codes WHERE season_id = ? AND code = ?", sid, code)
        items.append({"id": f"conflict:{sid}:{ep}:{norm_name(who)}", "kind": "conflict",
                      "title": f"{who}, {seasons[sid]} episode {ep}",
                      "question": f"The track record says {code}" + (f" ({desc[0][0]})" if desc else "")
                                  + f", but the episode summary's critique of her is {crit}. Which is right?",
                      "context": [f"{k}: {v}" for k, v in facts],
                      "summary": (q("SELECT summary FROM episodes WHERE season_id = ? AND episode = ?", sid, int(ep)) or [[None]])[0][0],
                      "highlight": who,
                      "links": [{"label": f"{seasons[sid]} on Wikipedia", "url": wp(sid)}],
                      "options": [{"value": "code", "label": f"The track record ({code})"},
                                  {"value": "critique", "label": f"The critique ({crit})"},
                                  {"value": "both", "label": "Both: the code means something else here"}],
                      "none": None})
    for sid, who, ep in q("""SELECT r.season_id, q.name, r.episode FROM results r JOIN queens q USING (queen_id)
                             WHERE r.code = 'MC' AND r.award IS DISTINCT FROM 'Miss C' ORDER BY 1"""):
        other = q("SELECT q.name FROM results r JOIN queens q USING (queen_id) WHERE r.season_id = ? AND r.award = 'Miss C'", sid)
        items.append({"id": f"mc_code:{sid}", "kind": "mc_code", "title": f"“MC” in {seasons[sid]}",
                      "question": f"{who} has the code MC in episode {ep}, and the legend doesn't explain it. What does it mean?",
                      "context": [f"Miss Congeniality (\"Miss C\") that season: {other[0][0]}" if other else "No \"Miss C\" that season."],
                      "links": [{"label": f"{seasons[sid]} on Wikipedia", "url": wp(sid)}],
                      "options": [{"value": "miss_congeniality", "label": "Miss Congeniality"},
                                  {"value": "other", "label": "Something else (say what in the note)"}],
                      "none": None})
    for sid, in q("""SELECT season_id FROM seasons s WHERE NOT EXISTS (SELECT 1 FROM results r
                     WHERE r.season_id = s.season_id AND r.award = 'Miss C') ORDER BY premiere_date"""):
        cast = q("SELECT q.queen_id, q.name FROM appearances a JOIN queens q USING (queen_id) WHERE season_id = ? "
                 "ORDER BY a.final_rank NULLS LAST, q.name", sid)
        items.append({"id": f"miss_congeniality:{sid}", "kind": "miss_congeniality", "title": seasons[sid],
                      "question": "Our data has no Miss Congeniality for this season. Was there one?",
                      "context": [], "links": [{"label": f"{seasons[sid]} on Wikipedia", "url": wp(sid)}],
                      "options": [{"value": qid_, "label": name} for qid_, name in cast],
                      "none": "No Miss Congeniality that season"})

    if ruled_out:
        print(f"{len(ruled_out)} judge candidates ruled out by age or death: " + "; ".join(ruled_out))
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({"items": items}, ensure_ascii=False, indent=1))
    counts = {}
    for i in items:
        counts[i["kind"]] = counts.get(i["kind"], 0) + 1
    print(f"{len(items)} items -> {OUT.relative_to(ROOT)}: {counts}")


if __name__ == "__main__":
    main()
