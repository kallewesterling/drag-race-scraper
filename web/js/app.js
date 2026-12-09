// Overview sections: headline numbers, seasons per year, track records, careers.

// ---------- shared helpers
window.drFmt = d3.format(',');
window.drOk = (id) => dash.data(id).status === 'ok';
window.drSkeleton = (el, id) => {
  const st = dash.data(id).status;
  el.classList.toggle('dash-skeleton', st === 'loading');
  return st;
};
window.drTip = (host) => {
  let tip = host.querySelector(':scope > .dr-tip');
  if (!tip) { tip = document.createElement('div'); tip.className = 'dr-tip'; tip.hidden = true; host.appendChild(tip); }
  return {
    show(event, lines) {
      tip.replaceChildren(...lines.map((l, i) => { const e = document.createElement(i ? 'div' : 'b'); e.textContent = l; return e; }));
      tip.hidden = false;
      const r = host.getBoundingClientRect();
      const x = event.clientX - r.left + host.scrollLeft, y = event.clientY - r.top;
      const w = tip.offsetWidth;
      tip.style.left = Math.max(0, Math.min(x + 12, host.scrollLeft + host.clientWidth - w - 4)) + 'px';
      tip.style.top = (y + 14) + 'px';
    },
    hide() { tip.hidden = true; },
  };
};
window.drPlacement = {
  order: ['win', 'high', 'safe', 'low', 'bottom', 'eliminated'],
  label: { win: 'Won the challenge', high: 'High', safe: 'Safe', low: 'Low', bottom: 'Bottom', eliminated: 'Eliminated',
           winner: 'Winner', runner_up: 'Runner-up', quit: 'Quit', withdrew: 'Withdrew', disqualified: 'Disqualified',
           returned: 'Returned', returned_lost: 'Lost the return', other: 'Other' },
  fill(p) {
    const blue = dash.colors[0], red = 'var(--cds-chart-status-critical)', bg = 'var(--color-bg)';
    return ({
      win: blue, winner: blue,
      high: `color-mix(in oklab, ${blue} 40%, ${bg})`,
      runner_up: `color-mix(in oklab, ${blue} 70%, ${bg})`,
      safe: 'var(--cds-chart-muted)',
      low: `color-mix(in oklab, ${red} 35%, ${bg})`,
      bottom: `color-mix(in oklab, ${red} 70%, ${bg})`,
      eliminated: red,
    })[p] || 'var(--color-border-line)';
  },
  ink(p) { return ['win', 'winner', 'eliminated', 'bottom', 'runner_up'].includes(p) ? 'var(--color-bg)' : 'var(--color-fg)'; },
};

// ---------- headline numbers
const one = (field) => (el) => {
  const d = dash.data('summary');
  const st = drSkeleton(el, 'summary');
  if (st !== 'ok' || !d.data.length) { el.textContent = st === 'error' ? '—' : ''; return; }
  el.textContent = field.endsWith('year') ? String(d.data[0][field]) : drFmt(+d.data[0][field]);
};
[['n-seasons', 'seasons'], ['n-franchises', 'franchises'], ['first-year', 'first_year'], ['last-year', 'last_year'],
 ['n-queens', 'queens'], ['n-lipsyncs2', 'lipsyncs'], ['n-multi', 'multi_franchise_queens'],
 ['t-seasons', 'seasons'], ['t-franchises', 'franchises'], ['t-queens', 'queens'], ['t-episodes', 'episodes'],
 ['t-lipsyncs', 'lipsyncs']].forEach(([name, field]) => dash.draw(name, one(field)));

// ---------- seasons per year, by format
dash.calc('seasons_by_year', {
  title: 'Seasons premiered per year, by format',
  description: 'Counts the seasons dataset by premiere year and format.',
  inputs: ['seasons'],
  fn: (seasons) => {
    const counts = d3.rollup(seasons, (v) => v.length, (r) => +r.year, (r) => r.format);
    const rows = [];
    for (const [year, byFormat] of counts) for (const format of ['main', 'all_stars', 'versus'])
      rows.push({ year, format, n: byFormat.get(format) || 0 });
    return rows.sort((a, b) => a.year - b.year);
  },
});
window.drFormats = [['main', 'Main seasons'], ['all_stars', 'All Stars'], ['versus', 'Versus (several franchises)']];

dash.draw('growth-legend', (el) => {
  el.replaceChildren(...drFormats.map(([, label], i) => {
    const s = document.createElement('span'); const sw = document.createElement('i');
    sw.className = 'dr-swatch'; sw.style.background = dash.colors[i];
    s.append(sw, document.createTextNode(label)); return s;
  }));
});

