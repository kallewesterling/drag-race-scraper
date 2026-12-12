# The Werkroom: Drag Race in Data

The repo is github.com/kallewesterling/the-werkroom (renamed from drag-race-scraper on
2026-12-10); the site is https://westerling.nu/the-werkroom/. The local checkout and the
Python package (`dragrace`, CLI `drag-race-scrape`) keep their old names.

Scrapes every *Drag Race* season from English Wikipedia into linked tables (`dragrace/`),
models them (`analysis/`), and publishes a static web dashboard (`web/`). The research is
meant to become blog posts, so **decisions and their reasons matter as much as code**.

## Layout

| path | what |
|---|---|
| `seasons.yml` | registry of franchises and season pages (also lists what is left out, and why) |
| `dragrace/` | scraper: fetch → parse → build tables (`output/`, git-ignored) |
| `dragrace/views.sql` | DuckDB views over the tables |
| `analysis/` | completeness audit and statistical models; each writes to `output/analysis/` |
| `dashboard/export.py` | exports the dashboard's datasets from `output/` into `web/data/`, and the full tables and model outputs into `web/downloads/` (the Data tab) |
| `dragrace/wikidata.py`, `wikidata.yml` | Wikidata links beyond Wikipedia's: kind checks, queens via season participants (cached, weekly), countries; hand-checked queen links |
| `dashboard/linked.py` | linked-data descriptions: CSVW `csv-metadata.json` (types, keys, URIs, Wikidata links) and the schema.org Dataset JSON-LD put into `web/index.html` |
| `CITATION.cff`, `.zenodo.json` | how to cite; Zenodo's metadata for the DOI minted on each GitHub release |
| `web/` | the dashboard: a static site (HTML, CSS, JS, vendored d3, `data/*.json`), published to GitHub Pages by `.github/workflows/pages.yml` |
| `tests/` | `uv run pytest` (cached-page tests skip when nothing is cached) |
| `README.md` | usage and layout, for people |
| `SCHEMA.md` | every table and view, column meanings, caveats, known gaps |
| `docs/decisions.md` | decision log: what was decided, the options, why (blog-post material) |
| `docs/log.md` | plain chronological work log |
| `docs/models.md`, `docs/models/*.md` | the models: method, assumptions, results, limits (one page per model) |

## Keep these in sync

When you change… | also update…
---|---
a table, column or view | `PRIMARY_KEYS`/`FOREIGN_KEYS` in `dashboard/linked.py` (checked by `tests/test_csvw.py`), `SCHEMA.md`, `dragrace/views.sql`, a test, and anything in `analysis/`, `dashboard/export.py` or `web/js/` that reads it; a new or renamed table also goes in `TABLES` in `dashboard/export.py` (the Data tab)
`seasons.yml` (add/remove seasons) | counts in `README.md` and `SCHEMA.md` (franchises, seasons, references), the "left out" comment at the top of `seasons.yml`
a code mapping or parsing rule | `SCHEMA.md` if it changes meaning; a unit or cached-page test
a model | its page in `docs/models/`, then re-run it, re-export the dashboard data (`uv run python dashboard/export.py`) and commit `web/data/` and `web/downloads/`
any number quoted in a doc | take it from `output/report.json` or `output/analysis/*.json` after a fresh build, never from memory

And always:

- **Decisions** (a mapping, an exclusion, a modelling choice, a caveat accepted) get an
  entry in `docs/decisions.md`: date, decision, options considered, why, consequences.
  Note anything that would make a good paragraph in a blog post.
- **Every working session** adds dated lines to `docs/log.md`: what was done, what was
  found, what is left. Plain and short.
- Rebuild (`uv run drag-race-scrape build`) and run `uv run pytest` and the audit
  (`uv run python analysis/audit.py`) before committing changes to the scraper.
- Work on a branch and merge to `main` through a pull request.

## Commands

```sh
uv run drag-race-scrape            # fetch (7-day cache) + build output/
uv run drag-race-scrape build      # rebuild from cache
uv run python analysis/audit.py    # completeness audit → output/analysis/audit.{json,md}
uv run pytest
uv run python dashboard/export.py  # datasets → web/data/, downloads → web/downloads/ (commit both)
python3 -m http.server -d web 8000 # preview the dashboard at http://localhost:8000
```

## The web dashboard

- `web/` is plain files: no build step, no framework. `web/js/runtime.js` is a small
  runtime (`dash.draw`, `dash.data`, `dash.calc`, `dash.params`, `dash.go`); each
  `[data-draw]` name has exactly one draw function. Colours and type are tokens in
  `web/css/tokens.css`.
