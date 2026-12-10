"""The CSVW metadata in web/downloads/csv/ must describe the CSVs as they are: every value
parses as its column's datatype, primary keys are unique, foreign keys resolve."""

import csv
import json
import re
from pathlib import Path

import pytest

DIR = Path(__file__).resolve().parents[1] / "web/downloads/csv"
META = DIR / "csv-metadata.json"
csv.field_size_limit(10**8)

PARSE = {
    "integer": lambda v: re.fullmatch(r"-?\d+", v),
    "double": lambda v: re.fullmatch(r"-?\d+(\.\d+)?([eE][-+]?\d+)?|NaN|INF|-INF", v),
    "date": lambda v: re.fullmatch(r"\d{4}-\d{2}-\d{2}", v),
    "string": lambda v: True,
}


def _read(name):
    with open(DIR / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


@pytest.mark.skipif(not META.exists(), reason="downloads not exported")
def test_values_keys_and_references():
    meta = json.loads(META.read_text())
    data = {t["url"]: _read(t["url"]) for t in meta["tables"]}
    bad = []
    for t in meta["tables"]:
        rows, schema = data[t["url"]], t["tableSchema"]
        assert list(rows[0].keys()) == [c["name"] for c in schema["columns"]], t["url"]
        for c in schema["columns"]:
            dt = c["datatype"]
            base = dt if isinstance(dt, str) else dt["base"]
            for r in rows:
                v = r[c["name"]]
                if v == "":
                    continue
                if base == "boolean":
                    ok = v in dt["format"].split("|")
                elif isinstance(dt, dict) and "list" in dt.get("dc:description", ""):
                    try:
                        ok = isinstance(json.loads(v), list)
                    except ValueError:
                        ok = False
                else:
                    ok = PARSE[base](v)
                if not ok:
                    bad.append(f"{t['url']}.{c['name']}={v[:40]!r} is not {base}")
                    break
        pk = schema.get("primaryKey")
        if pk:
            pk = [pk] if isinstance(pk, str) else pk
            keys = [tuple(r[k] for k in pk) for r in rows]
            assert len(keys) == len(set(keys)), f"{t['url']}: duplicate primary keys"
        for fk in schema.get("foreignKeys", []):
            col, ref = fk["columnReference"], fk["reference"]
            have = {r[ref["columnReference"]] for r in data[ref["resource"]]}
            missing = {r[col] for r in rows if r[col] and r[col] not in have}
            assert not missing, f"{t['url']}.{col}: {sorted(missing)[:3]} not in {ref['resource']}"
    assert not bad, bad