dash.draw('growth', (el) => {
  const d = dash.data('seasons_by_year');
  el.querySelectorAll('svg, .dr-error').forEach((n) => n.remove());
  if (d.status === 'error') { const p = document.createElement('p'); p.className = 'dr-error'; p.textContent = 'The seasons could not be loaded.'; el.append(p); return; }
  if (d.status !== 'ok' || !d.data) return;
  const rows = d.data, years = [...new Set(rows.map((r) => r.year))];
  const keys = drFormats.map(([k]) => k);
  const wide = years.map((y) => Object.fromEntries([['year', y], ...keys.map((k) => [k, (rows.find((r) => r.year === y && r.format === k) || {}).n || 0])]));
  const stack = d3.stack().keys(keys)(wide);
  const W = el.clientWidth, H = 240, m = { t: 8, r: 8, b: 24, l: 28 };
  const x = d3.scaleBand().domain(years).range([m.l, W - m.r]).padding(0.25);
  const y = d3.scaleLinear().domain([0, d3.max(wide, (r) => keys.reduce((s, k) => s + r[k], 0))]).nice().range([H - m.b, m.t]);
  const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H)
    .attr('role', 'img').attr('aria-label', 'Stacked bars: number of seasons premiered each year, split into main, All Stars and versus seasons.');
  svg.append('g').attr('class', 'dr-grid').attr('transform', `translate(${m.l},0)`)
    .call(d3.axisLeft(y).ticks(4).tickSize(-(W - m.l - m.r)).tickFormat('')).call((g) => g.select('.domain').remove());
  const every = Math.ceil(years.length / Math.max(2, Math.floor((W - m.l) / 44)));
  svg.append('g').attr('transform', `translate(0,${H - m.b})`)
    .call(d3.axisBottom(x).tickValues(years.filter((_, i) => i % every === 0)).tickFormat(d3.format('d')).tickSizeOuter(0));
  svg.append('g').attr('transform', `translate(${m.l},0)`).call(d3.axisLeft(y).ticks(4).tickSizeOuter(0)).call((g) => g.select('.domain').remove());
  const tip = drTip(el);
  stack.forEach((layer, i) => {
    svg.append('g').selectAll('rect').data(layer.filter((s) => s[1] > s[0])).join('rect')
      .attr('x', (s) => x(s.data.year)).attr('width', x.bandwidth())
      .attr('y', (s) => y(s[1]) + 1).attr('height', (s) => Math.max(0, y(s[0]) - y(s[1]) - 2))
      .attr('rx', 2).style('fill', dash.colors[i])
      .on('pointermove', (event, s) => tip.show(event, [String(s.data.year), ...drFormats.map(([k, label]) => `${label}: ${s.data[k]}`)]))
      .on('pointerleave', () => tip.hide());
  });
});

// ---------- season selector, shared by the season charts
window.drSeason = () => {
  const s = dash.data('seasons');
  if (s.status !== 'ok') return null;
  const p = dash.params().season;
  if (p && s.data.some((r) => r.season_id === p)) return p;
  const done = s.data.filter((r) => r.franchise_id === 'us' && r.winner);
  return (done[done.length - 1] || s.data[0]).season_id;
};

dash.draw('season-select', (sel) => {
  const s = dash.data('seasons');
  if (s.status !== 'ok') { sel.replaceChildren(); return; }
  const groups = d3.groups(s.data, (r) => r.franchise);
  sel.replaceChildren(...groups.map(([franchise, rows]) => {
    const g = document.createElement('optgroup'); g.label = franchise;
    rows.forEach((r) => g.append(new Option(r.number && (r.format === 'main' || rows.length > 1) ? `Season ${r.number}${r.airing ? ' (airing)' : ''}` : (r.airing ? `${franchise} (airing)` : franchise), r.season_id)));
    return g;
  }));
  sel.value = drSeason();
  sel.onchange = () => dash.setParams({ season: sel.value });
});

dash.draw('season-caption', (el) => {
  const s = dash.data('seasons');
  if (s.status !== 'ok') { el.textContent = ''; return; }
  const r = s.data.find((x) => x.season_id === drSeason());
  if (!r) { el.textContent = ''; return; }
  el.textContent = `${r.year} · ${r.n_queens} queens · ${r.n_episodes} episodes · ` + (r.winner ? `won by ${r.winner}` : 'still airing');
});

dash.draw('placement-legend', (el) => {
  const items = ['win', 'high', 'safe', 'low', 'bottom', 'eliminated', 'winner', 'runner_up'];
  const letter = { win: 'W', high: 'H', safe: 'S', low: 'L', bottom: 'B', eliminated: 'E', winner: '★', runner_up: 'R' };
  el.replaceChildren(...items.map((p) => {
    const s = document.createElement('span'); const sw = document.createElement('i');
    sw.className = 'dr-swatch'; sw.style.background = drPlacement.fill(p); sw.style.color = drPlacement.ink(p); sw.textContent = letter[p];
    s.append(sw, document.createTextNode(drPlacement.label[p])); return s;
  }));
});

