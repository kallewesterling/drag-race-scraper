// Queens tab: find a queen; her seasons, track records and lip syncs; the queens with the
// most seasons.

(function () {
  const f2 = d3.format('+.2f');

  dash.draw('queen-search', (input) => {
    const c = dash.data('careers');
    if (c.status !== 'ok') return;
    const list = document.getElementById(input.getAttribute('list'));
    if (list && !list.options.length) {
      list.replaceChildren(...[...c.data].sort((a, b) => a.name.localeCompare(b.name)).map((r) => new Option(r.name)));
      const pick = () => {
        const v = input.value.trim().toLowerCase();
        const hit = c.data.find((r) => r.name.toLowerCase() === v);
        if (hit) { dash.go({ tab: 'queens', queen: hit.queen_id }); input.blur(); }
      };
      input.addEventListener('change', pick);
      input.addEventListener('keydown', (e) => { if (e.key === 'Enter') pick(); });
    }
    const q = drBy('careers', 'queen_id').get(drQueen());
    if (q && input._for !== q.queen_id) { input.value = ''; input.placeholder = `Search ${drFmt(c.data.length)} queens…`; input._for = q.queen_id; }
  });

  const queen = () => drBy('careers', 'queen_id').get(drQueen());
  const records = () => drGroup('season_records', 'queen_id').get(drQueen()) || [];

  dash.draw('queen-name', (el) => {
    const q = queen();
    el.textContent = q ? q.name : '';
  });

  dash.draw('queen-portrait', (el) => {
    const q = queen();
    if (!q) { el.replaceChildren(); return; }
    el.replaceChildren(drPortrait(q.queen_id, q.name, 'lg'));
  });

  dash.draw('queen-photo-credit', (el) => {
    const q = queen();
    const c = q && drPhotoCredit(q.queen_id);
    if (c) el.replaceChildren(c); else el.replaceChildren();
  });

  dash.draw('queen-caption', (el) => {
    const q = queen();
    if (!q || dash.data('season_records').status !== 'ok') { el.textContent = ''; return; }
    const sBy = drBy('seasons', 'season_id');
    const fr = [...new Map(records().map((r) => sBy.get(r.season_id)).filter(Boolean).map((s) => [s.franchise_id, s])).values()];
    el.replaceChildren(`${q.n_seasons} season${q.n_seasons > 1 ? 's' : ''} in `);
    fr.forEach((s, i) => { if (i) el.append(i === fr.length - 1 ? ' and ' : ', '); el.append(drFranchiseLink(s.franchise_id, s.franchise)); });
  });

  dash.draw('queen-tiles', (el) => {
    const q = queen();
    if (!q) { el.replaceChildren(); return; }
    const rs = records();
    drTiles(el, [
      ['Seasons', q.n_seasons], ['Titles', q.n_titles, q.n_titles ? 'gold' : null], ['Best placement', drRankText(q.best_rank), drMetal(q.best_rank)],
      ['Challenge wins', q.challenge_wins], ['Times in the bottom', d3.sum(rs, (r) => r.bottoms)],
      ['Lip syncs won–lost', `${q.lipsync_wins}–${q.lipsync_losses}`],
    ]);
  });

  dash.draw('queen-seasons', (table) => {
    const st = drReady('season_records', 'seasons');
    drMessage(table.parentElement, st, 'Her seasons');
    if (st !== 'ok') { table.replaceChildren(); return; }
    const sBy = drBy('seasons', 'season_id');
    drTable(table, records(), [
      { key: 'season_id', label: 'Season', cell: (r) => drSeasonLink(r.season_id), sortValue: (r) => sBy.get(r.season_id).premiere_date },
      { key: 'final_rank', label: 'Placed', num: true, cell: (r) => drRankText(r.final_rank) },
      { key: 'wins', label: 'Wins', num: true }, { key: 'highs', label: 'Highs', num: true },
      { key: 'safes', label: 'Safe', num: true }, { key: 'lows', label: 'Lows', num: true },
      { key: 'bottoms', label: 'Bottoms', num: true },
      { key: 'ls_won', label: 'Lip syncs', num: true, cell: (r) => `${r.ls_won}–${r.ls_lost}` },
      { key: 'age', label: 'Age', num: true },
    ], { sort: 'season_id', dir: 1 });
  });

  dash.draw('queen-grid', (el) => {
    const st = drReady('track_records', 'season_records');
    drMessage(el, st, 'Her track records');
    if (st !== 'ok') { el.querySelectorAll('svg').forEach((n) => n.remove()); return; }
    const mine = (drGroup('track_records', 'queen_id').get(drQueen()) || []);
    const groups = records().map((r) => ({ label: drSeasonLabel(r.season_id), side: r.final_rank == null ? '–' : String(Math.round(r.final_rank)),
      rs: mine.filter((t) => t.season_id === r.season_id) })).filter((g) => g.rs.length);
    drGrid(el, groups, `Track records of ${(queen() || {}).name}: one row per season, one column per episode, coloured by placement.`);
  });

  dash.draw('queen-lipsyncs', (table) => {
    const st = drReady('lipsyncs');
    drMessage(table.parentElement, st, 'Her lip syncs');
    if (st !== 'ok') { table.replaceChildren(); return; }
    const qid = drQueen();
    const sBy = drBy('seasons', 'season_id');
    const rows = dash.data('lipsyncs').data.filter((l) => (l.queens || []).some((q) => q.queen_id === qid)).map((l) => ({
      ...l, me: l.queens.find((q) => q.queen_id === qid), others: l.queens.filter((q) => q.queen_id !== qid && q.name), date: (sBy.get(l.season_id) || {}).premiere_date,
    }));
    drTable(table, rows, [
      { key: 'date', label: 'Season', cell: (l) => drSeasonLink(l.season_id) },
      { key: 'episode', label: 'Ep.', num: true },
      { key: 'song', label: 'Song', cell: (l) => (l.song ? `${l.song}${l.artist ? ` — ${l.artist}` : ''}` : '–') },
      { key: 'others', label: 'Against', nosort: true, cell: (l) => {
        const span = document.createElement('span');
        l.others.forEach((q, i) => { if (i) span.append(', '); span.append(drQueenLink(q.queen_id, q.name)); });
        if (!l.others.length) span.textContent = '–';
        return span;
      } },
      { key: 'result', label: 'Result', sortValue: (l) => l.me.result, cell: (l) => drLipsyncResult(l.me) },
    ], { sort: 'date', dir: 1, empty: 'She never lip synced.' });
  });

  dash.draw('queen-strength', (el) => {
    const r = drBy('lipsync_ratings', 'queen_id').get(drQueen());
    if (!r || !(r.ranked === true || r.ranked === 'true')) {
      el.textContent = r ? 'Too few decided lip syncs (fewer than four) for a strength estimate.' : '';
      return;
    }
    el.textContent = `Estimated lip sync strength ${f2(r.rating)} (95% interval ${f2(r.lo)} to ${f2(r.hi)}), on a scale where 0 is an average queen. `
      + 'Like every queen’s, the interval includes 0: the model finds no clear lip sync talent (see Models).';
  });

  dash.draw('careers-body', (table) => {
    const st = drReady('careers');
    drMessage(table.parentElement, st, 'The careers');
    if (st !== 'ok') { table.replaceChildren(); return; }
    drTable(table, dash.data('careers').data.filter((r) => r.n_seasons > 1), [
      { key: 'name', label: 'Queen', cell: (r) => drQueenFaced(r.queen_id, r.name) },
      { key: 'n_seasons', label: 'Seasons', num: true }, { key: 'n_franchises', label: 'Franchises', num: true },
      { key: 'n_titles', label: 'Titles', num: true },
      { key: 'best_rank', label: 'Best', num: true, cell: (r) => drRankText(r.best_rank) },
      { key: 'challenge_wins', label: 'Wins', num: true },
      { key: 'lipsync_wins', label: 'Lip syncs won', num: true }, { key: 'lipsync_losses', label: 'Lost', num: true },
    ], { sort: 'n_seasons', dir: -1, limit: 50 });
  });
})();
