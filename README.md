# The Werkroom: Drag Race in data

The site: https://westerling.nu/the-werkroom/ · [![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25055050.svg)](https://doi.org/10.5281/zenodo.25055050)

Scrapes every season of the *Drag Race* franchise from English Wikipedia into tidy,
linked tables for analysis and visualisation. That covers 92 seasons across 26
franchises: the US, All Stars, UK, Canada, Down Under, the vs. the World series, Global
All Stars, Slaysian Royale, Latina Royale and the national franchises and their All Stars.

The output is long-format tables keyed by `season_id`, `episode` and a cross-franchise
`queen_id`: placements, lip syncs, judges, challenges and episode summaries. They are
written as Parquet, CSV and a DuckDB database. See [SCHEMA.md](SCHEMA.md) for every table
and for the caveats.

## Usage

Requires [uv](https://docs.astral.sh/uv/).

```sh
uv sync
uv run drag-race-scrape            # fetch pages (cached for 7 days) and build output/
uv run drag-race-scrape build      # rebuild from the cache only
uv run drag-race-scrape --season us-09 --season uk-02   # a subset
uv run drag-race-scrape fetch --refresh                 # force re-download
uv run pytest
```

Then, for example:

```sql
-- duckdb output/dragrace.duckdb
SELECT queen_name, count(*) FILTER (WHERE placement = 'win') AS wins,
       count(*) FILTER (WHERE placement = 'high') AS highs,
       count(*) FILTER (WHERE in_bottom) AS bottoms
FROM track_records WHERE season_id = 'us-09' GROUP BY 1 ORDER BY 2 DESC;
```

Pages are fetched from the Wikimedia REST API. A `settings.yml` (see
`settings_template.yml`) is optional and only sets the user agent and token.

## Dashboard

`web/` is a static website with five tabs: **Overview** (the whole show over time,
franchises compared, who gets invited back, records, songs), **Franchises** (one
franchise across its seasons), **Seasons** (track records, the favourite episode by
episode, every lip sync), **What if?** (play a season and change any result: every
queen's chance of winning updates, with branches for who goes home or wins next), **Queens** (a profile for every queen) and **Models**. It needs
no build step and can be hosted anywhere that serves files. A sixth tab, **Data**, offers
every table as CSV and Parquet (also zipped), the DuckDB database and the model outputs.

```sh
uv run --group analysis python analysis/placement_model.py   # models → output/analysis/
uv run --group analysis python analysis/season_sim.py        # after placement_model.py
uv run --group analysis python analysis/challenge_model.py
uv run --group analysis python analysis/fame_model.py        # Wikipedia pageviews (cached)
uv run --group analysis python analysis/lipsync_model.py
uv run --group analysis python analysis/lipsync_extras.py    # after lipsync_model.py
uv run python dashboard/export.py                            # datasets → web/data/
python3 -m http.server -d web 8000                           # preview on http://localhost:8000
```

Pushing changes under `web/` to `main` publishes the site to GitHub Pages
(`.github/workflows/pages.yml`; set Settings → Pages → Source to "GitHub Actions" once).

### Spoilers

Results of seasons still airing, or whose finale aired in the last two weeks, are left out
of every page by default (counts, records, careers, charts, models' curves). A banner says
which; readers can show them all, or one season at a time, and the choice is kept in their
browser. The downloads always hold everything.

## Review app

Questions only a person can answer (which Wikidata item a guest judge or song is, a
placement code that contradicts the episode summary, who was Miss Congeniality) go into a
review queue, answered one at a time on a phone: http://herdr:8795/ on the tailnet.

```sh
uv run python tools/review/make_queue.py   # after a build: questions → review/queue.json
python3 tools/review/serve.py              # the app (installed as the user service werkroom-review)
```

Answers are appended to `review/answers.jsonl` (committed); the latest answer per question
counts. The build reads them directly: Wikidata links, code-vs-critique answers and named
Miss Congeniality winners. Answers Claude found by research carry `"by": "claude"` and the
evidence in `note`; answering the same question in the app overrides them.

## Scheduled refresh

`scripts/refresh.sh` re-downloads the pages of seasons airing or just ended, rebuilds,
runs the tests, audit and models, and re-exports the site's data, in its own worktree
(`~/scratch/drag-race-refresh`) on `origin/main`. If any dataset's rows changed, it pushes
the branch `auto/refresh` and opens (or updates) a pull request; merging it publishes the
site. If a step fails it opens a GitHub issue. `DRY_RUN=1 scripts/refresh.sh` stops before
committing.

It runs daily at 08:00 from a systemd user timer:

```sh
cp scripts/systemd/drag-race-refresh.* ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now drag-race-refresh.timer
systemctl --user list-timers drag-race-refresh.timer      # next run
journalctl --user -u drag-race-refresh                    # what happened
```

(For the timer to run without anyone logged in: `loginctl enable-linger`.)

## Adding a season

Add an entry to `seasons.yml` with the page's canonical English Wikipedia title, then run
the scraper. Check `output/report.json` for codes, names or tables the parser did not
understand. Placement codes are classified from each season's own legend
(`dragrace/codes.py`). Identity problems can be fixed in `aliases.yml`.

## Layout

| file | role |
|---|---|
| `seasons.yml` | registry of franchises and season pages |
| `dragrace/fetch.py` | download and cache Parsoid HTML |
| `dragrace/html.py` | sections, cleaned text, rowspan/colspan-expanded table grids |
| `dragrace/parse.py` | one season page → contestants, results, lip syncs, episodes, judges |
| `dragrace/codes.py` | placement codes → shared outcome vocabulary |
| `dragrace/names.py` | match names in tables and summaries to the cast |
| `dragrace/identity.py` | cross-season `queen_id`s through Wikipedia redirects and Wikidata |
| `dragrace/challenges.py` | heuristic challenge-type labels |
| `dragrace/build.py` | assemble the tables, run consistency checks, write the output |
| `errata.yml` | corrections to Wikipedia tables, and audit flags confirmed as real |
| `analysis/audit.py` | completeness audit of every season → `output/analysis/audit.md` |
| `analysis/*_model.py` | placement and lip sync models → `output/analysis/`; see `docs/models.md` |
| `dashboard/export.py` | dashboard datasets → `web/data/` |
| `web/` | the dashboard: static HTML, CSS and JS, vendored d3, data |
| `docs/decisions.md` | decision log: what was decided and why |
| `docs/log.md` | plain work log |

## Linked data

- **Wikidata.** Columns ending `_qid` hold Wikidata IDs: every franchise (and its countries)
  and season (and its networks), 644 of 802 queens, guest judges, lip sync songs and
  artists, and hometowns, so the tables join to anything in Wikidata. Each link is checked
  for the right kind of item; queens without a Wikipedia article are matched through
  Wikidata's own list of each season's participants (`dragrace/wikidata.py`), and a few
  by hand (`wikidata.yml`).
- **CSV on the Web.** `web/downloads/csv/csv-metadata.json` (also in the CSV zip) describes
  every table in the W3C [CSVW](https://www.w3.org/TR/tabular-data-primer/) format: column
  types, primary and foreign keys, and URIs. Each queen, season and franchise is identified
  by her page on the site and declared `owl:sameAs` her Wikidata item, so a CSVW tool
  (such as `csvw2rdf`) turns the tables into RDF.
- **Dataset description.** The site's `<head>` carries a schema.org `Dataset` (JSON-LD), for
  Google Dataset Search and other catalogues.
- **DOI.** Each GitHub release is archived on Zenodo (`.zenodo.json`). [10.5281/zenodo.25055050](https://doi.org/10.5281/zenodo.25055050)
  always resolves to the latest; each release has its own DOI too, for citing an exact
  version. To archive a new build, publish a GitHub release (tag `vYYYY.MM.DD`).

## Use in research

Researchers, students, journalists and fans are welcome to use the datasets (the
[Data tab](https://westerling.nu/the-werkroom/?tab=data), or `web/downloads/`). There's no
need to ask. Please cite the project and link back, and say which build date you used:

> Westerling, Kalle (2026). *The Werkroom: Drag Race in data*. Dataset, built YYYY-MM-DD.
> Derived from English Wikipedia, CC BY-SA 4.0. https://doi.org/10.5281/zenodo.25055050

[CITATION.cff](CITATION.cff) has the same in machine-readable form. If you publish
something with it, or find an error, open an issue.

## License

Code: [MIT](LICENSE). d3 (`web/vendor/d3/`): ISC. The data are derived from English
Wikipedia and, like it, licensed [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)
(this includes `web/data/`).
