"""Wikidata links beyond what a Wikipedia article gives directly.

- kinds(): which kinds of thing a Wikidata item is (person, musical work, place, ...), so a
  Wikipedia link that redirects somewhere else (a song without an article redirects to its
  album or artist) does not give a song the album's item.
- participants(): who Wikidata says took part in each season (P1344 "participant in"), to
  link queens who have no English Wikipedia article.
- COUNTRIES: franchise country codes -> Wikidata items.

Every query is cached in cache/ (like the pages, re-asked after 7 days); offline builds
use the cache only.
"""

from __future__ import annotations

import json
import re
import time
from datetime import datetime, timedelta
from pathlib import Path

import requests

from .fetch import DEFAULT_USER_AGENT, load_settings

SPARQL = "https://query.wikidata.org/sparql"
QID = re.compile(r"^Q\d+$")
KINDS_CACHE = Path("cache/wikidata_kinds.json")
PARTICIPANTS_CACHE = Path("cache/wikidata_participants.json")
MAX_AGE = timedelta(days=7)

# ISO 3166-1 alpha-2 (as in seasons.yml) -> Wikidata item; "AU/NZ" is both, "INT" none.
# Checked against Wikidata's P297 (ISO code) on 2026-12-10.
COUNTRIES = {
    "US": "Q30", "GB": "Q145", "CA": "Q16", "AU": "Q408", "NZ": "Q664", "TH": "Q869",
    "NL": "Q55", "ES": "Q29", "IT": "Q38", "FR": "Q142", "BE": "Q31", "PH": "Q928",
    "MX": "Q96", "BR": "Q155", "SE": "Q34", "DE": "Q183", "CL": "Q298",
}

# kind -> the classes an item must be an instance of (directly or through subclasses)
KINDS = {
    "person": ["Q5"],                                        # human
    "performer": ["Q5", "Q2088357", "Q215380", "Q15649510"],  # human, musical ensemble, band, group of humans
    "musical_work": ["Q2188189", "Q105543609", "Q134556", "Q7366"],  # musical work, composition, single, song
    "place": ["Q2221906", "Q27096213", "Q486972", "Q56061"],  # geographic location/entity, settlement, admin. territory
    # broadcaster, TV station, TV channel, TV network, (video) streaming service, SVOD,
    # online video platform, OTT service, business (Kantana Group, a production company)
    "broadcaster": ["Q15265344", "Q1616075", "Q2001305", "Q1254874", "Q59152282", "Q63241860",
                    "Q16294865", "Q559856", "Q829548", "Q4830453"],
}


def _session():
    s = requests.Session()
    settings = load_settings()
    app, email = settings.get("APP_NAME"), settings.get("EMAIL")
    s.headers.update({"User-Agent": f"{app} ({email})" if app and email else DEFAULT_USER_AGENT,
                      "Accept": "application/sparql-results+json"})
    return s


def _sparql(session, query: str) -> list[dict]:
    for attempt in range(3):
        r = session.post(SPARQL, data={"query": query}, timeout=120)
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(10 * (attempt + 1))
            continue
        r.raise_for_status()
        return r.json()["results"]["bindings"]
    r.raise_for_status()
    return []


def _load(path: Path) -> dict:
    return json.loads(path.read_text()) if path.exists() else {}


def _fresh(path: Path) -> bool:
    return path.exists() and datetime.now() - datetime.fromtimestamp(path.stat().st_mtime) < MAX_AGE


def kinds(qids: set[str], offline: bool = False, cache_file: Path = KINDS_CACHE) -> dict[str, list[str]]:
    """qid -> the KINDS it belongs to, or ["unclassified"] for an item with no "instance of"
    at all (build.py accepts those only for links that are not redirects). Asked once per
    item (kinds don't change often)."""
    cache = _load(cache_file)
    todo = sorted(q for q in qids if q and q not in cache)
    if todo and not offline:
        s = _session()
        for i in range(0, len(todo), 200):
            batch = todo[i:i + 200]
            found = {q: set() for q in batch}
            vals = " ".join(f"wd:{q}" for q in batch)
            for kind, classes in KINDS.items():
                cls = " ".join(f"wd:{c}" for c in classes)
                rows = _sparql(s, f"SELECT DISTINCT ?item WHERE {{ VALUES ?item {{ {vals} }} VALUES ?c {{ {cls} }} "
                                  f"?item wdt:P31/wdt:P279* ?c }}")
                for r in rows:
                    found[r["item"]["value"].rsplit("/", 1)[1]].add(kind)
                time.sleep(1)
            rows = _sparql(s, f"SELECT ?item WHERE {{ VALUES ?item {{ {vals} }} FILTER NOT EXISTS {{ ?item wdt:P31 ?x }} }}")
            for r in rows:
                found[r["item"]["value"].rsplit("/", 1)[1]].add("unclassified")
            cache.update({q: sorted(k) for q, k in found.items()})
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(cache, indent=1, sort_keys=True))
    return cache


def participants(season_qids: dict[str, str], offline: bool = False,
                 cache_file: Path = PARTICIPANTS_CACHE) -> dict[str, list[dict]]:
    """season_id -> [{qid, label}] for every item that is "participant in" the season's item.
    Re-asked when older than a week, or when a season is new to the cache."""
    cache = _load(cache_file)
    stale = not _fresh(cache_file) or set(season_qids) - set(cache)
    if stale and not offline and season_qids:
        s = _session()
        by_qid = {q: sid for sid, q in season_qids.items() if q}
        vals = " ".join(f"wd:{q}" for q in by_qid)
        rows = _sparql(s, f"""SELECT DISTINCT ?season ?item ?itemLabel WHERE {{ VALUES ?season {{ {vals} }}
            ?item p:P1344/ps:P1344 ?season .
            SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en,mul,es,fr,it,nl,pt,de,sv,th,tl". }} }}""")
        cache = {sid: [] for sid in season_qids}
        for r in rows:
            sid = by_qid[r["season"]["value"].rsplit("/", 1)[1]]
            cache[sid].append({"qid": r["item"]["value"].rsplit("/", 1)[1], "label": r["itemLabel"]["value"]})
        for v in cache.values():
            v.sort(key=lambda x: (x["label"], x["qid"]))
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(cache, indent=1, ensure_ascii=False, sort_keys=True))
    return cache
