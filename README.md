# Drag Race scraper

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
| `docs/decisions.md` | decision log: what was decided and why |
| `docs/log.md` | plain work log |

## License

[MIT](LICENSE)
