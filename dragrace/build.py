"""Parse every cached season page and write the tidy tables (see SCHEMA.md)."""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pandas as pd
import yaml

from .challenges import challenge_type
from .fetch import cache_path
from .identity import assign_queen_ids, resolve_titles
from .names import norm_name
from .parse import SeasonData, parse_season
from . import wikidata

OUTPUT = Path("output")
TABLES = [
    "franchises", "seasons", "queens", "queen_images", "appearances", "episodes", "results", "placement_codes",
    "lipsyncs", "lipsync_participants", "judges", "episode_facts",
]


def load_registry(path: Path = Path("seasons.yml")) -> dict:
    return yaml.safe_load(path.read_text())


def load_aliases(path: Path = Path("aliases.yml")) -> dict[str, str]:
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text()) or {}


MISS_C_NAMES = {"MC", "Miss D", "Miss DS", "Miss GP"}


def load_review_answers(path: Path = Path("review/answers.jsonl")) -> dict[str, dict]:
    """The latest answer per item from the review app (tools/review/): {id: {"value", ...}}."""
    if not path.exists():
        return {}
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            a = json.loads(line)
            out[a["id"]] = a
    return out


def load_wikidata_overrides(path: Path = Path("wikidata.yml")) -> dict:
    """Links checked by hand (wikidata.yml): {"queens": {queen_id: QID}}."""
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text()) or {}


