# Models

Each model has its own page, script and output:

| model | page | script | output |
|---|---|---|---|
| Lip sync strength (Bradley–Terry) | [models/lipsync.md](models/lipsync.md) | `analysis/lipsync_model.py` | `output/analysis/lipsync.json` |
| Placement prediction | [models/placement.md](models/placement.md) | `analysis/placement_model.py` | `output/analysis/placement.json` |
| Episodes and the rest of the season | [models/simulation.md](models/simulation.md) | `analysis/season_sim.py` (after the placement model) | `output/analysis/season_sim.json` |

Run with `uv run --group analysis python analysis/<script>.py` after a build. The
dashboard (`web/`, data exported by `dashboard/export.py`) reads the JSON outputs.
