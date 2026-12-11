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
      input.addEventListener('keydown', (e) => { if (e.key === 'Enter') { clearTimeout(input._t); find(input.value); pick(); } });
      // anything typed is also a description: "won 4 challenges and lip synced to Britney"
      const find = (v) => { if ((dash.params().find || '') !== v.trim()) dash.setParams({ find: v.trim() || null }); };
      input.addEventListener('input', () => { clearTimeout(input._t); input._t = setTimeout(() => find(input.value), 300); });
    }
    const f = dash.params().find || '';
    if (f) { if (document.activeElement !== input && input.value !== f) input.value = f; input._for = null; return; }
    const q = drBy('careers', 'queen_id').get(drQueen());
    if (q && input._for !== q.queen_id) { input.value = ''; input.placeholder = `Search ${drFmt(c.data.length)} queens, or describe one…`; input._for = q.queen_id; }
  });

  // ---------- describe a queen, find her (ask-engine.js): conditions as chips, the matches as cards
  const EXAMPLES = ['won 4 challenges and lip synced to Britney', 'runner-up on All Stars', 'never in the bottom on UK',
    'Miss Congeniality who came back', 'sent Vanjie home', 'in 3 franchises'];
  let askIdx = null, askKey = null;
  const off = { find: null, ids: new Set() };
  const askIndex = () => {
    const ids = ['careers', 'season_records', 'lipsyncs', 'seasons'];
    if (drReady(...ids) !== 'ok') return null;
    const key = ids.map((id) => dash.data(id).data);
    if (!askIdx || key.some((d, i) => d !== askKey[i])) {
      askIdx = drAsk.index({ careers: key[0], records: key[1], lipsyncs: key[2], seasons: key[3] }); askKey = key;
    }
    return askIdx;
  };
  const make = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };

  dash.draw('queen-find', (el) => {
    const f = (dash.params().find || '').trim();
    el.replaceChildren();
    el.closest('.dr-panel').classList.toggle('dr-finding', !!f);   // the results replace the queen's page
    if (!f) {
      const p = make('p', 'dr-muted dr-find-try', 'Try: ');
      EXAMPLES.forEach((x, i) => {
        const a = drLink(x, { tab: 'queens', find: x }); p.append(i ? ' · ' : '', a);
      });
      el.append(p); return;
    }
    const idx = askIndex();
    if (!idx) { el.append(make('p', 'dr-muted', 'Loading…')); return; }
    if (off.find !== f) { off.find = f; off.ids = new Set(); }
    const q = drAsk.parse(f, idx);
    if (q.names.length) {
      el.append(make('p', 'dr-find-head', q.names.length === 1 ? 'One queen by that name:' : `${q.names.length} queens by that name:`));
      const list = make('div', 'dr-find-list');
      q.names.slice(0, 30).forEach((n) => { const card = make('div', 'dr-find-card'); card.append(drQueenFaced(n.id, n.name, 'md')); list.append(card); });
      el.append(list); return;
    }
    if (q.conds.length) {
      const chips = make('div', 'dr-find-chips');
      chips.append(make('span', 'dr-muted', 'Queens who'));
      q.conds.forEach((c) => {
        const b = make('button', 'dr-chip' + (off.ids.has(c.id) ? ' dr-chip-off' : ''));
        b.type = 'button'; b.setAttribute('aria-pressed', String(!off.ids.has(c.id)));
        b.append(make('span', null, c.text), make('span', 'dr-chip-x', off.ids.has(c.id) ? '+' : '×'));
        b.title = off.ids.has(c.id) ? 'Use this condition again' : 'Leave this condition out';
        b.onclick = () => { off.ids.has(c.id) ? off.ids.delete(c.id) : off.ids.add(c.id); dash.setParams({}); };
        chips.append(b);
      });
      el.append(chips);
    }
    if (q.unknown.length) {
      const p = make('p', 'dr-find-unknown');
      p.append('Not understood, so left out: ', make('q', null, q.unknown.join(' ')));
      el.append(p);
    }
    if (!q.conds.length) {
      el.append(make('p', 'dr-muted', 'No queen by that name, and nothing I can search for. Try a name, or something like “won 3 challenges on UK”.'));
      return;
    }
    const hits = drAsk.run(q.conds, idx, { off: off.ids });
    const all = el._all === f;
    el.append(make('p', 'dr-find-head', hits.length ? `${drFmt(hits.length)} ${hits.length === 1 ? 'queen' : 'queens'}` : 'No queen matches all of these.'));
    const list = make('div', 'dr-find-list');
    hits.slice(0, all ? hits.length : 24).forEach((h) => {
      const card = make('div', 'dr-find-card');
      card.append(drQueenFaced(h.queen.id, h.queen.name, 'md'));
      const why = make('div', 'dr-find-why dr-muted');
      why.textContent = h.recs.map((r) => `${drSeasonTag(r.season_id)}: ${drRankText(r.rank)}`).join(' · ');
      if (h.hits.length) {
        const ls = make('div', 'dr-find-why dr-muted');
        ls.textContent = h.hits.slice(0, 3).map((l) => `“${l.song}” (${drSeasonTag(l.season_id)}, ${l.result || 'no result'})`).join(' · ') + (h.hits.length > 3 ? ` +${h.hits.length - 3}` : '');
        card.querySelector('.dr-with-face > span:last-child').append(why, ls);
      } else card.querySelector('.dr-with-face > span:last-child').append(why);
      list.append(card);
    });
    el.append(list);
    if (hits.length > 24) {
      const b = make('button', 'dash-select dr-find-more', all ? 'Show fewer' : `Show all ${drFmt(hits.length)}`);
      b.type = 'button'; b.onclick = () => { el._all = all ? null : f; dash.setParams({}); };
      el.append(b);
    }
    el.append(make('p', 'dr-muted dr-find-note', 'Read by fixed rules, not AI: each condition above is what was understood. Counts add up the seasons named (or all of them); a plain number means exactly that many.'));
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