def build(registry: dict, out_dir: Path = OUTPUT, only: set[str] | None = None, offline: bool = False) -> dict:
    franchises: dict = registry["franchises"]
    seasons_cfg = [s for s in registry["seasons"] if not only or s["season_id"] in only]
    page_to_season = {s["page"]: s["season_id"] for s in registry["seasons"]}

    parsed: dict[str, SeasonData] = {}
    revisions: dict[str, str | None] = {}
    for s in seasons_cfg:
        path = cache_path(s["page"])
        if not path.exists():
            print(f"[WARN] {s['season_id']}: not downloaded, skipping")
            continue
        html = path.read_text()
        m = re.search(r"Special:Redirect/revision/(\d+)", html[:5000])
        revisions[s["season_id"]] = m.group(1) if m else None
        fmt = franchises[s["franchise_id"]]["format"]
        parsed[s["season_id"]] = parse_season(html, s["season_id"], fmt, page_to_season)
    errata_applied = apply_errata(parsed)

    # ---- seasons
    season_rows = {}
    for i, s in enumerate(seasons_cfg):
        d = parsed.get(s["season_id"])
        if d is None:
            continue
        dates = sorted(e["air_date"] for e in d.episodes if e.get("air_date"))
        f = franchises[s["franchise_id"]]
        season_rows[s["season_id"]] = {
            "season_id": s["season_id"],
            "franchise_id": s["franchise_id"],
            "number": s["number"],
            "format": f["format"],
            "country": f["country"],
            "wiki_page": s["page"],
            "wiki_revision": revisions.get(s["season_id"]),
            "premiere_date": dates[0] if dates else None,
            "finale_date": dates[-1] if dates else None,
            "n_episodes": len({e["episode"] for e in d.episodes}),
            "n_queens": len(d.cast),
            "network": d.infobox.get("Original network") or d.infobox.get("Network"),
            # what the infobox claims, for the completeness audit
            "infobox_n_episodes": _int(d.infobox.get("No. of episodes")),
            "infobox_n_contestants": _int(d.infobox.get("No. of contestants")),
            "infobox_winner": d.infobox.get("Winner") or d.infobox.get("Winners"),
            "infobox_release": d.infobox.get("Original release") or d.infobox.get("Release"),
            "order": i,
            "sort_key": (dates[0] if dates else "9999", i),
        }

    # ---- identity
    all_cast = [c for d in parsed.values() for c in d.cast]
    titles = resolve_titles({c["wiki_title"] for c in all_cast if c["wiki_title"]}, offline=offline)
    # original-season links may point at redirects ("wiki:<title>"): resolve them to season_ids
    season_links = {o[5:] for c in all_cast for o in c["original_seasons"] if o.startswith("wiki:")}
    if season_links:
        link_meta = resolve_titles(season_links, offline=offline)
        for c in all_cast:
            c["original_seasons"] = [
                page_to_season.get((link_meta.get(o[5:]) or {}).get("canonical") or "", o[5:])
                if o.startswith("wiki:") else o
                for o in c["original_seasons"]
            ]
    for c in all_cast:
        c["original_seasons"] = [
            o if o in season_rows or o in page_to_season.values()
            else resolve_season_text(o, c["season_id"], registry) or o
            for o in c["original_seasons"]
        ]
    # Keep only references that are seasons (Pangina Heals' "original season" in UK vs. the
    # World is Drag Race Thailand, which she hosted); report the rest.
    unresolved_originals = []
    for c in all_cast:
        places = c["original_placements"] or []
        pairs = [(o, places[i] if i < len(places) else None) for i, o in enumerate(c["original_seasons"])]
        unresolved_originals += [f"{c['season_id']}: {c['name']}: {o}" for o, _ in pairs if o not in season_rows]
        kept = [(o, pl) for o, pl in pairs if o in season_rows]
        c["original_seasons"] = [o for o, _ in kept]
        if places:
            c["original_placements"] = [pl for _, pl in kept]
    ids, queens = assign_queen_ids(all_cast, season_rows, franchises, titles, load_aliases())

    def qid(season_id: str, cast_key: str | None) -> str | None:
        return ids.get((season_id, cast_key)) if cast_key else None

    # ---- appearances
    appearances = []
    for c in all_cast:
        appearances.append({
            "season_id": c["season_id"],
            "queen_id": qid(c["season_id"], c["cast_key"]),
            "name_as_billed": c["name"],
            "age": c["age"],
            "hometown": c["hometown"],
            "hometown_wiki": c["hometown_wiki"],
            "outcome": c["outcome"],
            "final_rank": c["final_rank"],
            "is_winner": c["final_rank"] == 1,
            "original_seasons": c["original_seasons"] or None,
            "original_placements": c["original_placements"] or None,
            "extra": json.dumps(c["extra"], ensure_ascii=False) if c["extra"] else None,
        })
    for sid, row in season_rows.items():
        winners = [a["queen_id"] for a in appearances if a["season_id"] == sid and a["is_winner"]]
        row["winner_queen_id"] = winners[0] if len(winners) == 1 else None

    # ---- results (+ critiques from the summaries)
    critiques = {(c["season_id"], c["episode"], c["cast_key"]): c["critique"]
                 for d in parsed.values() for c in d.critiques}
    results = []
    conflicts, conflicts_reviewed = [], []
    answered = load_review_answers()
    for d in parsed.values():
        for r in d.results:
            crit = critiques.get((r["season_id"], r["episode"], r["cast_key"]))
            placement = r["outcome"]
            if r["outcome"] == "safe" and crit == "positive":
                placement = "high"
            elif r["outcome"] == "safe" and crit == "negative":
                placement = "low"
            elif crit and (
                (crit == "positive" and r["outcome"] in ("low", "bottom", "eliminated"))
                or (crit == "negative" and r["outcome"] in ("win", "high"))
            ):
                text = f"{r['season_id']} e{r['episode']} {r['cast_key']}: {r['code']} but {crit} critique"
                # reviewed in the review app: "code" or "both" keep the code (the critique is
                # true too, e.g. AS5's "not top = bottom"); "critique" lets the critique decide
                a = answered.get(f"conflict:{r['season_id']}:{r['episode']}:{norm_name(r['cast_key'])}")
                if a and a["value"] in ("code", "both", "critique"):
                    conflicts_reviewed.append(f"{text} (reviewed: {a['value']})")
                    if a["value"] == "critique":
                        placement = "high" if crit == "positive" else "low"
                else:
                    conflicts.append(text)
            # local names for Miss Congeniality (voted by the other queens): "MC" (us-16,
            # ph-sr-01, The Switch's "Mejor Compañera"), Germany's "Miss Darling", Italy's
            # "Miss Drag Simpatia", Global All Stars' "Miss Global Peacemaker". The code
            # column keeps the original.
            if r["award"] in MISS_C_NAMES:
                r["award"] = "Miss C"
            results.append({
                "season_id": r["season_id"],
                "episode": r["episode"],
                "stage": r["stage"],
                "queen_id": qid(r["season_id"], r["cast_key"]),
                "code": r["code"],
                "code_description": r["code_description"],
                "outcome": r["outcome"],
                "critique": crit,
                "placement": placement,
                "won_challenge": r["won_challenge"],
                "in_bottom": r["in_bottom"],
                "award": r["award"],
            })

    # ---- episodes, with a few facts pivoted into columns
    first_fact: dict[tuple, str] = {}
    for d in parsed.values():
        for f in d.facts:
            first_fact.setdefault((f["season_id"], f["episode"], f["key"]), f["value"])
    episodes = []
    for d in parsed.values():
        for e in d.episodes:
            k = (e["season_id"], e["episode"])
            main = first_fact.get((*k, "main_challenge"))
            episodes.append({
                **{x: e.get(x) for x in ("season_id", "episode", "episode_overall", "title", "air_date",
                                         "air_date_text", "viewers", "viewers_unit", "summary")},
                "main_challenge": main,
                "challenge_type": challenge_type(main),
                "mini_challenge": first_fact.get((*k, "mini_challenge")),
                "runway_theme": first_fact.get((*k, "runway_theme")),
            })

    # ---- lip syncs
    lipsyncs = [
        {**{k: v for k, v in l.items() if k != "other"},
         "other": json.dumps(l["other"], ensure_ascii=False) if l["other"] else None}
        for d in parsed.values() for l in d.lipsyncs
    ]
    season_of_lipsync = {l["lipsync_id"]: l["season_id"] for l in lipsyncs}
    # Lip sync assassins and hosts are not in that season's cast: link them by name.
    by_name: dict[str, set[str]] = {}
    for q in queens:
        for n in q["names"]:
            by_name.setdefault(norm_name(n), set()).add(q["queen_id"])
    participants = []
    for d in parsed.values():
        for p in d.lipsync_participants:
            participants.append({
                "lipsync_id": p["lipsync_id"],
                "queen_id": qid(season_of_lipsync[p["lipsync_id"]], p["cast_key"])
                or _unique(by_name.get(norm_name(p["name"]))),
                "name": p["name"],
                "team": p.get("team"),
                "role": p["role"],
                "result": p["result"],
                "eliminated": p["eliminated"],
            })

    # ---- Wikidata
    # Items come from the Wikipedia articles we already link to (their pageprops), checked
    # for kind: a song without an article redirects to its album or artist, whose item must
    # not become the song's. Queens without an English article are matched by name to the
    # items Wikidata lists as participants in her season. See dragrace/wikidata.py.
    judges = [x for d in parsed.values() for x in d.judges]
    fr_page = {k: v.get("page", v["name"]) for k, v in franchises.items()}
    def links(sid):
        lk = parsed[sid].infobox.get("_links", {})
        return lk.get("Original network") or lk.get("Network") or []
    net_links = {sid: links(sid) for sid in season_rows}
    wanted = (set(fr_page.values()) | {r["wiki_page"] for r in season_rows.values()}
              | {j["wiki_title"] for j in judges if j.get("wiki_title")}
              | {l["song_wiki"] for l in lipsyncs if l.get("song_wiki")}
              | {t for l in lipsyncs for t in (l.get("artist_wikis") or [])}
              | {a["hometown_wiki"] for a in appearances if a.get("hometown_wiki")}
              | {t for v in net_links.values() for t in v})
    page_meta = resolve_titles(wanted, offline=offline)
    meta = lambda t: page_meta.get(t) or {}
    item = lambda t: None if not t or meta(t).get("disambiguation") else meta(t).get("qid")
    kind_of = wikidata.kinds({item(t) for t in wanted} - {None}, offline=offline)
    def typed(t, kind):
        # the item must be of the right kind; an item with no kind recorded is trusted only
        # when the link went straight to its article (no redirect)
        q = item(t)
        k = kind_of.get(q, []) if q else []
        ok = kind in k or ("unclassified" in k and meta(t).get("canonical") == t)
        return q if ok else None

    # franchises and seasons: a season without an article of its own redirects to the
    # franchise's; it gets no item, unless the franchise has only that one season
    fr_canonical = {k: meta(t).get("canonical") for k, t in fr_page.items()}
    n_in = Counter(r["franchise_id"] for r in season_rows.values())
    for sid, r in season_rows.items():
        m = meta(r["wiki_page"])
        own = m.get("canonical") and m.get("canonical") != fr_canonical.get(r["franchise_id"])
        r["wikidata_qid"] = m.get("qid") if own or n_in[r["franchise_id"]] == 1 else None
        r["network_wikis"] = net_links[sid] or None
        r["network_qids"] = [typed(t, "broadcaster") for t in net_links[sid]] or None
    franchise_rows = [{"franchise_id": k, **{a: b for a, b in v.items() if a != "page"}, "wiki_page": fr_page[k],
                       "wikidata_qid": meta(fr_page[k]).get("qid"),
                       "country_qids": [wikidata.COUNTRIES[c] for c in (v.get("country") or "").split("/")
                                        if c in wikidata.COUNTRIES] or None}
                      for k, v in franchises.items()]
    for j in judges:
        j["wikidata_qid"] = typed(j.get("wiki_title"), "performer")
    for l in lipsyncs:
        artists = [typed(t, "performer") for t in (l.get("artist_wikis") or [])]
        song = typed(l.get("song_wiki"), "musical_work")
        l["song_qid"] = song if song not in artists else None
        l["artist_qids"] = artists or None
    for a in appearances:
        a["hometown_qid"] = typed(a.get("hometown_wiki"), "place")

    # Wikipedia links a name only at its first mention on a page: reuse a link made for the
    # exact same judge, song (with its artist) or artist elsewhere, if there is just one
    def one_each(pairs):
        seen: dict[str, set[str]] = {}
        for k, v in pairs:
            if k and v:
                seen.setdefault(k, set()).add(v)
        return {k: next(iter(v)) for k, v in seen.items() if len(v) == 1}
    judge_item = one_each((norm_name(j["name"]), j["wikidata_qid"]) for j in judges)
    for j in judges:
        if not j["wikidata_qid"]:
            j["wikidata_qid"] = judge_item.get(norm_name(j["name"]))
    song_key = lambda l: f"{norm_name(l.get('song') or '')}|{norm_name(l.get('artist') or '')}"
    song_item = one_each((song_key(l), l["song_qid"]) for l in lipsyncs)
    artist_item = one_each((norm_name(l.get("artist") or ""), (l["artist_qids"] or [None])[0])
                           for l in lipsyncs if l.get("artist_qids") and len(l["artist_qids"]) == 1)
    for l in lipsyncs:
        if not l["song_qid"] and l.get("song"):
            l["song_qid"] = song_item.get(song_key(l))
        if not any(l["artist_qids"] or []) and l.get("artist"):
            hit = artist_item.get(norm_name(l["artist"]))
            l["artist_qids"] = [hit] if hit else l["artist_qids"]

    # answers from the review app: an item chosen for a judge, song or artist with none
    picked = lambda key: (lambda a: a["value"] if a and wikidata.QID.match(a["value"]) else None)(answered.get(key))
    for j in judges:
        if not j["wikidata_qid"]:
            j["wikidata_qid"] = picked(f"judge:{norm_name(j['name'])}")
    for l in lipsyncs:
        if not l["song_qid"] and l.get("song"):
            l["song_qid"] = picked(f"song:{song_key(l)}")
        if not any(l["artist_qids"] or []) and l.get("artist") and (hit := picked(f"artist:{norm_name(l['artist'])}")):
            l["artist_qids"] = [hit]

    # queens: from her article; else the one participant item of her season with her name
    for q in queens:
        q["wikidata_source"] = "wikipedia" if q.get("wikidata_qid") else None
    parts = wikidata.participants({sid: r["wikidata_qid"] for sid, r in season_rows.items() if r["wikidata_qid"]},
                                  offline=offline)
    taken = {q["wikidata_qid"] for q in queens if q.get("wikidata_qid")}
    by_id = {q["queen_id"]: q for q in queens}
    found: dict[str, set[str]] = {}
    for a in appearances:
        q = by_id.get(a["queen_id"])
        if q is None or q.get("wikidata_qid"):
            continue
        names = {norm_name(q["name"]), norm_name(a["name_as_billed"] or "")} - {""}
        hits = {p["qid"] for p in parts.get(a["season_id"], []) if norm_name(p["label"]) in names}
        if len(hits) == 1:
            found.setdefault(q["queen_id"], set()).update(hits)
        elif len(hits) > 1:
            found.setdefault(q["queen_id"], set()).update({"?"})
    reviewed = (load_wikidata_overrides() or {}).get("queens", {})
    matched_twice = Counter(next(iter(v)) for v in found.values() if len(v) == 1)
    wikidata_unmatched = []
    for qid_, hits in found.items():
        h = next(iter(hits))
        if len(hits) == 1 and h != "?" and h not in taken and matched_twice[h] == 1:
            by_id[qid_]["wikidata_qid"], by_id[qid_]["wikidata_source"] = h, "wikidata_season"
        else:
            wikidata_unmatched.append(f"{qid_}: {sorted(hits)}")
    for qid_, item_ in reviewed.items():
        if answered.get(f"queen_link:{qid_}", {}).get("value") == "none":
            continue   # rejected in the review app
        if qid_ in by_id and not by_id[qid_].get("wikidata_qid"):
            by_id[qid_]["wikidata_qid"], by_id[qid_]["wikidata_source"] = item_, "reviewed"
    # two items for one queen: the one chosen in the review app
    for key, a in answered.items():
        if key.startswith("duplicate:") and wikidata.QID.match(a["value"]) and key[10:] in by_id:
            by_id[key[10:]]["wikidata_qid"], by_id[key[10:]]["wikidata_source"] = a["value"], "reviewed"

    # her picture on Wikimedia Commons (Wikidata P18), with the credit its licence asks for
    pics = wikidata.images({q["wikidata_qid"] for q in queens if q.get("wikidata_qid")}, offline=offline)
    # ... or, for a queen without one, the file chosen in the review app (kind queen_photo)
    chosen = {k.split(":", 1)[1]: a["value"] for k, a in answered.items()
              if k.startswith("queen_photo:") and a["value"] not in ("skip", "none")}
    picked_files = wikidata.files(set(chosen.values()), offline=offline)
    def image_row(q):
        if (p := pics.get(q.get("wikidata_qid"))):
            src = "wikidata"
        elif (p := picked_files.get(chosen.get(q["queen_id"]))):
            src = "reviewed"
        else:
            return None
        return {"queen_id": q["queen_id"], "wikidata_qid": q.get("wikidata_qid"), "image_file": p["file"],
                "thumb_url": p["thumb"], "file_page_url": p["page"], "author": p["author"],
                "license": p["license"], "license_url": p["license_url"], "source": src}
    queen_images = [row for q in sorted(queens, key=lambda q: q["queen_id"]) if (row := image_row(q))]

    # Miss Congeniality from the review app, where the progress table doesn't show it:
    # set on the queen's last row in the season. A tie is "id1,id2,id3".
    missc_from_answer = set()
    for key, a in answered.items():
        sid = key.split(":", 1)[1] if key.startswith("miss_congeniality:") else None
        if not sid or a["value"] in ("skip", "none", "not_recorded"):
            continue
        if any(x["season_id"] == sid and x["award"] == "Miss C" for x in results):
            continue
        for queen in a["value"].split(","):
            rows = [x for x in results if x["season_id"] == sid and x["queen_id"] == queen]
            if not rows:
                print(f"[WARN] review answer {key}: {queen} has no results in {sid}")
                continue
            last = max(rows, key=lambda x: (x["episode"], x["stage"] or 0))
            if last["award"]:
                print(f"[WARN] review answer {key}: {queen}'s last row already has award {last['award']}")
                continue
            last["award"] = "Miss C"
            missc_from_answer.add(sid)

    # notes shown with a field on the site (errata.yml "notes"): Miss Congeniality off the show
    notes = (yaml.safe_load(Path("errata.yml").read_text()) or {}).get("notes") or [] if Path("errata.yml").exists() else []
    for row in season_rows.values():
        row["miss_congeniality_note"] = None
    for n in notes:
        if n["field"] == "miss_congeniality" and n["season_id"] in season_rows:
            season_rows[n["season_id"]]["miss_congeniality_note"] = n["note"]
    for sid in sorted(missc_from_answer - {n["season_id"] for n in notes if n["field"] == "miss_congeniality"}):
        print(f"[WARN] {sid}: Miss Congeniality from the review app but no note in errata.yml")

    tables = {
        "franchises": franchise_rows,
        "seasons": [{k: v for k, v in r.items() if k not in ("order", "sort_key")} for r in season_rows.values()],
        "queens": queens,
        "queen_images": queen_images,
        "appearances": appearances,
        "episodes": episodes,
        "results": results,
        "placement_codes": [x for d in parsed.values() for x in d.legend],
        "lipsyncs": lipsyncs,
        "lipsync_participants": participants,
        "judges": judges,
        "episode_facts": [x for d in parsed.values() for x in d.facts],
    }

    report = {
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "rows": {k: len(v) for k, v in tables.items()},
        "outcomes": dict(Counter(r["outcome"] for r in results).most_common()),
        "placements": dict(Counter(r["placement"] for r in results).most_common()),
        "unmapped_codes": dict(Counter(f"{r['season_id']}: {r['code']}" for r in results
                                       if r["outcome"] == "other").most_common()),
        "critique_conflicts": conflicts,
        "critique_conflicts_reviewed": conflicts_reviewed,
        "wikidata_queens_unmatched": wikidata_unmatched,
        "queen_image_licenses": dict(Counter(r["license"] for r in queen_images).most_common()),
        "errata_applied": errata_applied,
        "unresolved_original_seasons": unresolved_originals,
        "unresolved_lipsync_names": sorted({f"{season_of_lipsync[p['lipsync_id']]}: {p['name']}"
                                            for p in participants if p["queen_id"] is None}),
        "season_warnings": {sid: d.warnings for sid, d in parsed.items() if d.warnings},
    }
    write(tables, report, out_dir)
    return report


