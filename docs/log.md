# Work log

Plain, dated notes: what was done, found, and left. Newest last.

## 2026-12-09

- Refactored the scraper into the `dragrace` package; tidy tables as Parquet, CSV, DuckDB; `SCHEMA.md` written. (A machine shutdown interrupted it; resumed and committed.)
- Fixed lip sync parsing: bracketed names (voters, elimination picks, partners) were read as participants. Five assassins restored, about 30 false losers removed.
- Linked All Stars 1 team lip syncs to the queens who performed (new `team` column). No unresolved lip sync names left.
- Checked the registry against Wikipedia: added Canada's Drag Race All Stars and Drag Race México: Latina Royale. Mapped `MOLE` and `LOT`. Legends in definition lists are now read. Now 92 seasons, 26 franchises.
- PR #1 merged to `main`.
- Started branch `analysis`: CLAUDE.md, this log, the decision log. Next: completeness audit across all franchises, then a dashboard, a lip sync strength model and a placement model.
- Completeness audit (`analysis/audit.py`): checks every season against its infobox and for internal consistency. First run: 30 issues in 18 seasons.
  - Fixed: All Stars 4 co-winners had no rank ("Winners" not parsed); showcase/finale lip syncs now `no_result`; "airing" detection was wrong for spin-off pages.
  - `errata.yml`: 2 Wikipedia typos fixed (du-03 lip sync episode, mx-02 reunion number), 10 audit flags confirmed as real (Chile format, pages without summaries, Sweden finale without lip sync, judges' cuts in US 1–3).
  - Cross-check: no lip sync elimination contradicts a progress table anywhere.
  - Left: only Canada 7 and Spain 6, still airing. Possible future source: Spanish Wikipedia for Chile and Spain 6 summaries.
