"""Give every queen one id across all seasons and franchises.

1. A queen whose name links to a Wikipedia article is identified by that article, after
   following redirects (so "Trinity Taylor" -> "Trinity the Tuck" is one queen). Her
   Wikidata QID is recorded too.
2. A queen in an All Stars or versus season without an article is matched by name to her
   appearances in the seasons the contestants table lists as her original season(s).
3. Any other queen without an article is identified by name within her franchise's
   country, so returnees within one franchise connect, while namesakes in different
   countries stay apart.
4. `aliases.yml` overrides any of this: map "season_id: billed name" to a queen_id.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import requests
from slugify import slugify

from .fetch import DEFAULT_USER_AGENT, load_settings
from .names import norm_name

TITLE_CACHE = Path("cache/wiki_titles.json")


def resolve_titles(titles: set[str], cache_file: Path = TITLE_CACHE, offline: bool = False) -> dict[str, dict]:
    """title -> {"canonical": str, "qid": str|None, "disambiguation": bool}, cached on disk."""
    cache: dict[str, dict] = json.loads(cache_file.read_text()) if cache_file.exists() else {}
    todo = sorted(t for t in titles if t not in cache)
    if todo and not offline:
        settings = load_settings()
        app, email = settings.get("APP_NAME"), settings.get("EMAIL")
        headers = {"User-Agent": f"{app} ({email})" if app and email else DEFAULT_USER_AGENT}
        for i in range(0, len(todo), 50):
            batch = todo[i : i + 50]
            resp = requests.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query", "titles": "|".join(batch), "redirects": 1, "format": "json",
                    "prop": "pageprops", "ppprop": "wikibase_item|disambiguation", "formatversion": 2,
                },
                headers=headers,
                timeout=30,
            )
            resp.raise_for_status()
            q = resp.json()["query"]
            hop = {n["from"]: n["to"] for n in q.get("normalized", [])}
            hop.update({r["from"]: r["to"] for r in q.get("redirects", [])})
            pages = {p["title"]: p for p in q.get("pages", [])}
            for t in batch:
                target = t
                for _ in range(3):
                    target = hop.get(target, target)
                p = pages.get(target, {})
                props = p.get("pageprops", {})
                cache[t] = {
                    "canonical": target if not p.get("missing") else None,
                    "qid": props.get("wikibase_item"),
                    "disambiguation": "disambiguation" in props,
                }
            time.sleep(0.2)
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(cache, indent=1, ensure_ascii=False, sort_keys=True))
    return cache


def _base_slug(title: str) -> str:
    return slugify(re.sub(r"\s*\(.*\)$", "", title))


def assign_queen_ids(
    cast: list[dict],
    seasons: dict[str, dict],
    franchises: dict[str, dict],
    titles: dict[str, dict],
    aliases: dict[str, str],
) -> tuple[dict[tuple[str, str], str], list[dict]]:
    """Return ((season_id, cast_key) -> queen_id, queens table rows)."""
    ids: dict[tuple[str, str], str] = {}
    info: dict[str, dict] = {}

    def country(season_id: str) -> str:
        return franchises[seasons[season_id]["franchise_id"]]["country"]

    # 1. linked articles. Not a queen's own article: show pages, disambiguation pages, and
    #    articles shared by several queens of one season (e.g. a duo such as Sugar and Spice).
    shared: dict[tuple[str, str], int] = {}
    for c in cast:
        meta = titles.get(c.get("wiki_title") or "")
        if meta and meta["canonical"]:
            shared[(c["season_id"], meta["canonical"])] = shared.get((c["season_id"], meta["canonical"]), 0) + 1
    canon_slugs: dict[str, set[str]] = {}
    for c in cast:
        t = c.get("wiki_title")
        meta = titles.get(t) if t else None
        if (meta and meta["canonical"] and not meta["disambiguation"] and "Drag Race" not in meta["canonical"]
                and shared[(c["season_id"], meta["canonical"])] == 1):
            c["_canonical"], c["_qid"] = meta["canonical"], meta["qid"]
            canon_slugs.setdefault(_base_slug(meta["canonical"]), set()).add(meta["canonical"])
        else:
            c["_canonical"], c["_qid"] = None, None
    for c in cast:
        if c["_canonical"]:
            base = _base_slug(c["_canonical"])
            qid = base if len(canon_slugs[base]) == 1 else slugify(c["_canonical"])
            ids[(c["season_id"], c["cast_key"])] = qid
            info.setdefault(qid, {"wiki_title": c["_canonical"], "wikidata_qid": c["_qid"]})

    # 2. returning-format seasons: match by name in the listed original seasons
    by_season_name: dict[tuple[str, str], str] = {}

    def index():
        for c in cast:
            k = (c["season_id"], c["cast_key"])
            if k in ids:
                for n in c["_names"]:
                    by_season_name[(c["season_id"], norm_name(n))] = ids[k]
                # a linked returnee also identifies her unlinked appearance in her original season
                for s in c.get("original_seasons") or []:
                    if s in seasons:
                        by_season_name.setdefault((s, norm_name(c["name"])), ids[k])

    index()
    # 3. unlinked main-season queens, scoped by country
    for c in sorted(cast, key=lambda c: seasons[c["season_id"]]["sort_key"]):
        k = (c["season_id"], c["cast_key"])
        if k in ids:
            continue
        hit = by_season_name.get((c["season_id"], norm_name(c["name"])))
        for s in c.get("original_seasons") or []:
            if s in seasons:
                hit = hit or by_season_name.get((s, norm_name(c["name"])))
        ids[k] = hit or f"{slugify(c['name'])}--{slugify(country(c['season_id']))}"
        info.setdefault(ids[k], {"wiki_title": None, "wikidata_qid": None})
        for n in c["_names"]:
            by_season_name[(c["season_id"], norm_name(n))] = ids[k]

    # 4. manual overrides
    for c in cast:
        alias = aliases.get(f"{c['season_id']}: {c['cast_key']}")
        if alias:
            ids[(c["season_id"], c["cast_key"])] = alias
            info.setdefault(alias, {"wiki_title": None, "wikidata_qid": None})

    # Unlinked ids carry a "--country" suffix only to keep namesakes apart; drop it when unambiguous.
    bare: dict[str, set[str]] = {}
    for qid in set(ids.values()):
        bare.setdefault(qid.split("--")[0], set()).add(qid)
    rename = {q: q.split("--")[0] for b, qs in bare.items() if len(qs) == 1 for q in qs}
    ids = {k: rename.get(v, v) for k, v in ids.items()}
    info = {rename.get(k, k): v for k, v in info.items()}

    # queens table: name = most recently billed name
    latest: dict[str, str] = {}
    names: dict[str, set[str]] = {}
    for c in sorted(cast, key=lambda c: seasons[c["season_id"]]["sort_key"]):
        qid = ids[(c["season_id"], c["cast_key"])]
        latest[qid] = c["name"]
        names.setdefault(qid, set()).add(c["name"])
    queens = [
        {
            "queen_id": qid,
            "name": latest[qid],
            "names": sorted(names[qid]),
            "wiki_title": info.get(qid, {}).get("wiki_title"),
            "wikidata_qid": info.get(qid, {}).get("wikidata_qid"),
        }
        for qid in sorted(latest)
    ]
    return ids, queens
