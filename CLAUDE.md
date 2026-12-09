# Drag Race scraper and analysis

Scrapes every *Drag Race* season from English Wikipedia into linked tables (`dragrace/`),
models them (`analysis/`), and publishes a dashboard (`dashboard/`). The research is
meant to become blog posts, so **decisions and their reasons matter as much as code**.

## Layout

| path | what |
|---|---|
| `seasons.yml` | registry of franchises and season pages (also lists what is left out, and why) |
| `dragrace/` | scraper: fetch → parse → build tables (`output/`, git-ignored) |
| `dragrace/views.sql` | DuckDB views over the tables |
| `analysis/` | completeness audit and statistical models; each writes to `output/analysis/` |
| `dashboard/` | dashboard page source and the script that exports its data |
| `tests/` | `uv run pytest` (cached-page tests skip when nothing is cached) |
| `README.md` | usage and layout, for people |
| `SCHEMA.md` | every table and view, column meanings, caveats, known gaps |
| `docs/decisions.md` | decision log: what was decided, the options, why (blog-post material) |
| `docs/log.md` | plain chronological work log |
| `docs/models.md`, `docs/models/*.md` | the models: method, assumptions, results, limits (one page per model) |

## Keep these in sync

When you change… | also update…
---|---
a table, column or view | `SCHEMA.md`, `dragrace/views.sql`, a test, and anything in `analysis/` or `dashboard/` that reads it
`seasons.yml` (add/remove seasons) | counts in `README.md` and `SCHEMA.md` (franchises, seasons, references), the "left out" comment at the top of `seasons.yml`
a code mapping or parsing rule | `SCHEMA.md` if it changes meaning; a unit or cached-page test
a model | its page in `docs/models/`, then re-run it and re-export the dashboard data (`uv run python dashboard/export.py`)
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
```

## herdr: memory and disk

herdr has 4 GB of RAM shared by several sessions, and a small disk. Before a build, a model
fit or an install, run `memcheck SIZE [--disk SIZE]` (exit 1 = not now). `/tmp` is RAM:
download or clone into `~/scratch/<name>`, never `/tmp`. Keep model fits light (scipy and
statsmodels; no MCMC stacks), and don't run several builds at once.