- Tabs, one script each: `overview.js` (whole show; its records and songs draws also
  serve the Franchises tab via `data-scope="franchise"`), `franchise.js`, `season.js`,
  `whatif.js` (with `whatif-engine.js`), `queen.js` (with `ask-engine.js`, the search by
  description and questions: conditions, superlatives, facts about one queen, episodes
  (challenge kinds, episode numbers, runs, guest judges; `data/episodes.json`), hometowns,
  name typos, a written answer, suggestions as you type (`suggest`; random starters also on the Overview, "Ask about the queens", which shares the index via `drAskIndex` in `common.js`); fixed rules, no AI; tested by `tests/test_ask_engine.py`), `models.js`, `data.js`; shared
  helpers (tabs, links, tables, the track-record grid) in `common.js`.
- `whatif-engine.js` re-implements the placement model's win-probability model (model B:
  `season_records` + the grouped logit, its calibration temperature and its 80% ranges
  from seeded coefficient draws) and the season simulation (`analysis/season_sim.py`).
  Change one, change the other: `tests/test_whatif_engine.py` fails if they disagree
  (exactly for model B, within simulation noise for the simulation). The tab and the chosen franchise, season, queen and measure live in the URL
  (`?tab=queens&queen=alyssa-edwards`), so every view can be linked.
- Check changes with a phone-width screenshot as well as a desktop one.
- A dataset a chart reads must be exported by `dashboard/export.py`; a field renamed there
  must be renamed in `web/js/`.
- `web/data/` is committed: the site is published from the repo, and the scraper's
  `output/` is not. The data are derived from Wikipedia and published under CC BY-SA 4.0
  with attribution (page footer, and `meta.license` in each file); keep both.
- **Spoilers** (`spoilers.js`, loaded before `common.js`): seasons airing or with a finale
  in the last 14 days are hidden by default through `dash.setFilter`, which filters every
  dataset by `season_id` (or a `seasons` list). So: any new dataset with season rows needs a
  `season_id` column, and anything summed across seasons must be summed in the page from
  per-season rows (as `careers` and `summary` are, from `career_seasons` and `seasons`), not
  exported pre-summed. `tests/test_spoilers.py` checks the sums equal the export and that
  nothing hidden leaks. Use `dash.raw(id)` only for things that must see hidden seasons
  (the season picker, the gates).
- Exports must be deterministic (tie-breakers in every `ORDER BY`): the scheduled refresh
  opens a PR only when rows change.
- Publishing happens when `web/` changes on `main` (once GitHub Pages is set to "GitHub Actions" in the repo settings).

## Review app

`tools/review/` (service `werkroom-review`, http://herdr:8795/): `make_queue.py` writes
`review/queue.json` (git-ignored; re-run after a build in this checkout, ~10 s with the
search cache) and `serve.py` appends answers to `review/answers.jsonl` (commit it). The
build reads answers for kinds judge, song, artist, queen_link, duplicate and queen_photo
(`load_review_answers` in `dragrace/build.py`). Kinds conflict, mc_code and
miss_congeniality are for you to apply (errata, a code mapping, an award) at the start of a
session: read the new answers, apply them, log what you did. Anything needing Kalle's
judgment goes in the queue rather than in chat.

## Releases and the DOI

Zenodo archives every GitHub release (metadata from `.zenodo.json`). The concept DOI
10.5281/zenodo.25055050 (all versions, resolves to the latest) is in `CITATION.cff`, README,
the Data tab and `dashboard/linked.py`; don't put a version DOI there. Tag releases
`vYYYY.MM.DD` after the data build they contain, and only when asked: a release is public
and permanent on Zenodo.

## Scheduled refresh

`scripts/refresh.sh`, daily at 08:00 (systemd user timer `drag-race-refresh`, units in
`scripts/systemd/`), works in its own worktree `~/scratch/drag-race-refresh` and opens or
updates the PR from `auto/refresh`. Never merge that PR without asking: it publishes the
site. A failure opens a GitHub issue "Scheduled refresh failed".

## herdr: memory and disk

herdr has 4 GB of RAM shared by several sessions, and a small disk. Before a build, a model
fit or an install, run `memcheck SIZE [--disk SIZE]` (exit 1 = not now). `/tmp` is RAM:
download or clone into `~/scratch/<name>`, never `/tmp`. Keep model fits light (scipy and
statsmodels; no MCMC stacks), and don't run several builds at once.
