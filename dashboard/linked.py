"""Linked-data descriptions of the published data, written by dashboard/export.py.

- csv_metadata(): CSV on the Web (W3C CSVW) metadata for web/downloads/csv/: every
  column's datatype, each table's primary key, the foreign keys between tables, and URIs:
  each queen, season and franchise is identified by her page on the site
  (https://westerling.nu/the-werkroom/?tab=queens&queen=<queen_id>), and linked to her
  Wikidata item (owl:sameAs) where there is one. Keys are checked against the data first;
  one that does not hold is left out with a warning, never published wrong.
- dataset_jsonld(): a schema.org Dataset description (for Google Dataset Search and other
  catalogues), put into web/index.html between the dataset markers by inject_jsonld().
"""

from __future__ import annotations

import json
import re
from pathlib import Path

SITE = "https://westerling.nu/the-werkroom/"
REPO = "https://github.com/kallewesterling/the-werkroom"
TITLE = "The Werkroom: Drag Race in Data"
AUTHOR = {"@type": "Person", "name": "Kalle Westerling", "url": "https://westerling.nu/", "sameAs": "https://github.com/kallewesterling"}
LICENSE = "https://creativecommons.org/licenses/by-sa/4.0/"
WIKIDATA = "http://www.wikidata.org/entity/{%s}"
DOI = "10.5281/zenodo.25055050"  # Zenodo concept DOI: all versions, resolves to the latest

# the page that stands for each kind of thing (its URI)
ENTITY = {
    "queen_id": SITE + "?tab=queens&queen={queen_id}",
    "season_id": SITE + "?tab=seasons&season={season_id}",
    "franchise_id": SITE + "?tab=franchises&franchise={franchise_id}",
}
# what one row is about, if it is one of those things
ABOUT = {"queens": "queen_id", "seasons": "season_id", "franchises": "franchise_id"}

PRIMARY_KEYS = {
    "franchises": ["franchise_id"],
    "seasons": ["season_id"],
    "queens": ["queen_id"],
    "queen_images": ["queen_id"],
    "appearances": ["season_id", "queen_id"],
    "results": ["season_id", "episode", "queen_id", "stage"],
    "lipsyncs": ["lipsync_id"],
    "episodes": ["season_id", "episode"],
    "placement_codes": ["season_id", "code"],
}
# column(s) -> (table, column(s)); only declared where they hold (checked)
FOREIGN_KEYS = [
    (["franchise_id"], "franchises", ["franchise_id"]),
    (["season_id"], "seasons", ["season_id"]),
    (["queen_id"], "queens", ["queen_id"]),
    (["lipsync_id"], "lipsyncs", ["lipsync_id"]),
    (["winner_queen_id"], "queens", ["queen_id"]),
]

TYPES = {"BIGINT": "integer", "INTEGER": "integer", "DOUBLE": "double", "BOOLEAN": "boolean", "VARCHAR": "string"}
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _columns(con, table: str) -> list[tuple[str, str]]:
    return con.execute("SELECT column_name, data_type FROM information_schema.columns WHERE table_name = ? "
                       "ORDER BY ordinal_position", [table]).fetchall()


def _unique(con, table: str, cols: list[str]) -> bool:
    c = ", ".join(cols)
    nulls = " OR ".join(f"{x} IS NULL" for x in cols)
    return con.execute(f"SELECT (SELECT count(*) FROM {table} WHERE {nulls}) + "
                       f"(SELECT count(*) FROM (SELECT 1 FROM {table} GROUP BY {c} HAVING count(*) > 1))").fetchone()[0] == 0


def _references(con, table: str, cols: list[str], ref: str, ref_cols: list[str]) -> bool:
    on = " AND ".join(f"t.{a} = r.{b}" for a, b in zip(cols, ref_cols))
    notnull = " AND ".join(f"t.{a} IS NOT NULL" for a in cols)
    return con.execute(f"SELECT count(*) FROM {table} t WHERE {notnull} AND NOT EXISTS "
                       f"(SELECT 1 FROM {ref} r WHERE {on})").fetchone()[0] == 0


def _datatype(con, table: str, col: str, duck: str):
    if duck.endswith("[]"):
        return {"base": "string", "dc:description": "a list, written as a JSON array"}
    if duck == "VARCHAR" and col.endswith("_date"):
        vals = [v for (v,) in con.execute(f"SELECT DISTINCT {col} FROM {table} WHERE {col} IS NOT NULL").fetchall()]
        if vals and all(ISO_DATE.match(str(v)) for v in vals):
            return "date"
    if duck == "BOOLEAN":
        return {"base": "boolean", "format": "True|False"}
    return TYPES.get(duck, "string")


