// Franchises tab: one franchise across its seasons. Its records and songs use the shared
// draws in overview.js (with data-scope="franchise").

(function () {
  const pct = drPct;
  const kinds = [['main', 'Main franchises'], ['all_stars', 'All Stars'], ['versus', 'Versus']];

  dash.draw('franchise-select', (sel) => {
    const s = dash.data('seasons');
    if (s.status !== 'ok') { sel.replaceChildren(); return; }
    if (!sel.options.length) {
      const fr = d3.groups(s.data, (r) => r.franchise_id).map(([fid, rs]) => ({ fid, name: rs[0].franchise, format: rs[0].format, n: rs.length }));
      sel.replaceChildren(...kinds.map(([k, label]) => {
        const g = document.createElement('optgroup'); g.label = label;
        fr.filter((f) => f.format === k).sort((a, b) => a.name.localeCompare(b.name))
          .forEach((f) => g.append(new Option(`${f.name} (${f.n} season${f.n > 1 ? 's' : ''})`, f.fid)));
        return g;
      }));
      sel.onchange = () => dash.setParams({ franchise: sel.value });
    }
    sel.value = drFranchise();
  });

  const seasonsOf = () => {
    const d = dash.data('season_stats');
    if (d.status !== 'ok') return null;
    const fid = drFranchise();
    return d.data.filter((s) => s.franchise_id === fid);
  };

  dash.draw('franchise-tiles', (el) => {
    const ss = seasonsOf();
    if (!ss || !ss.length) { el.replaceChildren(); return; }
    const recs = dash.data('season_records');
    const ids = new Set(ss.map((s) => s.season_id));
    const queens = recs.status === 'ok' ? new Set(recs.data.filter((r) => ids.has(r.season_id)).map((r) => r.queen_id)).size : null;
    const first = d3.min(ss, (s) => s.year), last = d3.max(ss, (s) => s.year);
    const nls = d3.sum(ss, (s) => s.n_lipsyncs);
    drTiles(el, [
      ['Seasons', ss.length], ['Years', first === last ? String(first) : `${first}–${last}`], ['Queens', queens],
      ['Episodes', d3.sum(ss, (s) => s.n_episodes)], ['Lip syncs', nls], ['Ended in a tie', nls ? pct(d3.sum(ss, (s) => s.n_ties) / nls) : '–'],
    ]);
  });

  dash.draw('franchise-seasons', (table) => {
    const ss = seasonsOf();
    drMessage(table.parentElement, drReady('season_stats'), 'The seasons');
    if (!ss) { table.replaceChildren(); return; }
    drTable(table, ss, [
      { key: 'premiere_date', label: 'Season', cell: (s) => drSeasonLink(s.season_id, true) },
      { key: 'year', label: 'Year', num: true, cell: (s) => String(s.year) },
      { key: 'n_queens', label: 'Queens', num: true },
      { key: 'n_episodes', label: 'Episodes', num: true },
      { key: 'winner', label: 'Winner', cell: (s) => (s.winner ? drQueenLink(s.winner_id, s.winner) : (s.airing ? 'airing' : '–')) },
      { key: 'runner_up', label: 'Runner-up' },
      { key: 'miss_congeniality', label: 'Miss Congeniality', cell: (s) => (s.miss_congeniality ? drNoted(s.miss_congeniality, s.miss_congeniality_note) : '–') },
      { key: 'winner_wins', label: 'Winner’s wins', num: true },
      { key: 'winner_bottoms', label: 'Winner’s bottoms', num: true },
      { key: 'n_lipsyncs', label: 'Lip syncs', num: true },
      { key: 'n_ties', label: 'Ties', num: true },
      { key: 'favourite_share', label: 'Winner favourite from', num: true,
        cell: (s) => (s.favourite_from === undefined ? '–' : s.favourite_from == null ? 'finale' : `ep. ${s.favourite_from}`) },
    ], { sort: 'premiere_date', dir: 1 });
  });

  dash.draw('franchise-missc-note', (el) => {
    const noted = (seasonsOf() || []).filter((s) => s.miss_congeniality && s.miss_congeniality_note);
    el.replaceChildren(...noted.map((s) => {
      const p = document.createElement('p'); p.textContent = `† ${s.label}: ${s.miss_congeniality_note}`; return p;
    }));
  });

  // how each winner got there: her placements, counted
  const parts = ['win', 'high', 'safe', 'low', 'bottom'];
  const field = { win: 'wins', high: 'highs', safe: 'safes', low: 'lows', bottom: 'bottoms' };
  dash.draw('franchise-winners-legend', (el) => el.replaceChildren(...parts.map((p) => {
    const s = document.createElement('span'); const sw = document.createElement('i');
    sw.className = 'dr-swatch'; sw.style.background = drPlacement.fill(p);
    s.append(sw, document.createTextNode(drPlacement.label[p])); return s;
  })));
  dash.draw('franchise-winners', (el) => {
    el.querySelectorAll('svg, .dr-note').forEach((n) => n.remove());
    const ss = seasonsOf();
    drMessage(el, drReady('season_stats', 'season_records'), 'The winners');
    if (!ss || dash.data('season_records').status !== 'ok') return;
    const recs = drGroup('season_records', 'season_id');
    const rows = ss.map((s) => ({ s, w: (recs.get(s.season_id) || []).find((r) => r.is_winner) })).filter((r) => r.w);
    if (!rows.length) { const p = document.createElement('p'); p.className = 'dr-muted dr-note'; p.textContent = 'No winner yet.'; el.append(p); return; }
    const label = (r) => `${r.s.label.replace(r.s.franchise, '').trim() || r.s.label} · ${r.w.name}`;
    const probe = d3.select(el).append('svg').attr('width', 0).attr('height', 0);
    const lw = Math.min(260, d3.max(rows, (r) => probe.append('text').attr('class', 'dr-axis-label').text(label(r)).node().getComputedTextLength()) || 80);
    probe.remove();
    const W = el.clientWidth, narrow = W < 560; // on phones the labels go above the bars
    // each winner's face in a gold ring (her initials without a picture), between label and bars
    const fr = narrow ? 14 : 13, fw = 2 * fr + 8;
    const row = narrow ? 40 : 32, top = narrow ? 18 : 5, m = { t: 4, r: 12, b: 24, l: narrow ? fw : lw + 12 + fw }, H = m.t + rows.length * row + m.b;
    const total = (r) => d3.sum(parts, (p) => r.w[field[p]]);
    const x = d3.scaleLinear().domain([0, d3.max(rows, total)]).nice().range([m.l, W - m.r]);
    const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H).attr('role', 'img')
      .attr('aria-label', 'Stacked bars: for each season, how many times its winner won, was high, safe, low or in the bottom.');
    svg.append('g').attr('transform', `translate(0,${H - m.b})`).call(d3.axisBottom(x).ticks(Math.max(2, Math.floor(W / 80))).tickSizeOuter(0));
    const tip = drTip(el);
    const g = svg.append('g').selectAll('g').data(rows).join('g').attr('transform', (r, i) => `translate(0,${m.t + i * row})`);
    g.append('text').attr('class', 'dr-axis-label').attr('x', narrow ? m.l : m.l - fw - 4).attr('y', narrow ? 13 : row / 2 + 4)
      .attr('text-anchor', narrow ? 'start' : 'end').text(label);
    // the gold: a metallic gradient whose highlight sweeps across (not with reduced motion)
    const defs = svg.append('defs');
    const gold = defs.append('linearGradient').attr('id', 'dr-fw-gold').attr('x1', 0).attr('y1', 0).attr('x2', 1).attr('y2', 1);
    [[0, '#a87400'], [0.35, '#e8b830'], [0.5, '#fff3c4'], [0.65, '#e8b830'], [1, '#a87400']]
      .forEach(([o, c]) => gold.append('stop').attr('offset', o).attr('stop-color', c));
    if (!matchMedia('(prefers-reduced-motion: reduce)').matches) {
      gold.attr('gradientTransform', 'translate(0 0)').append('animateTransform').attr('attributeName', 'gradientTransform').attr('type', 'translate')
        .attr('values', '-1 -1; 1 1; 1 1').attr('keyTimes', '0; 0.45; 1').attr('dur', '4.5s').attr('repeatCount', 'indefinite');
      gold.attr('spreadMethod', 'reflect');
    }
    defs.append('clipPath').attr('id', 'dr-fw-clip').append('circle').attr('r', fr - 3);
    const fy = narrow ? row / 2 : row / 2;
    const face = g.append('g').attr('transform', `translate(${narrow ? fr + 1 : m.l - fr - 4},${fy})`);
    face.append('circle').attr('r', fr).attr('fill', 'url(#dr-fw-gold)');
    face.append('circle').attr('r', fr - 2.5).style('fill', 'var(--color-panel)');
    face.each(function (r) {
      const f = drFace(r.w.queen_id), sel = d3.select(this);
      if (f && f.thumb_url) {
        sel.append('image').attr('href', f.thumb_url).attr('clip-path', 'url(#dr-fw-clip)').attr('x', -(fr - 3)).attr('y', -(fr - 3))
          .attr('width', 2 * (fr - 3)).attr('height', 2 * (fr - 3)).attr('preserveAspectRatio', 'xMidYMin slice');
      } else {
        sel.append('text').attr('text-anchor', 'middle').attr('y', 4).style('font-family', 'var(--font-display)').style('font-size', '11px')
          .style('fill', 'var(--color-fg)').text(drInitials(r.w.name));
      }
    });
    g.each(function (r) {
      let x0 = 0;
      parts.forEach((p) => {
        const n = r.w[field[p]]; if (!n) return;
        d3.select(this).append('rect').attr('x', x(x0) + (x0 ? 1 : 0)).attr('y', top).attr('height', row - top - 4)
          .attr('width', Math.max(1, x(x0 + n) - x(x0) - (x0 ? 1 : 0))).attr('rx', 2).style('fill', drPlacement.fill(p));
        x0 += n;
      });
    });
    g.append('rect').attr('x', 0).attr('width', W).attr('height', row).attr('fill', 'transparent').style('cursor', 'pointer')
      .on('pointermove', (event, r) => tip.show(event, [`${r.w.name}, ${r.s.label}`, ...parts.map((p) => `${drPlacement.label[p]}: ${r.w[field[p]]}`),
        `Lip syncs: ${r.w.ls_won} won, ${r.w.ls_lost} lost`], { action: 'open the season' }))
      .on('pointerleave', () => tip.hide())
      .on('click', (event, r) => tip.go(event, () => dash.go({ tab: 'seasons', season: r.s.season_id })));
  });

  // queens of this franchise who were also in other seasons
  dash.draw('franchise-returnees', (table) => {
    const st = drReady('season_records', 'seasons');
    drMessage(table.parentElement, st, 'The returning queens');
    if (st !== 'ok') { table.replaceChildren(); return; }
    const fid = drFranchise();
    const sBy = drBy('seasons', 'season_id');
    const byQueen = drGroup('season_records', 'queen_id');
    const rows = [];
    for (const [qid, rs] of byQueen) {
      const here = rs.filter((r) => sBy.get(r.season_id).franchise_id === fid);
      const elsewhere = rs.filter((r) => sBy.get(r.season_id).franchise_id !== fid);
      if (!here.length || !elsewhere.length) continue;
      rows.push({ queen_id: qid, name: rs[0].name, here, elsewhere, n: rs.length, best: d3.min(rs, (r) => r.final_rank), first: here[0].season_id });
    }
    const seasonsCell = (list, short) => {
      const span = document.createElement('span');
      list.forEach((r, i) => { if (i) span.append(', '); span.append(drSeasonLink(r.season_id, short), ` (${drRankText(r.final_rank)})`); });
      return span;
    };
    drTable(table, rows, [
      { key: 'name', label: 'Queen', cell: (r) => drQueenFaced(r.queen_id, r.name) },
      { key: 'first', label: 'Here', cell: (r) => seasonsCell(r.here, true), sortValue: (r) => sBy.get(r.first).premiere_date },
      { key: 'n', label: 'Elsewhere', cell: (r) => seasonsCell(r.elsewhere), sortValue: (r) => r.elsewhere.length },
      { key: 'best', label: 'Best', num: true, cell: (r) => drRankText(r.best) },
    ], { sort: 'n', dir: -1, empty: 'None of its queens has competed in another season.' });
  });
})();
