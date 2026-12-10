# Models

Each model has its own page, script and output:

| model | page | script | output |
|---|---|---|---|
| Lip sync strength (Bradley–Terry) | [models/lipsync.md](models/lipsync.md) | `analysis/lipsync_model.py` | `output/analysis/lipsync.json` |
| Placement prediction | [models/placement.md](models/placement.md) | `analysis/placement_model.py` | `output/analysis/placement.json` |
| Episodes and the rest of the season | [models/simulation.md](models/simulation.md) | `analysis/season_sim.py` (after the placement model) | `output/analysis/season_sim.json` |
| Strength by kind of challenge | [models/challenges.md](models/challenges.md) | `analysis/challenge_model.py` | `output/analysis/challenges.json` |
| Fame and casting (Wikipedia pageviews) | [models/fame.md](models/fame.md) | `analysis/fame_model.py` (after the placement model; network, cached) | `output/analysis/fame.json` |
| Lip syncs: the record and the song | [models/lipsync.md](models/lipsync.md) §6 | `analysis/lipsync_extras.py` (after the placement model) | `output/analysis/lipsync_extras.json` |
| Sharing the win model across formats and franchises (a decision record) | [models/placement.md](models/placement.md), B | `analysis/pooling_check.py` | `output/analysis/pooling.json` |

Run with `uv run --group analysis python analysis/<script>.py` after a build. The
dashboard (`web/`, data exported by `dashboard/export.py`) reads the JSON outputs.