FRANCHISE_WORDS = [
    (r"all stars", "{base}-as"), (r"\buk\b|united kingdom", "uk"), (r"canada", "ca"),
    (r"down under|australia|new zealand", "du"), (r"philippines", "ph"), (r"thailand", "th"),
    (r"holland|netherlands", "nl"), (r"españa|espana|spain", "es"), (r"italia|italy", "it"),
    (r"france", "fr"), (r"belgique|belgium", "be"), (r"méxico|mexico", "mx"), (r"brasil|brazil", "br"),
    (r"sverige|sweden", "se"), (r"germany", "de"), (r"switch|chile", "cl"), (r"\bus\b|rupaul's drag race season", "us"),
]


def resolve_season_text(text: str, season_id: str, registry: dict) -> str | None:
    """'Season 2', 'UK Series 3', 'All Stars 2', 'Philippines season 1' -> a season_id."""
    m = re.search(r"(\d+)\s*$", text.strip())
    if not m:
        return None
    franchise = next(s["franchise_id"] for s in registry["seasons"] if s["season_id"] == season_id)
    base = franchise.split("-")[0] if franchise.endswith("-as") else "us"
    low = text.lower()
    target = next((f.format(base=base) for pat, f in FRANCHISE_WORDS if re.search(pat, low)), base)
    sid = f"{target}-{int(m.group(1)):02d}"
    return sid if any(s["season_id"] == sid for s in registry["seasons"]) else None


