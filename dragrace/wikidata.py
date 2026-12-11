"""Wikidata links beyond what a Wikipedia article gives directly.

- kinds(): which kinds of thing a Wikidata item is (person, musical work, place, ...), so a
  Wikipedia link that redirects somewhere else (a song without an article redirects to its
  album or artist) does not give a song the album's item.
- participants(): who Wikidata says took part in each season (P1344 "participant in"), to
  link queens who have no English Wikipedia article.
- images(): each queen's picture (P18) on Wikimedia Commons, with a thumbnail, its author
  and its licence, so the site can show it with the credit the licence asks for.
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
IMAGES_CACHE = Path("cache/wikidata_images.json")
FILES_CACHE = Path("cache/commons_files.json")
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
THUMB_WIDTH = 240   # px; shown at up to 96 px, so sharp on 2x screens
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


def _plain(html: str | None) -> str | None:
    """Commons' extmetadata fields are HTML; the text, with whitespace tidied."""
    if not html:
        return None
    text = re.sub(r"<[^>]+>", "", html)
    text = re.sub(r"\s+", " ", text.replace("&amp;", "&").replace("&nbsp;", " ").replace("&quot;", '"').replace("&#039;", "'")).strip()
    return text or None


def images(qids: set[str], offline: bool = False, cache_file: Path = IMAGES_CACHE) -> dict[str, dict]:
    """QID -> {file, thumb, page, author, license, license_url} for items with a picture
    (P18; the first, by file name, when there are several). Re-asked when older than a week
    or when an item is new to the cache; items without a picture are cached as null."""
    cache = _load(cache_file)
    qids = {q for q in qids if q and QID.match(q)}
    stale = not _fresh(cache_file) or qids - set(cache)
    clean = lambda v: {**v, "thumb": (v.get("thumb") or "").split("?")[0] or None}   # no tracking parameters
    if not (stale and not offline and qids):
        return {q: clean(v) for q, v in cache.items() if v and q in qids}
    s = _session()
    rows = _sparql(s, "SELECT ?item ?img WHERE { VALUES ?item { %s } ?item wdt:P18 ?img }" % " ".join(f"wd:{q}" for q in sorted(qids)))
    files: dict[str, str] = {}
    for r in sorted(rows, key=lambda r: r["img"]["value"]):
        q = r["item"]["value"].rsplit("/", 1)[1]
        files.setdefault(q, requests.utils.unquote(r["img"]["value"].rsplit("/", 1)[1]))
    meta = commons_meta(s, set(files.values()))
    cache = {q: meta.get(files.get(q)) for q in sorted(qids)}
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(json.dumps(cache, indent=1, ensure_ascii=False, sort_keys=True))
    return {q: clean(v) for q, v in cache.items() if v}


def commons_meta(session, names: set[str], _from_original: bool = False) -> dict[str, dict]:
    """File name (without "File:") -> {file, thumb, page, author, license, license_url}, from
    the Commons API, 50 files a request."""
    meta: dict[str, dict] = {}
    names_ = sorted(names)
    for i in range(0, len(names_), 50):
        for attempt in range(3):
            r = session.get(COMMONS_API, params={"action": "query", "format": "json", "formatversion": 2, "prop": "imageinfo",
                                                 "iiprop": "url|extmetadata|user", "iiurlwidth": THUMB_WIDTH,
                                                 "iiextmetadatafilter": "Artist|LicenseShortName|LicenseUrl|Credit",
                                                 "titles": "|".join(f"File:{n}" for n in names_[i:i + 50])},
                            headers={"Accept": "application/json"}, timeout=60)
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(10 * (attempt + 1))
                continue
            r.raise_for_status()
            break
        data = r.json()["query"]
        norm = {n["to"]: n["from"] for n in data.get("normalized", [])}
        for page in data.get("pages", []):
            info = (page.get("imageinfo") or [None])[0]
            if not info:
                continue
            em = info.get("extmetadata", {})
            name = norm.get(page["title"], page["title"]).split(":", 1)[1]
            meta[name] = {"file": name, "thumb": (info.get("thumburl") or info.get("url") or "").split("?")[0] or None,
                          "page": info.get("descriptionurl"),
                          "author": _plain((em.get("Artist") or {}).get("value")) or _plain((em.get("Credit") or {}).get("value")),
                          "license": _plain((em.get("LicenseShortName") or {}).get("value")),
                          "license_url": (em.get("LicenseUrl") or {}).get("value"),
                          "_user": info.get("user")}
    # a crop names no author of its own: take the original's ({{Extracted from|...}}),
    # else the uploader's
    orphans = [n for n, m in meta.items() if not m["author"]]
    if orphans and not _from_original:
        originals = {}
        for n in orphans:
            r = session.get(COMMONS_API, params={"action": "query", "format": "json", "formatversion": 2, "prop": "revisions",
                                                 "rvprop": "content", "rvslots": "main", "titles": f"File:{n}"},
                            headers={"Accept": "application/json"}, timeout=60)
            text = ((r.json()["query"]["pages"][0].get("revisions") or [{}])[0].get("slots", {}).get("main", {}).get("content", ""))
            m = re.search(r"\{\{\s*(?:Extracted from|Derived from|Cropped)\s*\|\s*(?:1=)?\s*(?:File:)?([^|}]+)", text, re.I)
            if m:
                originals[n] = m.group(1).strip()
        found = commons_meta(session, set(originals.values()), _from_original=True) if originals else {}
        for n in orphans:
            src = found.get(originals.get(n, ""), {})
            meta[n]["author"] = src.get("author") or (f"{meta[n]['_user']} (uploader)" if meta[n]["_user"] else None)
    for m in meta.values():
        m.pop("_user", None)
    return meta


def files(names: set[str], offline: bool = False, cache_file: Path = FILES_CACHE) -> dict[str, dict]:
    """Commons metadata for files chosen by hand (the review app's queen_photo answers),
    cached like images(): re-asked weekly or when a file is new to the cache."""
    cache = _load(cache_file)
    names = {n for n in names if n}
    if (not _fresh(cache_file) or names - set(cache)) and not offline and names:
        cache = {n: v for n, v in commons_meta(_session(), names).items()}
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(cache, indent=1, ensure_ascii=False, sort_keys=True))
    return {n: cache[n] for n in names if cache.get(n)}