dash.draw('track-grid', (el) => {
  const d = dash.data('track_records');
  el.querySelectorAll('svg, .dr-error').forEach((n) => n.remove());
  if (d.status === 'error') { const p = document.createElement('p'); p.className = 'dr-error'; p.textContent = 'The track records could not be loaded.'; el.append(p); return; }
  const sid = drSeason();
  if (d.status !== 'ok' || !sid) return;
  const rows = d.data.filter((r) => r.season_id === sid);
  const queens = d3.groups(rows, (r) => r.queen_id).map(([id, rs]) => ({ id, name: rs[0].queen, rank: rs[0].final_rank, rs }))
    .sort((a, b) => (a.rank ?? 99) - (b.rank ?? 99) || d3.max(b.rs, (r) => +r.episode) - d3.max(a.rs, (r) => +r.episode));
  const eps = [...new Set(rows.map((r) => +r.episode))].sort((a, b) => a - b);
  // left margin from the widest name, as drawn
  const probe = d3.select(el).append('svg').attr('width', 0).attr('height', 0);
  const nameW = d3.max(queens, (q) => probe.append('text').attr('class', 'dr-axis-label').text(q.name).node().getComputedTextLength()) || 80;
  probe.remove();
  const cell = Math.max(18, Math.min(30, (el.clientWidth - nameW - 40) / Math.max(1, eps.length)));
  const m = { t: 22, l: nameW + 34 };
  const W = m.l + eps.length * cell + 4, H = m.t + queens.length * cell + 4;
  const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('width', W).attr('height', H)
    .style('width', W + 'px').attr('role', 'img')
    .attr('aria-label', `Track record grid for ${sid}: one row per queen in final order, one column per episode, coloured by placement.`);
  svg.append('g').selectAll('text').data(eps).join('text').attr('class', 'dr-axis-label')
    .attr('x', (e, i) => m.l + i * cell + cell / 2).attr('y', 14).attr('text-anchor', 'middle').text((e) => e);
  svg.append('g').selectAll('text').data(queens).join('text').attr('class', 'dr-axis-label')
    .attr('x', 0).attr('y', (q, i) => m.t + i * cell + cell / 2 + 4).text((q) => q.name);
  svg.append('g').selectAll('text').data(queens).join('text').attr('class', 'dr-axis-label')
    .attr('x', m.l - 8).attr('text-anchor', 'end').attr('y', (q, i) => m.t + i * cell + cell / 2 + 4).text((q) => q.rank ?? '–');
  const tip = drTip(el);
  queens.forEach((q, i) => {
    const g = svg.append('g');
    g.selectAll('rect').data(q.rs).join('rect')
      .attr('x', (r) => m.l + eps.indexOf(+r.episode) * cell + 1).attr('y', m.t + i * cell + 1)
      .attr('width', cell - 2).attr('height', cell - 2).attr('rx', 3)
      .style('fill', (r) => drPlacement.fill(r.placement))
      .on('pointermove', (event, r) => tip.show(event, [q.name, `Episode ${r.episode}: ${drPlacement.label[r.placement] || r.placement}`]))
      .on('pointerleave', () => tip.hide());
    g.selectAll('text').data(q.rs).join('text')
      .attr('x', (r) => m.l + eps.indexOf(+r.episode) * cell + cell / 2).attr('y', m.t + i * cell + cell / 2 + 4)
      .attr('text-anchor', 'middle').attr('pointer-events', 'none')
      .style('font-size', '10px').style('font-weight', 600).style('fill', (r) => drPlacement.ink(r.placement)).text((r) => r.letter);
  });
});

// ---------- careers table
dash.draw('careers-body', (tb) => {
  const d = dash.data('careers');
  if (d.status === 'error') {
    const tr = document.createElement('tr'); const td = document.createElement('td'); td.colSpan = 8; td.className = 'dr-error';
    td.textContent = 'The careers could not be loaded.'; tr.append(td); tb.replaceChildren(tr); return;
  }
  if (d.status !== 'ok') { tb.replaceChildren(); return; }
  const top = d.data.slice(0, 40);
  tb.replaceChildren(...top.map((r) => {
    const tr = document.createElement('tr'); tr.dataset.key = r.queen_id;
    [['name'], ['n_seasons', 1], ['n_franchises', 1], ['n_titles', 1], ['best_rank', 1], ['challenge_wins', 1], ['lipsync_wins', 1], ['lipsync_losses', 1]]
      .forEach(([k, num]) => { const td = document.createElement('td'); if (num) td.className = 'num'; td.textContent = r[k] ?? '–'; tr.append(td); });
    return tr;
  }));
});

// ---------- footer: when the data were built
dash.draw('built-at', (el) => {
  const d = dash.data('summary');
  const at = d.status === 'ok' && d.meta && d.meta.data_built;
  el.textContent = at ? String(at).slice(0, 10) : '';
});
