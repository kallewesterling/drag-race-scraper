// Model sections: frontrunners, what predicts placement, All Stars casting, lip sync strength.
// Loaded by index.html after its own scripts (drFmt, drTip, drSeason, drPlacement are on window).

(function () {
  const pct = d3.format('.0%');
  const f2 = d3.format('.2f');
  const err = (el, msg) => { const p = document.createElement('p'); p.className = 'dr-error'; p.textContent = msg; el.append(p); };
  const clear = (el) => el.querySelectorAll('svg, .dr-error, .dr-note').forEach((n) => n.remove());

  // ---------- frontrunners: P(win) by episode for the chosen season
  // The top three finishers get the first three colours, in final order; tied places
  // (two runners-up) get different colours, so every coloured line can be told apart.
  const topSlots = (rows) => {
    const top = d3.groups(rows.filter((r) => r.final_rank >= 1 && r.final_rank <= 3), (r) => r.queen_id).map(([, rs]) => rs[0])
      .sort((a, b) => a.final_rank - b.final_rank || a.queen.localeCompare(b.queen)).slice(0, 3);
    return new Map(top.map((r, i) => [r.queen_id, i]));
  };
  dash.draw('frontrunners-measure', (el) => { el.replaceChildren(drChanceSwitch('Chance to')); });

  dash.draw('frontrunners', (el) => {
    const d = dash.data('frontrunners');
    clear(el);
    if (d.status === 'error') return err(el, 'The win probabilities could not be loaded.');
    const sid = drSeason();
    if (d.status !== 'ok' || !sid) return;
    const [measure, field, what] = drChance();
    const rows = d.data.filter((r) => r.season_id === sid && r[field] != null);
    if (!rows.length) {
      const p = document.createElement('p'); p.className = 'dr-muted dr-note';
      p.textContent = 'No win probabilities for this season (Chile is left out of the models).'; el.append(p); return;
    }
    const queens = d3.groups(rows, (r) => r.queen_id).map(([id, rs]) => ({ id, name: rs[0].queen, rank: rs[0].final_rank, rs: rs.sort((a, b) => a.episode - b.episode) }))
      .sort((a, b) => (a.rank ?? 99) - (b.rank ?? 99));
    const eps = [...new Set(rows.map((r) => +r.episode))].sort((a, b) => a - b);
    const W = el.clientWidth, H = 272, m = { t: 10, r: 12, b: 40, l: 40 };
    const x = d3.scaleLinear().domain(d3.extent(eps)).range([m.l, W - m.r]);
    const top = measure === 'out' ? Math.min(1, Math.max(0.2, d3.max(rows, (r) => r[field]) * 1.1)) : 1;
    const y = d3.scaleLinear().domain([0, top]).nice().range([H - m.b, m.t]);
    const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H).attr('role', 'img')
      .attr('aria-label', `Lines: each queen's modelled chance of ${what} in ${sid}, after each episode; the top three finishers are coloured`
        + (measure === 'win' ? ', with shaded 80% ranges.' : '.'));
    svg.append('g').attr('class', 'dr-grid').attr('transform', `translate(${m.l},0)`)
      .call(d3.axisLeft(y).ticks(4).tickSize(-(W - m.l - m.r)).tickFormat('')).call((g) => g.select('.domain').remove());
    svg.append('g').attr('transform', `translate(0,${H - m.b})`)
      .call(d3.axisBottom(x).tickValues(eps.filter((_, i) => i % Math.ceil(eps.length / Math.max(2, Math.floor(W / 40))) === 0)).tickFormat(d3.format('d')).tickSizeOuter(0));
    svg.append('g').attr('transform', `translate(${m.l},0)`).call(d3.axisLeft(y).ticks(4).tickFormat(pct).tickSizeOuter(0)).call((g) => g.select('.domain').remove());
    svg.append('text').attr('class', 'dr-axis-label').attr('x', W - m.r).attr('y', H - 4).attr('text-anchor', 'end').text('after episode');
    const slots = topSlots(rows);
    const color = (q) => (slots.has(q.id) ? dash.colors[slots.get(q.id)] : 'var(--cds-chart-muted)');
    const line = d3.line().x((r) => x(+r.episode)).y((r) => y(+r[field]));
    const ordered = [...queens].reverse(); // top finishers drawn last, on top
    if (measure === 'win') {
      const area = d3.area().x((r) => x(+r.episode)).y0((r) => y(+r.p_lo)).y1((r) => y(+r.p_hi));
      svg.append('g').selectAll('path').data(ordered.filter((q) => slots.has(q.id) && q.rs.every((r) => r.p_lo != null))).join('path')
        .attr('d', (q) => area(q.rs)).style('fill', color).attr('opacity', 0.16);
    }
    svg.append('g').selectAll('path').data(ordered).join('path').attr('d', (q) => line(q.rs)).attr('fill', 'none')
      .style('stroke', color).attr('stroke-width', (q) => (slots.has(q.id) ? 2 : 1)).attr('stroke-linejoin', 'round');
    // hover: crosshair and the leaders at that episode
    const tip = drTip(el);
    const cross = svg.append('line').attr('y1', m.t).attr('y2', H - m.b).style('stroke', 'var(--cds-chart-reference)').attr('visibility', 'hidden');
    svg.append('rect').attr('x', m.l).attr('y', m.t).attr('width', W - m.l - m.r).attr('height', H - m.t - m.b).attr('fill', 'transparent')
      .on('pointermove', (event) => {
        const [px] = d3.pointer(event);
        const ep = eps.reduce((a, b) => (Math.abs(x(b) - px) < Math.abs(x(a) - px) ? b : a));
        cross.attr('x1', x(ep)).attr('x2', x(ep)).attr('visibility', 'visible');
        const at = queens.map((q) => ({ q, r: q.rs.find((r) => +r.episode === ep) })).filter((o) => o.r).sort((a, b) => b.r[field] - a.r[field]).slice(0, 5);
        const range = (r) => (measure === 'win' && r.p_lo != null ? ` (${pct(r.p_lo)}–${pct(r.p_hi)})` : '');
        tip.show(event, [`After episode ${ep}: chance of ${what}`, ...at.map((o) => `${o.q.name}: ${pct(o.r[field])}${range(o.r)}${o.q.rank === 1 ? ' · winner' : ''}`)]);
      })
      .on('pointerleave', () => { cross.attr('visibility', 'hidden'); tip.hide(); });
  });

  dash.draw('frontrunners-legend', (el) => {
    const d = dash.data('frontrunners');
    const sid = drSeason();
    if (d.status !== 'ok' || !sid) { el.replaceChildren(); return; }
    const rows = d.data.filter((r) => r.season_id === sid);
    const slots = topSlots(rows);
    const top = [...slots.keys()].map((id) => rows.find((r) => r.queen_id === id));
    const place = ['Winner', 'Second', 'Third'];
    el.replaceChildren(...top.map((r) => {
      const s = document.createElement('span'); const sw = document.createElement('i');
      sw.className = 'dr-swatch'; sw.style.background = dash.colors[slots.get(r.queen_id)];
      s.append(sw, document.createTextNode(`${r.queen} (${place[r.final_rank - 1] || r.final_rank})`)); return s;
    }), ...(top.length ? [(() => { const s = document.createElement('span'); const sw = document.createElement('i'); sw.className = 'dr-swatch'; sw.style.background = 'var(--cds-chart-muted)'; s.append(sw, document.createTextNode('Everyone else')); return s; })()] : []));
  });

  dash.draw('favourite-from', (el) => {
    const d = dash.data('winner_favourite_from');
    const sid = drSeason();
    if (d.status !== 'ok' || !sid) { el.textContent = ''; return; }
    const r = d.data.find((x) => x.season_id === sid);
    if (!r) { el.textContent = ''; return; }
    el.textContent = r.episode == null
      ? 'The eventual winner was not the favourite going into the finale.'
      : `The eventual winner was the favourite from episode ${r.episode} on, ${pct(r.share_of_season)} of the way through the season.`;
  });

  // ---------- findings cards
  const findings = (id) => (el) => {
    const d = dash.data(id);
    if (d.status === 'error') { el.replaceChildren(); err(el, 'The findings could not be loaded.'); return; }
    if (d.status !== 'ok') { el.replaceChildren(); return; }
    el.replaceChildren(...d.data.map((f, i) => {
      const card = document.createElement('div'); card.className = 'dr-card dr-finding';
      card.dataset.source = id; card.dataset.row = String(i);
      const h = document.createElement('b'); h.textContent = f.title;
      const p = document.createElement('p'); p.textContent = f.text;
      card.append(h, p); return card;
    }));
  };
  dash.draw('placement-findings', findings('placement_findings'));
  dash.draw('sim-findings', findings('season_sim_findings'));
  dash.draw('challenge-findings', findings('challenge_findings'));
  dash.draw('fame-findings', findings('fame_findings'));
  dash.draw('lipsync-extras-findings', findings('lipsync_extras_findings'));

  // a table body from rows: cells(r) gives [text or node, ...]; columns from index `num` on are numeric
  const body = (id, cells, num) => (tb) => {
    const d = dash.data(id);
    if (d.status !== 'ok') { tb.replaceChildren(); return; }
    tb.replaceChildren(...d.data.map((r, i) => {
      const tr = document.createElement('tr'); tr.dataset.source = id; tr.dataset.row = String(i);
      cells(r).forEach((v, k) => { const td = document.createElement('td'); td.append(v); if (k >= num) td.className = 'num'; tr.append(td); });
      return tr;
    }));
  };
  const signed = d3.format('+.2f');
  dash.draw('challenge-crown-body', body('challenge_crown', (r) => [r.label, String(r.queens_who_won_one), pct(r.share_crowned),
    `${signed(r.estimate)} (${signed(r.lo)} to ${signed(r.hi)})`], 1));
  dash.draw('strongest-body', body('strongest_queens', (r) => [drQueenFaced(r.queen_id, r.name),
    (() => { const f = document.createDocumentFragment(); (r.seasons || []).forEach((sid, k) => { if (k) f.append(', '); f.append(drSeasonLink(sid)); }); return f; })(),
    String(r.episodes), `${f2(r.general)} (${f2(r.lo)} to ${f2(r.hi)})`], 2));
  dash.draw('fame-body', body('fame_by_views', (r) => [r.group[0].toUpperCase() + r.group.slice(1), String(r.n),
    d3.format(',')(r.median_views), pct(r.share_cast)], 1));

  dash.draw('sim-cv-body', (tb) => {
    const d = dash.data('season_sim_cv');
    if (d.status !== 'ok') { tb.replaceChildren(); return; }
    const fam = { main: 'Main', returning: 'All Stars, versus' };
    tb.replaceChildren(...d.data.map((r, i) => {
      const tr = document.createElement('tr'); tr.dataset.source = 'season_sim_cv'; tr.dataset.row = String(i);
      [r.label, fam[r.family] || r.family, f2(r.model) + (r.win_model != null ? ` (win model ${f2(r.win_model)})` : ''), f2(r.baseline), d3.format(',')(r.n)]
        .forEach((v, k) => { const td = document.createElement('td'); td.textContent = v; if (k >= 2) td.className = 'num'; tr.append(td); });
      return tr;
    }));
  });

  // ---------- calibration: predicted vs. how often it happened, before and after the fix
  const CAL = [['raw', 'Model alone'], ['calibrated', 'Published chances']];
  dash.draw('calibration-legend', (el) => {
    el.replaceChildren(...CAL.map(([, label], k) => {
      const s = document.createElement('span'); const sw = document.createElement('i');
      sw.className = 'dr-swatch'; sw.style.background = dash.colors[k ? 0 : 1]; s.append(sw, document.createTextNode(label)); return s;
    }), (() => { const s = document.createElement('span'); s.textContent = 'dashed: chances that mean what they say'; return s; })());
  });
  dash.draw('calibration', (el) => {
    const d = dash.data('calibration');
    clear(el);
    if (d.status === 'error') return err(el, 'The calibration could not be loaded.');
    if (d.status !== 'ok') return;
    const rows = d.data.filter((r) => r.family === 'main' && r.n >= 10);
    const W = el.clientWidth, H = Math.min(320, Math.max(240, W * 0.6)), m = { t: 10, r: 14, b: 40, l: 44 };
    const x = d3.scaleLinear().domain([0, 1]).range([m.l, W - m.r]);
    const y = d3.scaleLinear().domain([0, 1]).range([H - m.b, m.t]);
    const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H).attr('role', 'img')
      .attr('aria-label', 'Chance of winning given by the model (across) against the share who won (up), for the model alone and the published chances, main seasons, held out.');
    svg.append('g').attr('class', 'dr-grid').attr('transform', `translate(${m.l},0)`)
      .call(d3.axisLeft(y).ticks(5).tickSize(-(W - m.l - m.r)).tickFormat('')).call((g) => g.select('.domain').remove());
    svg.append('g').attr('transform', `translate(0,${H - m.b})`).call(d3.axisBottom(x).ticks(5).tickFormat(pct).tickSizeOuter(0));
    svg.append('g').attr('transform', `translate(${m.l},0)`).call(d3.axisLeft(y).ticks(5).tickFormat(pct).tickSizeOuter(0)).call((g) => g.select('.domain').remove());
    svg.append('text').attr('class', 'dr-axis-label').attr('x', W - m.r).attr('y', H - 4).attr('text-anchor', 'end').text('the model said');
    svg.append('text').attr('class', 'dr-axis-label').attr('x', m.l + 4).attr('y', m.t + 10).text('share who won');
    svg.append('line').attr('x1', x(0)).attr('y1', y(0)).attr('x2', x(1)).attr('y2', y(1))
      .style('stroke', 'var(--cds-chart-reference)').attr('stroke-dasharray', '4 4');
    const tip = drTip(el);
    CAL.forEach(([ver, label], k) => {
      const pts = rows.filter((r) => r.version === ver);
      const c = dash.colors[k ? 0 : 1];
      svg.append('path').datum(pts).attr('d', d3.line().x((r) => x(r.predicted)).y((r) => y(r.actual)))
        .attr('fill', 'none').style('stroke', c).attr('stroke-width', 2).attr('stroke-linejoin', 'round');
      svg.append('g').selectAll('circle').data(pts).join('circle').attr('cx', (r) => x(r.predicted)).attr('cy', (r) => y(r.actual))
        .attr('r', 4.5).style('fill', c).style('stroke', 'var(--color-panel)').attr('stroke-width', 2)
        .on('pointerenter pointermove', (event, r) => tip.show(event, [label, `Said ${pct(r.from)}–${pct(r.to)} (on average ${pct(r.predicted)})`,
          `Won: ${pct(r.actual)} of ${d3.format(',')(r.n)}`]))
        .on('pointerleave', () => tip.hide());
    });
  });
  dash.draw('lipsync-findings', findings('lipsync_findings'));

  // ---------- estimates with intervals (dot + whisker), horizontal
  const NAMES = {
    win_rate: 'Win rate', high_rate: 'High rate', low_rate: 'Low rate', bottom_rate: 'Bottom rate', age_z: 'Age (per SD)',
    rank_pct: 'Placement (0 = won, 1 = first out)', won_season: 'Won her season', miss_congeniality: 'Miss Congeniality',
    franchise_uk: 'UK (vs. US)', franchise_ca: 'Canada (vs. US)', franchise_other: 'Other franchise (vs. US)',
    log_years: 'Years since her season (log)', bottom: 'Bottom rate',
  };
  const forest = (id, label) => (el) => {
    const d = dash.data(id);
    clear(el);
    if (d.status === 'error') return err(el, 'The estimates could not be loaded.');
    if (d.status !== 'ok') return;
    const rows = d.data;
    const probe = d3.select(el).append('svg').attr('width', 0).attr('height', 0);
    const lw = d3.max(rows, (r) => probe.append('text').attr('class', 'dr-axis-label').text(NAMES[r.name] || r.name).node().getComputedTextLength()) || 80;
    probe.remove();
    const W = el.clientWidth, row = 26, m = { t: 6, r: 16, b: 28, l: lw + 12 }, H = m.t + rows.length * row + m.b;
    const lo = d3.min(rows, (r) => Math.min(+r.lo, 0)), hi = d3.max(rows, (r) => Math.max(+r.hi, 0));
    const x = d3.scaleLinear().domain([lo, hi]).nice().range([m.l, W - m.r]);
    const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H).attr('role', 'img').attr('aria-label', label);
    svg.append('g').attr('transform', `translate(0,${H - m.b})`).call(d3.axisBottom(x).ticks(Math.max(2, Math.floor(W / 90))).tickSizeOuter(0));
    svg.append('line').attr('x1', x(0)).attr('x2', x(0)).attr('y1', m.t).attr('y2', H - m.b).style('stroke', 'var(--cds-chart-reference)');
    const tip = drTip(el);
    const g = svg.append('g').selectAll('g').data(rows).join('g').attr('transform', (r, i) => `translate(0,${m.t + i * row + row / 2})`);
    g.append('text').attr('class', 'dr-axis-label').attr('x', m.l - 10).attr('y', 4).attr('text-anchor', 'end').text((r) => NAMES[r.name] || r.name);
    g.append('line').attr('x1', (r) => x(+r.lo)).attr('x2', (r) => x(+r.hi)).style('stroke', dash.colors[0]).attr('stroke-width', 2).attr('stroke-linecap', 'round');
    g.append('circle').attr('cx', (r) => x(+r.estimate)).attr('r', 5).style('fill', dash.colors[0]).style('stroke', 'var(--color-bg)').attr('stroke-width', 2);
    g.append('rect').attr('x', m.l).attr('y', -row / 2).attr('width', W - m.l - m.r).attr('height', row).attr('fill', 'transparent')
      .on('pointermove', (event, r) => tip.show(event, [NAMES[r.name] || r.name, `${f2(r.estimate)} (95% interval ${f2(r.lo)} to ${f2(r.hi)})`, r.meaning || '']))
      .on('pointerleave', () => tip.hide());
  };
  dash.draw('placement-coefs', forest('placement_coefficients', 'Estimates with 95% intervals: how each rate in a track record moves the odds of placing higher.'));
  dash.draw('casting-coefs', forest('casting_coefficients', 'Estimates with 95% intervals: how each factor moves the odds of being cast in a later All Stars or versus season.'));

  // ---------- casting share by placement: bars
  dash.draw('casting-bars', (el) => {
    const d = dash.data('casting_by_placement');
    clear(el);
    if (d.status === 'error') return err(el, 'The casting shares could not be loaded.');
    if (d.status !== 'ok') return;
    const rows = d.data, W = el.clientWidth, H = 200, m = { t: 18, r: 8, b: 28, l: 8 };
    const x = d3.scaleBand().domain(rows.map((r) => r.placement)).range([m.l, W - m.r]).padding(0.3);
    const y = d3.scaleLinear().domain([0, 1]).range([H - m.b, m.t]);
    const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H).attr('role', 'img')
      .attr('aria-label', 'Bars: share of main-season queens later cast in All Stars or a versus season, by how they placed.');
    svg.append('g').attr('transform', `translate(0,${H - m.b})`).call(d3.axisBottom(x).tickSizeOuter(0));
    const tip = drTip(el);
    svg.append('g').selectAll('rect').data(rows).join('rect').attr('x', (r) => x(r.placement)).attr('width', x.bandwidth())
      .attr('y', (r) => y(+r.share_cast)).attr('height', (r) => y(0) - y(+r.share_cast)).attr('rx', 4).style('fill', dash.colors[0])
      .on('pointermove', (event, r) => tip.show(event, [r.placement, `${pct(r.share_cast)} cast later (${r.n} queens)`])).on('pointerleave', () => tip.hide());
    svg.append('g').selectAll('text').data(rows).join('text').attr('class', 'dr-axis-label').attr('text-anchor', 'middle')
      .attr('x', (r) => x(r.placement) + x.bandwidth() / 2).attr('y', (r) => y(+r.share_cast) - 5).text((r) => pct(r.share_cast));
  });

  // ---------- HIGH/LOW value: table body
  dash.draw('highlow-body', (tb) => {
    const d = dash.data('high_low_value');
    if (d.status !== 'ok') { tb.replaceChildren(); return; }
    const fmt = (k, v) => (k === 'winner_log_loss' ? f2(v) : (k === 'top_pick_is_winner' ? pct(v) : f2(v)));
    tb.replaceChildren(...d.data.map((r) => {
      const tr = document.createElement('tr'); tr.dataset.key = r.metric;
      [[r.label], [fmt(r.metric, r.codes_only), 1], [fmt(r.metric, r.with_critiques), 1]].forEach(([v, num]) => {
        const td = document.createElement('td'); if (num) td.className = 'num'; td.textContent = v; tr.append(td);
      });
      return tr;
    }));
  });

  // ---------- upsets table
  dash.draw('upsets-body', (tb) => {
    const d = dash.data('upsets');
    const s = dash.data('seasons');
    if (d.status !== 'ok') { tb.replaceChildren(); return; }
    tb.replaceChildren(...d.data.slice(0, 10).map((r) => {
      const tr = document.createElement('tr'); tr.dataset.key = r.queen_id;
      [[drQueenFaced(r.queen_id, r.name)], [s.status === 'ok' ? drSeasonLink(r.season_id) : r.season_id], [pct(r.min_p_win), 1], [r.episode, 1]].forEach(([v, num]) => {
        const td = document.createElement('td'); if (num) td.className = 'num'; td.append(v); tr.append(td);
      });
      return tr;
    }));
  });

  // ---------- lip sync ratings: dot + interval for the strongest ranked queens
  dash.draw('lipsync-chart', (el) => {
    const d = dash.data('lipsync_ratings');
    clear(el);
    if (d.status === 'error') return err(el, 'The lip sync ratings could not be loaded.');
    if (d.status !== 'ok') return;
    const rows = d.data.filter((r) => r.ranked === true || r.ranked === 'true').sort((a, b) => b.rating - a.rating).slice(0, 25);
    const probe = d3.select(el).append('svg').attr('width', 0).attr('height', 0);
    const lw = d3.max(rows, (r) => probe.append('text').attr('class', 'dr-axis-label').text(r.name).node().getComputedTextLength()) || 80;
    probe.remove();
    const W = el.clientWidth, row = 22, m = { t: 6, r: 16, b: 30, l: lw + 12 }, H = m.t + rows.length * row + m.b;
    const x = d3.scaleLinear().domain([Math.min(0, d3.min(rows, (r) => +r.lo)), d3.max(rows, (r) => +r.hi)]).nice().range([m.l, W - m.r]);
    const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H).attr('role', 'img')
      .attr('aria-label', 'Dots with intervals: the 25 strongest lip syncers by estimated strength, with 95% intervals.');
    svg.append('g').attr('transform', `translate(0,${H - m.b})`).call(d3.axisBottom(x).ticks(Math.max(2, Math.floor(W / 90))).tickSizeOuter(0));
    svg.append('text').attr('class', 'dr-axis-label').attr('x', W - m.r).attr('y', H - 2).attr('text-anchor', 'end').text('strength (log-odds vs. an average queen)');
    svg.append('line').attr('x1', x(0)).attr('x2', x(0)).attr('y1', m.t).attr('y2', H - m.b).style('stroke', 'var(--cds-chart-reference)');
    const tip = drTip(el);
    const g = svg.append('g').selectAll('g').data(rows).join('g').attr('transform', (r, i) => `translate(0,${m.t + i * row + row / 2})`);
    g.append('text').attr('class', 'dr-axis-label').attr('x', m.l - 10).attr('y', 4).attr('text-anchor', 'end').text((r) => r.name);
    g.append('line').attr('x1', (r) => x(+r.lo)).attr('x2', (r) => x(+r.hi)).style('stroke', dash.colors[0]).attr('stroke-width', 2).attr('stroke-linecap', 'round').attr('opacity', 0.5);
    g.append('circle').attr('cx', (r) => x(+r.rating)).attr('r', 4.5).style('fill', dash.colors[0]).style('stroke', 'var(--color-bg)').attr('stroke-width', 2);
    g.append('rect').attr('x', 0).attr('y', -row / 2).attr('width', W).attr('height', row).attr('fill', 'transparent')
      .on('pointermove', (event, r) => tip.show(event, [r.name, `Strength ${f2(r.rating)} (${f2(r.lo)} to ${f2(r.hi)})`,
        `${r.wins} won, ${r.losses} lost${+r.ties ? `, ${r.ties} tied` : ''} in ${r.n_lipsyncs} lip syncs`]))
      .on('pointerleave', () => tip.hide());
  });

  dash.draw('lipsync-effects-body', (tb) => {
    const d = dash.data('lipsync_effects');
    if (d.status !== 'ok') { tb.replaceChildren(); return; }
    tb.replaceChildren(...d.data.map((r) => {
      const tr = document.createElement('tr'); tr.dataset.key = r.name;
      [[r.meaning || r.name], [f2(r.estimate), 1], [r.lo == null ? '–' : `${f2(r.lo)} to ${f2(r.hi)}`, 1]].forEach(([v, num]) => {
        const td = document.createElement('td'); if (num) td.className = 'num'; td.textContent = v; td.style.whiteSpace = num ? 'nowrap' : 'normal'; tr.append(td);
      });
      return tr;
    }));
  });
})();
