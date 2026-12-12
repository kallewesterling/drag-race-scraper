// Queens tab: find a queen; her seasons, track records and lip syncs; the queens with the
// most seasons.

(function () {
  const f2 = d3.format('+.2f');

  dash.draw('queen-search', (input) => {
    const c = dash.data('careers');
    if (c.status !== 'ok') return;
    if (!input._wired) { input._wired = true; wireSearch(input, c.data); }
    const f = dash.params().find || '';
    if (f) { if (document.activeElement !== input && input.value !== f) input.value = f; input._for = null; return; }
    const q = drBy('careers', 'queen_id').get(drQueen());
    if (q && input._for !== q.queen_id) { input.value = ''; input.placeholder = `Search ${drFmt(c.data.length)} queens, or ask a question…`; input._for = q.queen_id; }
  });

  // the search box: a queen's name opens her page; anything else is a question (?find=). As you
  // type, a list suggests queens and questions the search understands (drAsk.suggest).
  function wireSearch(input, careers) {
    const list = document.getElementById('queen-suggest');
    let items = []; let active = -1; let timer = null; let head = null;
    const seed = Math.floor(Math.random() * 2 ** 31);   // the empty box's questions change each visit
    const find = (v) => { if ((dash.params().find || '') !== v.trim()) dash.setParams({ find: v.trim() || null }); };
    const byName = (v) => careers.find((r) => r.name.toLowerCase() === v.trim().toLowerCase());
    const close = () => { clearTimeout(timer); items = []; active = -1; render(); };
    const render = () => {
      const h = head && items.length ? [Object.assign(make('li', 'dr-suggest-head', head), { role: 'presentation' })] : [];
      h.forEach((x) => x.setAttribute('role', 'presentation'));
      list.replaceChildren(...h, ...items.map((x, i) => {
        const li = make('li', 'dr-suggest-item'); li.id = `queen-suggest-${i}`; li.setAttribute('role', 'option');
        li.setAttribute('aria-selected', String(i === active));
        if (x.kind === 'queen') li.append(drPortrait(x.queen.id, x.queen.name, 'sm'), make('span', 'dr-suggest-text', x.queen.name), make('span', 'dr-suggest-hint', 'her page'));
        else li.append(make('span', 'dr-suggest-ask', '?'), make('span', 'dr-suggest-text', x.text), make('span', 'dr-suggest-hint', x.ranked ? 'ranked' : x.n == null ? 'answer' : `${drFmt(x.n)} ${x.n === 1 ? 'queen' : 'queens'}`));
        li.addEventListener('mousedown', (e) => e.preventDefault());   // keep the focus in the box
        li.addEventListener('click', () => choose(i));
        return li;
      }));
      list.hidden = !items.length;
      input.setAttribute('aria-expanded', String(!!items.length));
      if (active >= 0) { input.setAttribute('aria-activedescendant', `queen-suggest-${active}`); document.getElementById(`queen-suggest-${active}`).scrollIntoView({ block: 'nearest' }); }
      else input.removeAttribute('aria-activedescendant');
    };
    const update = () => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        if (document.activeElement !== input) return;
        const idx = askIndex();
        if (!idx) { update(); return; }   // the datasets are still loading (askIndex asked for them)
        items = drAsk.suggest(input.value, idx, { seed });
        head = input.value.trim() ? null : 'Try asking';
        active = -1; render();
      }, 120);
    };
    const choose = (i) => {
      const x = items[i]; if (!x) return;
      clearTimeout(input._t); close();
      if (x.kind === 'queen') { input.value = ''; dash.go({ tab: 'queens', queen: x.queen.id }); input.blur(); return; }
      input.value = x.text; find(x.text);
    };
    input.addEventListener('input', () => { clearTimeout(input._t); input._t = setTimeout(() => find(input.value), 300); update(); });
    input.addEventListener('focus', update);
    input.addEventListener('blur', () => { clearTimeout(timer); setTimeout(close, 100); });
    input.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        if (!items.length) { update(); return; }
        e.preventDefault();
        active = e.key === 'ArrowDown' ? (active + 1) % items.length : (active <= 0 ? items.length - 1 : active - 1);
        render();
      } else if (e.key === 'Enter') {
        if (active >= 0) { e.preventDefault(); choose(active); return; }
        clearTimeout(input._t); close();
        const hit = byName(input.value);
        if (hit) { input.value = ''; dash.go({ tab: 'queens', queen: hit.queen_id }); input.blur(); } else find(input.value);
      } else if (e.key === 'Escape' && items.length) { e.preventDefault(); close(); }
    });
  }

  // ---------- describe a queen, find her (ask-engine.js): conditions as chips, the matches as cards
  const EXAMPLES = ['Who won the most challenges?', 'won Snatch Game and won the season', 'How did Jinkx do in Snatch Game?',
    'won 3 challenges in a row', 'the youngest winner', 'queens from Texas', 'won a lip sync against a winner', 'who did Bob send home?'];
  const EP_SAY = { win: 'won', winner: 'won the season', high: 'high', safe: 'safe', low: 'low', bottom: 'bottom', eliminated: 'went home',
    runner_up: 'runner-up', quit: 'quit', withdrew: 'withdrew', disqualified: 'disqualified', returned: 'came back', returned_lost: 'tried to come back' };
  let askIdx = null, askKey = null;
  const off = { find: null, ids: new Set() };
  const askIndex = () => {
    const ids = ['careers', 'season_records', 'lipsyncs', 'seasons', 'track_records', 'episodes'];
    if (drReady(...ids) !== 'ok') return null;
    const key = ids.map((id) => dash.data(id).data);
    if (!askIdx || key.some((d, i) => d !== askKey[i])) {
      askIdx = drAsk.index({ careers: key[0], records: key[1], lipsyncs: key[2], seasons: key[3], track: key[4], episodes: key[5] }); askKey = key;
    }
    return askIdx;
  };
  const make = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };

  dash.draw('queen-find', (el) => {
    const f = (dash.params().find || '').trim();
    el.replaceChildren();
    el.closest('.dr-panel').classList.toggle('dr-searching', !!f);   // the results replace the queen's page
    if (!f) {
      const p = make('p', 'dr-muted dr-find-try', 'Ask, for example: ');
      EXAMPLES.forEach((x, i) => {
        const a = drLink(x, { tab: 'queens', find: x }); p.append(i ? ' · ' : '', a);
      });
      el.append(p); return;
    }
    const idx = askIndex();
    if (!idx) { el.append(make('p', 'dr-muted', 'Loading…')); return; }
    if (off.find !== f) { off.find = f; off.ids = new Set(); }
    const q = drAsk.parse(f, idx);
    // the answer in words, queens named as links
    const say = (parts) => {
      if (!parts.length) return;
      const p = make('p', 'dr-find-answer');
      parts.forEach((x) => p.append(typeof x === 'string' ? x : drQueenLink(x.queen.id, x.queen.name)));
      el.append(p);
    };
    const card = (id, name) => { const c = make('div', 'dr-find-card'); c.append(drQueenFaced(id, name, 'md')); return c; };
    if (q.fixed.length) {
      const p = make('p', 'dr-find-unknown');
      p.append('Read ', ...q.fixed.flatMap((x, i) => [i ? ', ' : '', make('q', null, x.from), ` as ${x.to}`]), '.');
      el.append(p);
    }
    if (q.about) {   // a question about one queen: the answer, her card, her page
      say(drAsk.answer(q, [], idx));
      const me = idx.Q.get(q.about.id); const c = card(me.id, me.name);
      c.querySelector('.dr-with-face > span:last-child').append(make('div', 'dr-find-why dr-muted', me.recs.map((r) => `${drSeasonTag(r.season_id)}: ${drRankText(r.rank)}`).join(' · ')));
      const list = make('div', 'dr-find-list'); list.append(c); el.append(list);
      el.append(drLink('Open her page', { tab: 'queens', queen: q.about.id }, 'dr-find-more'));
      return;
    }
    if (q.names.length) {
      el.append(make('p', 'dr-find-head', q.names.length === 1 ? 'One queen by that name:' : `${q.names.length} queens by that name:`));
      const list = make('div', 'dr-find-list');
      q.names.slice(0, 30).forEach((n) => list.append(card(n.id, n.name)));
      el.append(list); return;
    }
    const hits = q.conds.length || q.sort ? drAsk.run(q.conds, idx, { off: off.ids, sort: q.sort }) : [];
    if (q.conds.length || q.sort) say(drAsk.answer(q, hits, idx, { off: off.ids }));
    if (q.conds.length || q.sort) {
      const chips = make('div', 'dr-find-chips');
      chips.append(make('span', 'dr-muted', 'Read as: queens who'));
      q.conds.forEach((c) => {
        const b = make('button', 'dr-chip' + (off.ids.has(c.id) ? ' dr-chip-off' : ''));
        b.type = 'button'; b.setAttribute('aria-pressed', String(!off.ids.has(c.id)));
        b.append(make('span', null, c.text), make('span', 'dr-chip-x', off.ids.has(c.id) ? '+' : '×'));
        b.title = off.ids.has(c.id) ? 'Use this condition again' : 'Leave this condition out';
        b.onclick = () => { off.ids.has(c.id) ? off.ids.delete(c.id) : off.ids.add(c.id); dash.setParams({}); };
        chips.append(b);
      });
      if (q.sort) chips.append(make('span', 'dr-chip dr-chip-sort', `ranked by ${q.sort.text}`));
      el.append(chips);
    }
    if (q.unknown.length) {
      const p = make('p', 'dr-find-unknown');
      p.append('Not understood, so left out: ', make('q', null, q.unknown.join(' ')));
      el.append(p);
    }
    if (!q.conds.length && !q.sort) {
      el.append(make('p', 'dr-muted', 'No queen by that name, and nothing I can search for. Try a name, or a question like “who won the most challenges on UK?”'));
      return;
    }
    const all = el._all === f;
    const unit = q.sort ? q.sort.text.replace(/^the (most|fewest|oldest|youngest|most recent|first) ?/, '') : '';
    const list = make('div', 'dr-find-list');
    let place = 0;   // tied queens share a place: #2, #2, #2, #5
    hits.slice(0, all ? hits.length : 24).forEach((h, i) => {
      if (!i || h.value !== hits[i - 1].value) place = i + 1;
      const c = card(h.queen.id, h.queen.name);
      const body = c.querySelector('.dr-with-face > span:last-child');
      if (q.sort && q.sort.f !== 'date') {
        body.append(make('div', 'dr-find-value', q.sort.f === 'age' ? `#${place} · aged ${h.value}` : `#${place} · ${drFmt(h.value)} ${unit}`));
      }
      const why = make('div', 'dr-find-why dr-muted');
      why.textContent = h.recs.map((r) => `${drSeasonTag(r.season_id)}: ${drRankText(r.rank)}`).join(' · ');
      body.append(why);
      if (h.eps && h.eps.length) {   // the episodes that matched: "“Snatch Game” (US 5, ep 5): won"
        const ep = make('div', 'dr-find-why dr-muted');
        ep.textContent = h.eps.slice(0, 3).map((e) => `${e.ep && e.ep.title ? `“${e.ep.title}” ` : ''}(${drSeasonTag(e.season_id)}, ep ${e.episode}): ${EP_SAY[e.pl] || e.pl}`).join(' · ') + (h.eps.length > 3 ? ` +${h.eps.length - 3}` : '');
        body.append(ep);
      }
      if (h.hits.length) {
        const ls = make('div', 'dr-find-why dr-muted');
        ls.textContent = h.hits.slice(0, 3).map((l) => `“${l.song}” (${drSeasonTag(l.season_id)}, ${l.result || 'no result'})`).join(' · ') + (h.hits.length > 3 ? ` +${h.hits.length - 3}` : '');
        body.append(ls);
      }
      list.append(c);
    });
    el.append(list);
    if (hits.length > 24) {
      const b = make('button', 'dash-select dr-find-more', all ? 'Show fewer' : `Show all ${drFmt(hits.length)}`);
      b.type = 'button'; b.onclick = () => { el._all = all ? null : f; dash.setParams({}); };
      el.append(b);
    }
    el.append(make('p', 'dr-muted dr-find-note', 'Answered by fixed rules from the data, not by AI: the chips show how the question was read, and you can switch any of them off. Counts add up the seasons named (or all of them); a plain number means exactly that many.' +
      (q.conds.some((c) => c.spec && c.spec.type) || (q.sort && q.sort.f.startsWith('ep:')) ? ' Kinds of challenge (Snatch Game, Rusical, ball…) are read from each challenge’s description by keywords, so a few may be off: the episode titles on the cards show which were counted.' : '')));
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
