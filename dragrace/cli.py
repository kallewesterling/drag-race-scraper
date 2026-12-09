"""Command line: drag-race-scrape [fetch|build|all] [--refresh] [--season ID ...]."""

from __future__ import annotations

import argparse
import json

from .build import OUTPUT, build, load_registry
from .fetch import fetch_pages


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="drag-race-scrape", description=__doc__)
    ap.add_argument("command", choices=["fetch", "build", "all"], nargs="?", default="all")
    ap.add_argument("--season", action="append", help="limit to these season_ids (repeatable)")
    ap.add_argument("--refresh", action="store_true", help="re-download pages even if cached copies are fresh")
    ap.add_argument("--offline", action="store_true", help="build without network (skips new title lookups)")
    args = ap.parse_args(argv)

    registry = load_registry()
    only = set(args.season) if args.season else None
    if args.command in ("fetch", "all") and not args.offline:
        pages = [s["page"] for s in registry["seasons"] if not only or s["season_id"] in only]
        fetched = fetch_pages(pages, refresh=args.refresh)
        print(f"[INFO] {sum(p is not None for p in fetched.values())}/{len(pages)} pages cached")
    if args.command in ("build", "all"):
        report = build(registry, only=only, offline=args.offline)
        print(json.dumps({k: report[k] for k in ("rows", "placements")}, indent=1))
        n_warn = sum(len(v) for v in report["season_warnings"].values())
        print(f"[INFO] {len(report['critique_conflicts'])} critique conflicts, "
              f"{len(report['unresolved_lipsync_names'])} unresolved lip sync names, "
              f"{n_warn} season warnings - see {OUTPUT / 'report.json'}")


if __name__ == "__main__":
    main()
