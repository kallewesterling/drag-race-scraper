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
- Placement models (subagent; `analysis/placement_model.py`, `docs/models/placement.md`): final placement (held-out mean Spearman 0.47, top pick wins 54 % of main seasons), episode-by-episode win probability, HIGH/LOW value (0.394 → 0.470 Spearman with critiques), All Stars casting (AUC 0.72). Four decisions logged.
  - Data notes from it: us-16 has both "Miss C" and an unexplained `MC` (Sapphira Cristál); smackdown episodes give eliminated queens competitive codes (skipped by the model); a few seasons have almost no recovered critiques.
- Lip sync model (subagent; `analysis/lipsync_model.py`, `docs/models/lipsync.md`): Bradley–Terry with empirical-Bayes prior. Finding: no queen's lip sync strength is distinguishable from average (prior sd 0.05; 0 of 179 ranked intervals exclude 0); earlier lip syncs in the season cut the odds of winning an elimination lip sync (−0.43 log-odds each); assassins ~ as expected; out-of-sample ≈ coin flip except veterans (69 %).
- Data fixes from the model work: 23 split ties + 6 split double eliminations merged in the parser (1,076 → 1,047 lip syncs); 8 solo performances now `no_result`; `results.stage` added (rows unique per stage); audit checks key uniqueness. Models re-run; results barely moved.
- Open: us-16 has an unexplained `MC` code (Sapphira Cristál) next to "Miss C"; lip sync smackdowns give eliminated queens competitive codes (the model skips them).
- Dashboard: added the frontrunner chart (per season), the placement and casting section, and the lip sync section (reframed: "is anyone a better lip syncer?", since no interval excludes 0). 15 datasets uploaded; export keeps each queen's last finale round (`results.stage`).
- Dashboard rebuilt as a static site in `web/` for publishing (GitHub Pages workflow added, not yet enabled). Export writes `web/data/`. Smoke-tested in jsdom (no errors, every element drawn, season parameter works); not yet seen in a real browser here (headless Chromium lacks system libraries on herdr).

## 2026-12-10

- Dashboard: five tabs (Overview, Franchises, Seasons, Queens, Models) for cross-season views and phones. New datasets `season_records` and `lipsyncs`; `seasons` gets runner-up, Miss Congeniality, ties. Checked in jsdom (no errors on any tab) and in headless Chromium at phone and desktop widths (system libraries unpacked into ~/scratch/chromelibs, no install). Fixed on the way: redraws waited on requestAnimationFrame, which paused browsers skip; tied runners-up shared a colour in the frontrunner chart.
- Data tab: every table as CSV/Parquet (and zipped), the DuckDB file, model outputs and dashboard JSON, made by export.py into web/downloads/ (9 MB, committed). Checked: no local paths in any file; served with the right types.
- What if? tab: play any season, change any result, branch on who goes home or wins next; model B replayed in the browser (whatif-engine.js), checked against the model on all 6,055 probabilities (tests/test_whatif_engine.py). placement_model.py now saves each season's coefficients and coded results. Deleted the old claude.ai artifact.
- Completeness re-check: every franchise's season count matches its Wikipedia infobox (26 franchises, 92 seasons); re-fetched all 92 pages and rebuilt: no revision or count changed. Not in the registry, on purpose: Secret Celebrity Drag Race, US season 19 (premieres 2027-01-08), Drag Race South Africa (announced, not aired). Open: ca-07 episode 4 airs today (placeholder on Wikipedia), es-06 finale 2026-12-13; re-fetch after those.
- Spoilers: seasons airing or with a finale in the last 14 days hidden site-wide by default (spoilers.js, dash.setFilter), banner and gates; careers and counts summed in the page from career_seasons; tests/test_spoilers.py. Fixed seasons.airing (All Stars 4 co-winners counted as airing). Deterministic export ordering. scripts/refresh.sh + systemd timer: daily refresh, PR from auto/refresh when data change; dry run OK (2 min).
- Merged spoilers/refresh (PR 7). Renamed repo to the-werkroom, site title "The Werkroom: Drag Race in data"; CITATION.cff, research invitation on the Data tab and in README and downloads README. Old Pages URL 404s. Queens: 527 of 802 have a Wikidata QID; seasons and franchises have none yet.
- Linked data: Wikidata IDs for all 26 franchises and 92 seasons; CSVW csv-metadata.json (dashboard/linked.py, tests/test_csvw.py); schema.org Dataset JSON-LD in the page; .zenodo.json. CSV list cells now JSON. Repo rename deploy needed a fresh workflow run (re-run of the old one kept failing). Third-party CSVW validator not run (package install not allowed here); own test covers types, keys, references.
- First release v2026.12.10 archived on Zenodo: concept DOI 10.5281/zenodo.25055050 (version 10.5281/zenodo.25055051), resource type dataset, CC BY-SA 4.0. DOI added to CITATION.cff, README (badge, citation), Data tab, JSON-LD, CSVW, downloads README. Pages deploys triggered by pushes kept failing (artifact not found right after upload) since the rename: added a wait-and-retry to the workflow.
- Old address westerling.nu/drag-race-scraper/ now redirects to /the-werkroom/, keeping the query (static/drag-race-scraper/index.html in kallewesterling.github.io, PR 3 there).
- Wikidata: judges (1,170 of 1,178 linked rows), songs (780 of 782), artists (1,083 of 1,090), hometowns (806 of 806), networks (178 of 178), countries; queens 644 of 802 (107 via Wikidata season participants, 10 reviewed in wikidata.yml). Kind checks drop redirects to the wrong kind of item. Possible Wikidata duplicates: Robin Fierce, Katana. tests/test_wikidata.py.
