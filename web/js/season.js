// Seasons tab: one season. Facts, the track-record grid, every queen's numbers, every lip
// sync. The frontrunner chart is drawn by models.js.

(function () {
  dash.draw('season-select', (sel) => {
    // every season, hidden ones too (marked): choosing one shows the spoiler gate
    const s = dash.raw('seasons');
    const hidden = drHidden();
    if (s.status !== 'ok' || !hidden) { sel.replaceChildren(); return; }
    const key = [...hidden].join(' ');
    if (!sel.options.length || sel._key !== key) {
      sel._key = key;
      const groups = d3.groups(s.data, (r) => r.franchise);
      sel.replaceChildren(...groups.map(([franchise, rows]) => {
        const g = document.createElement('optgroup'); g.label = franchise;
        rows.forEach((r) => {
          const note = hidden.has(r.season_id) ? ` (${r.airing ? 'airing' : 'just ended'}, hidden)` : r.airing ? ' (airing)' : '';
          g.append(new Option(r.number && (r.format === 'main' || rows.length > 1) ? `Season ${r.number}${note}` : `${franchise}${note}`, r.season_id));
        });
        return g;
      }));
      sel.onchange = () => dash.setParams({ season: sel.value });
    }
    const p = dash.params().season;
    sel.value = p && hidden.has(p) ? p : drSeason();
  });

  const season = () => drBy('seasons', 'season_id').get(drSeason());

  dash.draw('season-caption', (el) => {
    const r = season();
    if (!r) { el.textContent = ''; return; }
    const parts = [drFranchiseLink(r.franchise_id, `All ${r.franchise} seasons`),
      ` · ${r.year} · ${r.n_queens} queens · ${r.n_episodes} episodes` + (r.airing ? ' · still airing' : '')];
    if (dash.params().tab !== 'whatif' && r.franchise_id !== 'cl') parts.push(' · ', drLink('Play this season ▶', { tab: 'whatif', season: r.season_id }));
    el.replaceChildren(...parts);
  });

  dash.draw('season-tiles', (el) => {
    const r = season();
    if (!r) { el.replaceChildren(); return; }
    const d = (x) => (x ? new Date(x).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) : '…');
    drTiles(el, [
      ['Winner', r.winner ? drQueenLink(r.winner_id, r.winner) : 'Still airing', r.winner ? 'gold' : null],
      ['Runner-up', r.runner_up || '–', r.runner_up ? 'silver' : null],
      ['Miss Congeniality', r.miss_congeniality ? drNoted(r.miss_congeniality, r.miss_congeniality_note) : '–'],
      ['Aired', `${d(r.premiere_date)} – ${d(r.finale_date)}`],
      ['Lip syncs', `${r.n_lipsyncs}${r.n_ties ? ` (${r.n_ties} tied)` : ''}`],
    ]);
  });

  dash.draw('season-missc-note', (el) => {
    const r = season();
    // emptied, not hidden: the runtime doesn't draw inside [hidden]; CSS hides it when empty
    el.textContent = r && r.miss_congeniality && r.miss_congeniality_note ? `† Miss Congeniality: ${r.miss_congeniality_note}` : '';
  });

  dash.draw('track-grid', (el) => {
    const d = dash.data('track_records');
    drMessage(el, d.status, 'The track records');
    const sid = drSeason();
    if (d.status !== 'ok' || !sid) { el.querySelectorAll('svg').forEach((n) => n.remove()); return; }
    const rows = drGroup('track_records', 'season_id').get(sid) || [];
    const groups = d3.groups(rows, (r) => r.queen_id).map(([, rs]) => ({ label: rs[0].queen, side: rs[0].final_rank == null ? '–' : String(Math.round(rs[0].final_rank)), rank: rs[0].final_rank, rs }))
      .sort((a, b) => (a.rank ?? 99) - (b.rank ?? 99) || d3.max(b.rs, (r) => +r.episode) - d3.max(a.rs, (r) => +r.episode));
    drGrid(el, groups, `Track record grid for ${drSeasonLabel(sid)}: one row per queen in final order, one column per episode, coloured by placement.`);
  });

  dash.draw('season-queens', (table) => {
    const st = drReady('season_records');
    drMessage(table.parentElement, st, 'The queens');
    if (st !== 'ok') { table.replaceChildren(); return; }
    const rows = drGroup('season_records', 'season_id').get(drSeason()) || [];
    drTable(table, rows, [
      { key: 'final_rank', label: 'Place', num: true, cell: (r) => (r.final_rank == null ? '–' : String(Math.round(r.final_rank))) },
      { key: 'name', label: 'Queen', cell: (r) => {
        // her face (gold ring for this season's winner), then her name
        const wrap = document.createElement('span'); wrap.className = 'dr-with-face';
        const span = document.createElement('span'); span.append(drQueenLink(r.queen_id, r.name));
        wrap.append(drPortrait(r.queen_id, r.name, 'sm', { gold: !!r.is_winner }), span);
        if (r.miss_congeniality) {
          const b = document.createElement('span'); b.className = 'dr-badge';
          b.append(drNoted('Miss Congeniality', (season() || {}).miss_congeniality_note)); span.append(' ', b);
        }
        return wrap;
      } },
      { key: 'wins', label: 'Wins', num: true }, { key: 'highs', label: 'Highs', num: true },
      { key: 'safes', label: 'Safe', num: true }, { key: 'lows', label: 'Lows', num: true },
      { key: 'bottoms', label: 'Bottoms', num: true },
      { key: 'ls_won', label: 'Lip syncs', num: true, cell: (r) => `${r.ls_won}–${r.ls_lost}` },
      { key: 'age', label: 'Age', num: true },
    ], { sort: 'final_rank', dir: 1 });
  });

  dash.draw('season-lipsyncs', (table) => {
    const st = drReady('lipsyncs');
    drMessage(table.parentElement, st, 'The lip syncs');
    if (st !== 'ok') { table.replaceChildren(); return; }
    const rows = drGroup('lipsyncs', 'season_id').get(drSeason()) || [];
    drTable(table, rows, [
      { key: 'episode', label: 'Ep.', num: true },
      { key: 'song', label: 'Song', cell: (l) => (l.song ? `${l.song}${l.artist ? ` — ${l.artist}` : ''}` : '–') },
      { key: 'queens', label: 'Queens', nosort: true, cell: (l) => {
        const span = document.createElement('span');
        (l.queens || []).filter((q) => q.name).forEach((q, i) => {
          if (i) span.append(' vs. ');
          const a = drQueenLink(q.queen_id, q.name);
          const strong = ['won', 'tie_won'].includes(q.result);
          if (strong) { const b = document.createElement('b'); b.append(a); span.append(b); } else span.append(a);
          const r = document.createElement('span'); r.className = 'dr-muted'; r.textContent = ` (${drLipsyncResult(q)})`; span.append(r);
        });
        return span;
      } },
    ], { sort: 'episode', dir: 1, empty: 'No lip syncs recorded.' });
  });
})();
