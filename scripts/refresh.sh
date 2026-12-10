#!/usr/bin/env bash
# Scheduled refresh (run daily by a systemd user timer; see scripts/systemd/ and README).
#
# In its own worktree on origin/main, so it never touches a branch being worked on:
# re-downloads the pages of seasons that are airing or ended in the last two weeks (other
# pages when their 7-day cache is stale), rebuilds, runs the tests, the audit and the
# models, and re-exports the site's data. If any dataset's rows changed (not just the
# build date), it commits to the branch auto/refresh and opens or updates a pull request.
# Merging that PR publishes the site. On failure it opens a GitHub issue.
# DRY_RUN=1 stops before committing (and opens no issue on failure).
set -euo pipefail
REPO=${REPO:-$HOME/code/drag-race-scraper}
WORK=${WORK:-$HOME/scratch/drag-race-refresh}
BRANCH=auto/refresh
step=start
trap 'echo "refresh failed at: $step" >&2; [ -n "${DRY_RUN:-}" ] ||
      gh issue list -R "$(git -C "$REPO" remote get-url origin)" --state open --search "Scheduled refresh failed in:title" --json number --jq ".[0].number" | grep -q . ||
      gh issue create -R "$(git -C "$REPO" remote get-url origin)" --title "Scheduled refresh failed" \
        --body "The daily refresh failed at step: \`$step\` ($(date -u +%FT%TZ)). See \`journalctl --user -u drag-race-refresh\` on the build machine." >/dev/null || true' ERR

# wait for memory and disk (herdr is shared), up to two hours
step=memcheck
for i in $(seq 1 12); do
  if memcheck 1G --disk 300M >/dev/null; then break; fi
  [ "$i" = 12 ] && { echo "not enough memory or disk for two hours; skipping today"; exit 0; }
  sleep 600
done

step=worktree
git -C "$REPO" fetch -q origin
if [ ! -d "$WORK/.git" ] && [ ! -f "$WORK/.git" ]; then
  git -C "$REPO" worktree add -q --detach "$WORK" origin/main
  cp -r "$REPO/cache" "$WORK/cache" 2>/dev/null || true
fi
cd "$WORK"
git checkout -q --detach origin/main
git reset -q --hard origin/main
git clean -qfd -e cache -e output -e .venv
[ -f "$REPO/settings.yml" ] && ln -sf "$REPO/settings.yml" settings.yml

step=fetch
recent=$(python3 - <<'PY'
import json, datetime
today = datetime.date.today()
rows = json.load(open("web/data/seasons.json"))["rows"]
ids = [r["season_id"] for r in rows if r["airing"] or (r.get("finale_date") and 0 <= (today - datetime.date.fromisoformat(r["finale_date"])).days < 14)]
print(" ".join(f"--season {i}" for i in ids))
PY
)
[ -n "$recent" ] && uv run drag-race-scrape fetch --refresh $recent
uv run drag-race-scrape fetch
step=build;  uv run drag-race-scrape build
step=audit;  uv run python analysis/audit.py
step=models; uv run --group analysis python analysis/placement_model.py >/dev/null
             uv run --group analysis python analysis/season_sim.py >/dev/null   # after placement_model
             uv run --group analysis python analysis/challenge_model.py >/dev/null
             uv run --group analysis python analysis/fame_model.py >/dev/null   # network: pageviews, cached 30 days
             uv run --group analysis python analysis/lipsync_model.py >/dev/null
             uv run --group analysis python analysis/lipsync_extras.py >/dev/null   # after lipsync_model
step=export; uv run python dashboard/export.py >/dev/null
step=tests;  uv run pytest -q

step=diff
changed=$(python3 - <<'PY'
import json, subprocess, pathlib
out = []
for p in sorted(pathlib.Path("web/data").glob("*.json")):
    try:
        old = json.loads(subprocess.run(["git", "show", f"HEAD:{p}"], capture_output=True, text=True, check=True).stdout)["rows"]
    except Exception:
        old = None
    new = json.loads(p.read_text())["rows"]
    key = lambda rows: sorted(json.dumps(r, sort_keys=True) for r in rows) if isinstance(rows, list) else rows
    if p.name != "downloads.json" and key(old) != key(new):   # row order alone is not a change
        out.append(p.stem)
print(" ".join(out))
PY
)
if [ -z "$changed" ]; then echo "no data changed"; exit 0; fi
if [ -n "${DRY_RUN:-}" ]; then echo "dry run: data changed in $changed; not committing"; exit 0; fi

step=commit
seasons=$(python3 -c "import json;print(', '.join(r['label'] for r in json.load(open('web/data/seasons.json'))['rows'] if r['airing']))")
echo "- $(date +%F) scheduled refresh: data changed in ${changed}. Airing: ${seasons:-none}." >> docs/log.md
git checkout -q -B "$BRANCH"
git add web docs/log.md
git commit -q -m "Scheduled refresh $(date +%F): ${changed}

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
step=push
git push -q -f origin "$BRANCH"
step=pr
if ! gh pr view "$BRANCH" --json state --jq .state 2>/dev/null | grep -q OPEN; then
  gh pr create --base main --head "$BRANCH" --title "Scheduled data refresh" --body "Opened by the daily refresh on the build machine (scripts/refresh.sh). Data changed in: ${changed}.

Seasons airing: ${seasons:-none}. Tests, the audit and the models all ran before this was pushed. Merging publishes the site.

🤖 Generated with [Claude Code](https://claude.com/claude-code)" >/dev/null
else
  gh pr comment "$BRANCH" --body "Updated $(date +%F): data changed in ${changed}." >/dev/null
fi
echo "pushed $BRANCH: $changed"