def csv_metadata(con, tables: dict[str, str], built_at: str, warn=print) -> dict:
    out = []
    for name, what in tables.items():
        cols = _columns(con, name)
        names = {c for c, _ in cols}
        columns = []
        for col, duck in cols:
            c = {"name": col, "titles": col, "datatype": _datatype(con, name, col, duck)}
            if col == "wikidata_qid" and name in ABOUT:
                # the row's own thing (queen, season, franchise) is the same as this item
                c["propertyUrl"] = "http://www.w3.org/2002/07/owl#sameAs"
                c["valueUrl"] = WIKIDATA % col
            elif col == "wikidata_qid" or (col.endswith("_qid") and not duck.endswith("[]")):
                # a thing the row mentions (a judge, a song, a hometown): link to its item
                c["valueUrl"] = WIKIDATA % col
            elif col.endswith("_qids"):
                c["dc:description"] = "Wikidata items (http://www.wikidata.org/entity/<id>), a JSON array; null where an item was not found or not of the right kind"
            elif col in ENTITY and ABOUT.get(name) != col:
                c["valueUrl"] = ENTITY[col]
            elif col == "winner_queen_id":
                c["valueUrl"] = ENTITY["queen_id"].replace("{queen_id}", "{winner_queen_id}")
            columns.append(c)
        schema = {"columns": columns}
        if name in ABOUT:
            schema["aboutUrl"] = ENTITY[ABOUT[name]]
        pk = PRIMARY_KEYS.get(name)
        if pk:
            if _unique(con, name, pk):
                schema["primaryKey"] = pk if len(pk) > 1 else pk[0]
            else:
                warn(f"[WARN] csvw: {name} is not unique on {pk}; primary key left out")
        fks = []
        for cs, ref, rcs in FOREIGN_KEYS:
            if ref == name or not set(cs) <= names:
                continue
            if _references(con, name, cs, ref, rcs):
                fks.append({"columnReference": cs if len(cs) > 1 else cs[0],
                            "reference": {"resource": f"{ref}.csv", "columnReference": rcs if len(rcs) > 1 else rcs[0]}})
            else:
                warn(f"[WARN] csvw: {name}.{cs} has values missing from {ref}; foreign key left out")
        if fks:
            schema["foreignKeys"] = fks
        out.append({"url": f"{name}.csv", "dc:title": name, "dc:description": f"One row per {what}.",
                    "tableSchema": schema})
    return {
        "@context": ["http://www.w3.org/ns/csvw", {"@language": "en"}],
        "dc:title": TITLE,
        "dc:creator": AUTHOR["name"],
        "dc:identifier": f"https://doi.org/{DOI}",
        "dc:license": {"@id": LICENSE},
        "dc:source": "English Wikipedia's Drag Race season pages, by their contributors",
        "dc:modified": {"@value": str(built_at)[:10], "@type": "xsd:date"},
        "dc:description": f"Column meanings and known gaps: {REPO}/blob/main/SCHEMA.md",
        "dialect": {"header": True, "encoding": "utf-8"},
        "null": "",
        "tables": out,
    }


def dataset_jsonld(summary: dict, downloads: list[dict], built_at: str, countries: list[str]) -> dict:
    dist = [{"@type": "DataDownload", "name": d["name"], "description": d["description"],
             "contentUrl": SITE + d["file"],
             "encodingFormat": {"zip": "application/zip", "duckdb": "application/vnd.duckdb"}.get(d["name"].rsplit(".", 1)[-1], "application/octet-stream")}
            for d in downloads if d["kind"] == "bundle"]
    dist.append({"@type": "DataDownload", "name": "csv-metadata.json",
                 "description": "CSV on the Web (W3C) metadata for the CSV tables: types, keys, links to Wikidata",
                 "contentUrl": SITE + "downloads/csv/csv-metadata.json", "encodingFormat": "application/csvm+json"})
    return {
        "@context": "https://schema.org/",
        "@type": "Dataset",
        "name": TITLE,
        "alternateName": "The Werkroom",
        "description": (f"Every season of every Drag Race franchise ({summary['seasons']} seasons in "
                        f"{summary['franchises']} franchises, {summary['first_year']}–{summary['last_year']}), scraped from "
                        f"English Wikipedia into linked tables: seasons, episodes, {summary['queens']} queens with one id "
                        f"across franchises, every placement and {summary['lipsyncs']} lip syncs, with judges, challenges "
                        "and episode summaries; plus models of final placement, All Stars casting and lip sync strength. "
                        "Queens, seasons, franchises, judges, songs, artists, hometowns, networks and countries are linked to Wikidata."),
        "url": SITE,
        "identifier": f"https://doi.org/{DOI}",
        "sameAs": [REPO, f"https://doi.org/{DOI}"],
        "license": LICENSE,
        "isAccessibleForFree": True,
        "creator": AUTHOR,
        "isBasedOn": {"@type": "WebSite", "name": "English Wikipedia", "url": "https://en.wikipedia.org/"},
        "keywords": ["Drag Race", "RuPaul's Drag Race", "reality television", "drag", "competition", "lip sync",
                     "Wikipedia", "Wikidata", "open data"],
        "temporalCoverage": f"{summary['first_year']}/{summary['last_year']}",
        "spatialCoverage": [{"@type": "Country", "name": c} for c in countries],
        "dateModified": str(built_at)[:10],
        "version": str(built_at)[:10],
        "citation": f"Westerling, Kalle ({str(built_at)[:4]}). {TITLE}. Dataset, built {str(built_at)[:10]}. https://doi.org/{DOI}",
        "distribution": dist,
    }


START, END = "<!-- dataset:start -->", "<!-- dataset:end -->"


def inject_jsonld(index: Path, obj: dict) -> None:
    """Put the Dataset description into the page's <head>, replacing the previous one."""
    html = index.read_text()
    block = (f'{START}\n  <script type="application/ld+json">\n'
             + json.dumps(obj, indent=1, ensure_ascii=False).replace("</", "<\\/") + f"\n  </script>\n  {END}")
    if START in html:
        html = re.sub(re.escape(START) + r".*?" + re.escape(END), lambda _: block, html, flags=re.S)
    else:
        html = html.replace("</head>", f"  {block}\n</head>", 1)
    index.write_text(html)