def apply_errata(parsed: dict[str, SeasonData], path: Path = Path("errata.yml")) -> list[str]:
    """Apply the `fix` entries of errata.yml to parsed seasons; return what was applied."""
    if not path.exists():
        return []
    applied = []
    for e in (yaml.safe_load(path.read_text()) or {}).get("fix") or []:
        d = parsed.get(e["season_id"])
        if d is None:
            continue
        rows = getattr(d, e["table"])
        hits = [r for r in rows if all(r.get(k) == v for k, v in e["where"].items())]
        if len(hits) != 1:
            raise ValueError(f"errata {e['season_id']} {e['table']} {e['where']}: matched {len(hits)} rows, expected 1")
        row = hits[0]
        old_id = row.get("lipsync_id")
        row.update(e["set"])
        if e["table"] == "lipsyncs" and "episode" in e["set"]:
            row["lipsync_id"] = f"{d.season_id}-e{row['episode']:02d}-{row['seq']:02d}"
            for p in d.lipsync_participants:
                if p["lipsync_id"] == old_id:
                    p["lipsync_id"] = row["lipsync_id"]
        applied.append(f"{e['season_id']} {e['table']} {e['where']} -> {e['set']}")
    return applied


def _int(text: str | None) -> int | None:
    m = re.match(r"\s*(\d+)", text or "")
    return int(m.group(1)) if m else None


def _unique(ids: set[str] | None) -> str | None:
    return next(iter(ids)) if ids and len(ids) == 1 else None


def write(tables: dict[str, list[dict]], report: dict, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "csv").mkdir(exist_ok=True)
    (out_dir / "parquet").mkdir(exist_ok=True)
    db_path = out_dir / "dragrace.duckdb"
    db_path.unlink(missing_ok=True)
    con = duckdb.connect(str(db_path))
    for name in TABLES:
        df = pd.DataFrame(tables[name])
        df.to_parquet(out_dir / "parquet" / f"{name}.parquet", index=False)
        # CSV has no lists: write list cells as JSON arrays (not Python's repr), so any tool can read them
        lists = [c for c in df.columns if df[c].map(lambda v: isinstance(v, list)).any()]
        flat = df.assign(**{c: df[c].map(lambda v: json.dumps(v, ensure_ascii=False) if isinstance(v, list) else v)
                           for c in lists})
        flat.to_csv(out_dir / "csv" / f"{name}.csv", index=False)
        con.register("_df", df)
        con.execute(f"CREATE TABLE {name} AS SELECT * FROM _df")
        con.unregister("_df")
    con.execute((Path(__file__).parent / "views.sql").read_text())
    con.close()
    (out_dir / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
