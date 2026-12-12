// Overview tab: the whole show. Headline numbers, seasons per year, the show over time,
// franchises compared, where returning queens come from, records, and songs.
// The records and songs draws are shared with the Franchises tab (scoped by data-scope).

(function () {
  const pct = drPct;
  const f1 = d3.format('.1f');
  const formats = [['main', 'Main seasons'], ['all_stars', 'All Stars'], ['versus', 'Versus (several franchises)']];
  const formatLabel = Object.fromEntries(formats);
  window.drFormats = formats;

  // ---------- headline numbers
  const one = (field) => (el) => {
    const d = dash.data('summary');
    el.classList.toggle('dash-skeleton', d.status === 'loading');
    if (d.status !== 'ok' || !d.data.length) { el.textContent = d.status === 'error' ? '—' : ''; return; }
    el.textContent = field.endsWith('year') ? String(d.data[0][field]) : drFmt(+d.data[0][field]);
  };
  [['n-seasons', 'seasons'], ['n-franchises', 'franchises'], ['first-year', 'first_year'], ['last-year', 'last_year'],
   ['n-queens', 'queens'], ['n-lipsyncs2', 'lipsyncs'], ['n-multi', 'multi_franchise_queens'],
   ['t-seasons', 'seasons'], ['t-franchises', 'franchises'], ['t-queens', 'queens'], ['t-episodes', 'episodes'],
   ['t-lipsyncs', 'lipsyncs']].forEach(([name, field]) => dash.draw(name, one(field)));

  const legend = (el) => el.replaceChildren(...formats.map(([, label], i) => {
    const s = document.createElement('span'); const sw = document.createElement('i');
    sw.className = 'dr-swatch'; sw.style.background = dash.colors[i];
    s.append(sw, document.createTextNode(label)); return s;
  }));
  dash.draw('growth-legend', legend);

  // ---------- seasons per year, by format
  dash.calc('seasons_by_year', {
    inputs: ['seasons'],
    fn: (seasons) => {
      const counts = d3.rollup(seasons, (v) => v.length, (r) => +r.year, (r) => r.format);
      const rows = [];
      for (const [year, byFormat] of counts) for (const [format] of formats) rows.push({ year, format, n: byFormat.get(format) || 0 });
      return rows.sort((a, b) => a.year - b.year);
    },
  });

  dash.draw('growth', (el) => {
    const d = dash.data('seasons_by_year');
    el.querySelectorAll('svg').forEach((n) => n.remove());
    drMessage(el, d.status, 'The seasons');
    if (d.status !== 'ok') return;
    const rows = d.data, years = [...new Set(rows.map((r) => r.year))];
    const keys = formats.map(([k]) => k);
    const wide = years.map((y) => Object.fromEntries([['year', y], ...keys.map((k) => [k, (rows.find((r) => r.year === y && r.format === k) || {}).n || 0])]));
    const stack = d3.stack().keys(keys)(wide);
    const W = el.clientWidth, H = 220, m = { t: 8, r: 8, b: 24, l: 28 };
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
        .on('pointermove', (event, s) => tip.show(event, [String(s.data.year), ...formats.map(([k, label]) => `${label}: ${s.data[k]}`)]))
        .on('pointerleave', () => tip.hide());
    });
  });

  // ---------- per-season measures, used by the trend chart and the franchise tab
  dash.calc('season_stats', {
    inputs: ['seasons', 'season_records', 'winner_favourite_from'],
    fn: (seasons, records, fav) => {
      const bySeason = d3.group(records, (r) => r.season_id);
      const favBy = new Map(fav.map((r) => [r.season_id, r]));
      return seasons.map((s) => {
        const rs = bySeason.get(s.season_id) || [];
        const w = rs.find((r) => r.is_winner);
        const ages = rs.map((r) => r.age).filter((a) => a != null);
        const f = favBy.get(s.season_id);
        return {
          ...s,
          date: new Date(s.premiere_date),
          lipsyncs_per_episode: s.n_episodes ? s.n_lipsyncs / s.n_episodes : null,
          tie_share: s.n_lipsyncs ? s.n_ties / s.n_lipsyncs : null,
          winner_wins: w ? w.wins : null,
          winner_bottoms: w ? w.bottoms : null,
          winner_age: w ? w.age : null,
          mean_age: ages.length >= rs.length / 2 && ages.length ? d3.mean(ages) : null,
          favourite_from: f ? f.episode : undefined,
          favourite_share: f ? f.share_of_season : undefined,
        };
      });
    },
  });

  const METRICS = [
    ['n_queens', 'Queens in the cast', drFmt],
    ['n_episodes', 'Episodes', drFmt],
    ['lipsyncs_per_episode', 'Lip syncs per episode', f1],
    ['tie_share', 'Share of lip syncs ending in a tie', pct],
    ['winner_wins', "Winner's challenge wins", drFmt],
    ['winner_bottoms', 'Times the winner was in the bottom', drFmt],
    ['winner_age', "Winner's age", drFmt],
    ['mean_age', 'Average age of the cast', f1],
  ];
  const metric = () => METRICS.find(([k]) => k === dash.params().metric) || METRICS[0];

  dash.draw('trend-select', (sel) => {
    if (!sel.options.length) {
      METRICS.forEach(([k, label]) => sel.append(new Option(label, k)));
      sel.onchange = () => dash.setParams({ metric: sel.value });
    }
    sel.value = metric()[0];
  });

  // filters: formats shown (tf, default all), one franchise (tfr), lines (tl: trend, avg)
  const shownFormats = () => {
    const v = dash.params().tf;
    return v ? v.split(',').filter((k) => formatLabel[k]) : formats.map(([k]) => k);
  };
  const lines = () => (dash.params().tl ?? 'trend').split(',').filter(Boolean);
  const toggle = (list, k) => (list.includes(k) ? list.filter((x) => x !== k) : [...list, k]);
  const colorOf = (format) => dash.colors[Math.max(0, formats.findIndex(([k]) => k === format))];

  dash.draw('trend-franchise', (sel) => {
    const d = dash.data('season_stats');
    if (d.status !== 'ok') return;
    const fr = d3.groups(d.data, (r) => r.franchise_id).map(([id, ss]) => [id, ss[0].franchise, ss.length])
      .filter(([, , n]) => n >= 2).sort((x, y) => d3.ascending(x[1], y[1]));
    if (sel.options.length !== fr.length + 1) {
      sel.replaceChildren(new Option('All franchises', ''), ...fr.map(([id, name, n]) => new Option(`${name} (${n})`, id)));
      sel.onchange = () => dash.setParams({ tfr: sel.value || null });
    }
    sel.value = dash.params().tfr || '';
  });

  dash.draw('trend-filters', (el) => {
    const shown = shownFormats(), ls = lines();
    const fseg = document.createElement('span'); fseg.className = 'dr-seg dr-toggles'; fseg.setAttribute('role', 'group'); fseg.setAttribute('aria-label', 'Formats shown');
    const short = { main: 'Main', all_stars: 'All Stars', versus: 'Versus' };
    formats.forEach(([k, label]) => {
      const b = document.createElement('button'); b.type = 'button'; b.setAttribute('aria-pressed', String(shown.includes(k)));
      const sw = document.createElement('i'); sw.className = 'dr-swatch'; sw.style.background = colorOf(k);
      b.append(sw, document.createTextNode(short[k])); b.title = label;
      b.onclick = () => {
        const next = toggle(shown, k);
        dash.setParams({ tf: next.length === formats.length ? null : (next.join(',') || 'none') });
      };
      fseg.append(b);
    });
    const lseg = document.createElement('span'); lseg.className = 'dr-seg'; lseg.setAttribute('role', 'group'); lseg.setAttribute('aria-label', 'Lines');
    [['trend', 'Trend lines'], ['avg', 'Yearly average']].forEach(([k, label]) => {
      const b = document.createElement('button'); b.type = 'button'; b.textContent = label; b.setAttribute('aria-pressed', String(ls.includes(k)));
      b.onclick = () => { const next = toggle(ls, k).join(','); dash.setParams({ tl: next === 'trend' ? null : next }); };
      lseg.append(b);
    });
    const l1 = document.createElement('span'); l1.className = 'dr-muted'; l1.textContent = 'Show';
    const l2 = document.createElement('span'); l2.className = 'dr-muted'; l2.textContent = 'Lines';
    el.replaceChildren(l1, fseg, l2, lseg);
  });

  // straight-line fit of y on time (in years), with the 95% band of the fitted line
  const fitLine = (pts) => {
    const n = pts.length;
    if (n < 4) return null;
    const mx = d3.mean(pts, (p) => p.t), my = d3.mean(pts, (p) => p.y);
    const sxx = d3.sum(pts, (p) => (p.t - mx) ** 2);
    if (sxx < 4) return null;   // under ~2 years of spread: no meaningful trend
    const b = d3.sum(pts, (p) => (p.t - mx) * (p.y - my)) / sxx, a = my - b * mx;
    const s2 = d3.sum(pts, (p) => (p.y - a - b * p.t) ** 2) / (n - 2);
    const tq = n - 2 >= 30 ? 1.96 : [12.71, 4.30, 3.18, 2.78, 2.57, 2.45, 2.36, 2.31, 2.26, 2.23, 2.20, 2.18, 2.16, 2.14, 2.13, 2.12, 2.11, 2.10, 2.09, 2.09, 2.08, 2.07, 2.07, 2.06, 2.06, 2.06, 2.05, 2.05, 2.05][n - 3];
    const t0 = d3.min(pts, (p) => p.t), t1 = d3.max(pts, (p) => p.t);
    const grid = d3.range(0, 41).map((i) => t0 + ((t1 - t0) * i) / 40);
    const band = grid.map((t) => {
      const se = Math.sqrt(s2 * (1 / n + (t - mx) ** 2 / sxx)); const v = a + b * t;
      return { t, v, lo: v - tq * se, hi: v + tq * se };
    });
    const seB = Math.sqrt(s2 / sxx);
    return { a, b, band, n, t0, t1, sure: Math.abs(b) > tq * seB };
  };
  const yearOf = (date) => date.getFullYear() + (date - new Date(date.getFullYear(), 0, 1)) / 31557600000;

  const trendRows = () => {
    const d = dash.data('season_stats');
    if (d.status !== 'ok') return null;
    const [key] = metric(), shown = shownFormats(), fr = dash.params().tfr;
    return d.data.filter((r) => r[key] != null && !Number.isNaN(r[key]) && shown.includes(r.format) && (!fr || r.franchise_id === fr));
  };

  dash.draw('trend', (el) => {
    const d = dash.data('season_stats');
    el.querySelectorAll('svg, .dr-note').forEach((n) => n.remove());
    drMessage(el, d.status, 'The season measures');
    if (d.status !== 'ok') return;
    const [key, label, f] = metric();
    const rows = trendRows();
    if (!rows.length) {
      const p = document.createElement('p'); p.className = 'dr-muted dr-note'; p.textContent = 'No seasons match these filters.'; el.append(p); return;
    }
    const ls = lines();
    const fits = ls.includes('trend')
      ? d3.groups(rows, (r) => r.format).map(([fmt, rs]) => [fmt, fitLine(rs.map((r) => ({ t: yearOf(r.date), y: r[key] })))]).filter(([, ft]) => ft)
      : [];
    const W = el.clientWidth, H = 260, m = { t: 10, r: 12, b: 26, l: 40 };
    const x = d3.scaleTime().domain(d3.extent(rows, (r) => r.date)).nice().range([m.l, W - m.r]);
    const lo = d3.min([d3.min(rows, (r) => r[key]), ...fits.map(([, ft]) => d3.min(ft.band, (p) => p.lo))]);
    const hi = d3.max([d3.max(rows, (r) => r[key]), ...fits.map(([, ft]) => d3.max(ft.band, (p) => p.hi))]);
    const y = d3.scaleLinear().domain([Math.min(0, lo), hi]).nice().range([H - m.b, m.t]);
    const tx = (t) => x(new Date((t - 1970) * 31557600000));
    const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H).attr('role', 'img')
      .attr('aria-label', `Dots: ${label} for every season shown, by premiere date, coloured by format`
        + (fits.length ? '; straight trend lines per format with 95% bands' : '') + (ls.includes('avg') ? '; a grey line for the yearly average' : '') + '.');
    svg.append('g').attr('class', 'dr-grid').attr('transform', `translate(${m.l},0)`)
      .call(d3.axisLeft(y).ticks(4).tickSize(-(W - m.l - m.r)).tickFormat('')).call((g) => g.select('.domain').remove());
    svg.append('g').attr('transform', `translate(0,${H - m.b})`).call(d3.axisBottom(x).ticks(Math.max(2, Math.floor(W / 80))).tickSizeOuter(0));
    svg.append('g').attr('transform', `translate(${m.l},0)`).call(d3.axisLeft(y).ticks(4).tickFormat(f).tickSizeOuter(0)).call((g) => g.select('.domain').remove());
    if (ls.includes('avg')) {
      const byYear = d3.rollups(rows, (v) => d3.mean(v, (r) => r[key]), (r) => +r.year).sort((a, b) => a[0] - b[0]);
      svg.append('path').datum(byYear).attr('fill', 'none').style('stroke', 'var(--cds-chart-reference)').attr('stroke-width', 2)
        .attr('d', d3.line().x(([yr]) => x(new Date(yr, 6, 1))).y(([, v]) => y(v)));
    }
    for (const [fmt, ft] of fits) {
      svg.append('path').datum(ft.band).style('fill', colorOf(fmt)).attr('opacity', 0.12)
        .attr('d', d3.area().x((p) => tx(p.t)).y0((p) => y(p.lo)).y1((p) => y(p.hi)));
      svg.append('path').datum(ft.band).attr('fill', 'none').style('stroke', colorOf(fmt)).attr('stroke-width', 2)
        .attr('stroke-dasharray', ft.sure ? null : '5 4')
        .attr('d', d3.line().x((p) => tx(p.t)).y((p) => y(p.v)));
    }
    const tip = drTip(el);
    svg.append('g').style('pointer-events', 'none').selectAll('circle').data(rows).join('circle')
      .attr('cx', (r) => x(r.date)).attr('cy', (r) => y(r[key])).attr('r', 4.5)
      .style('fill', (r) => colorOf(r.format)).style('stroke', 'var(--color-bg)').attr('stroke-width', 1.5);
    // invisible, finger-sized hit areas over the dots
    svg.append('g').selectAll('circle').data(rows).join('circle')
      .attr('cx', (r) => x(r.date)).attr('cy', (r) => y(r[key])).attr('r', 11).attr('fill', 'transparent')
      .style('cursor', 'pointer')
      .on('pointermove', (event, r) => tip.show(event, [r.label, `${label}: ${f(r[key])}`, `${formatLabel[r.format]}, ${r.year}`], { action: 'open the season' }))
      .on('pointerleave', () => tip.hide())
      .on('click', (event, r) => tip.go(event, () => dash.go({ tab: 'seasons', season: r.season_id })));
  });

  // the trend lines in words: start and end of each fitted line
  dash.draw('trend-summary', (el) => {
    const rows = trendRows();
    if (!rows || !rows.length || !lines().includes('trend')) { el.replaceChildren(); return; }
    const [key, , fm] = metric();
    const f = fm === drFmt ? d3.format('.1f') : fm;   // a fitted line has fractions
    const parts = [];
    for (const [fmt] of formats) {
      const rs = rows.filter((r) => r.format === fmt);
      if (!rs.length) continue;
      const ft = fitLine(rs.map((r) => ({ t: yearOf(r.date), y: r[key] })));
      const p = document.createElement('p');
      if (!ft) p.textContent = `${formatLabel[fmt]}: too few seasons for a trend (${rs.length}).`;
      else {
        const y0 = Math.floor(ft.t0), y1 = Math.floor(ft.t1), v0 = ft.a + ft.b * ft.t0, v1 = ft.a + ft.b * ft.t1;
        p.textContent = `${formatLabel[fmt]} (${ft.n} seasons): from ${f(v0)} in ${y0} to ${f(v1)} in ${y1}`
          + (ft.sure ? '.' : ', but a flat line fits about as well (dashed).');
      }
      parts.push(p);
    }
    el.replaceChildren(...parts);
  });

  // ---------- franchises compared
  dash.draw('franchise-table', (table) => {
    const st = drReady('season_stats');
    drMessage(table.parentElement, st, 'The franchises');
    if (st !== 'ok') { table.replaceChildren(); return; }
    const rows = d3.groups(dash.data('season_stats').data, (r) => r.franchise_id).map(([fid, ss]) => {
      const done = ss.filter((s) => s.favourite_from !== undefined);
      return {
        franchise_id: fid, name: ss[0].franchise, format: ss[0].format, seasons: ss.length,
        first: d3.min(ss, (s) => s.year), latest: d3.max(ss, (s) => s.year),
        queens: d3.sum(ss, (s) => s.n_queens), episodes: d3.sum(ss, (s) => s.n_episodes),
        lipsyncs: d3.sum(ss, (s) => s.n_lipsyncs),
        tie_share: d3.sum(ss, (s) => s.n_lipsyncs) ? d3.sum(ss, (s) => s.n_ties) / d3.sum(ss, (s) => s.n_lipsyncs) : null,
        favoured: done.length ? done.filter((s) => s.favourite_from != null).length / done.length : null,
      };
    });
    drTable(table, rows, [
      { key: 'name', label: 'Franchise', cell: (r) => drFranchiseLink(r.franchise_id, r.name) },
      { key: 'format', label: 'Kind', cell: (r) => ({ main: 'Main', all_stars: 'All Stars', versus: 'Versus' })[r.format] },
      { key: 'seasons', label: 'Seasons', num: true },
      { key: 'first', label: 'Since', num: true, cell: (r) => String(r.first) },
      { key: 'queens', label: 'Queens', num: true },
      { key: 'episodes', label: 'Episodes', num: true },
      { key: 'lipsyncs', label: 'Lip syncs', num: true },
      { key: 'tie_share', label: 'Ties', num: true, cell: (r) => (r.tie_share == null ? '–' : pct(r.tie_share)) },
      { key: 'favoured', label: 'Winner was favourite', num: true, cell: (r) => (r.favoured == null ? '–' : pct(r.favoured)) },
    ], { sort: 'seasons', dir: -1 });
  });

  // ---------- where returning queens come from
  dash.calc('returns', {
    inputs: ['season_records', 'seasons'],
    fn: (records, seasons) => {
      const sBy = new Map(seasons.map((s) => [s.season_id, s]));
      const byQueen = d3.group(records, (r) => r.queen_id);
      const out = new Map();
      for (const [, rs] of byQueen) {
        const main = rs.find((r) => sBy.get(r.season_id).format === 'main');
        if (!main) continue;
        const origin = sBy.get(main.season_id);
        const later = rs.map((r) => sBy.get(r.season_id).format);
        const as = later.includes('all_stars'), vs = later.includes('versus');
        const o = out.get(origin.franchise_id) || { franchise_id: origin.franchise_id, name: origin.franchise, queens: 0, as_only: 0, vs_only: 0, both: 0 };
        o.queens += 1;
        if (as && vs) o.both += 1; else if (as) o.as_only += 1; else if (vs) o.vs_only += 1;
        out.set(origin.franchise_id, o);
      }
      return [...out.values()].map((o) => ({ ...o, returned: o.as_only + o.vs_only + o.both }))
        .filter((o) => o.returned > 0).sort((a, b) => b.returned - a.returned);
    },
  });
  const returnKeys = [['as_only', 'All Stars only'], ['both', 'All Stars and versus'], ['vs_only', 'Versus only']];
  dash.draw('returns-legend', (el) => el.replaceChildren(...returnKeys.map(([, label], i) => {
    const s = document.createElement('span'); const sw = document.createElement('i');
    sw.className = 'dr-swatch'; sw.style.background = dash.colors[[1, 5, 2][i]];
    s.append(sw, document.createTextNode(label)); return s;
  })));
  dash.draw('returns', (el) => {
    const d = dash.data('returns');
    el.querySelectorAll('svg').forEach((n) => n.remove());
    drMessage(el, d.status, 'The returning queens');
    if (d.status !== 'ok') return;
    const rows = d.data;
    const probe = d3.select(el).append('svg').attr('width', 0).attr('height', 0);
    const lw = d3.max(rows, (r) => probe.append('text').attr('class', 'dr-axis-label').text(r.name).node().getComputedTextLength()) || 80;
    probe.remove();
    const W = el.clientWidth, narrow = W < 560; // on phones the names go above the bars
    const row = narrow ? 40 : 26, top = narrow ? 18 : 4, m = { t: 4, r: 70, b: 24, l: narrow ? 0 : lw + 12 }, H = m.t + rows.length * row + m.b;
    const x = d3.scaleLinear().domain([0, d3.max(rows, (r) => r.returned)]).nice().range([m.l, W - m.r]);
    const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H).attr('role', 'img')
      .attr('aria-label', 'Stacked bars: for each franchise, how many of its queens were later cast in All Stars, versus seasons, or both.');
    svg.append('g').attr('transform', `translate(0,${H - m.b})`).call(d3.axisBottom(x).ticks(Math.max(2, Math.floor(W / 90))).tickSizeOuter(0));
    const tip = drTip(el);
    const g = svg.append('g').selectAll('g').data(rows).join('g').attr('transform', (r, i) => `translate(0,${m.t + i * row})`);
    g.append('text').attr('class', 'dr-axis-label').attr('x', narrow ? 0 : m.l - 8).attr('y', narrow ? 13 : row / 2 + 4)
      .attr('text-anchor', narrow ? 'start' : 'end').text((r) => r.name);
    g.each(function (r) {
      let x0 = 0;
      returnKeys.forEach(([k], i) => {
        if (!r[k]) return;
        d3.select(this).append('rect').attr('x', x(x0) + (x0 ? 1 : 0)).attr('y', top).attr('height', row - top - 4)
          .attr('width', Math.max(1, x(x0 + r[k]) - x(x0) - (x0 ? 1 : 0))).attr('rx', 2).style('fill', dash.colors[[1, 5, 2][i]]);
        x0 += r[k];
      });
    });
    g.append('text').attr('class', 'dr-axis-label').attr('x', (r) => x(r.returned) + 6).attr('y', (top + row - 4) / 2 + 4)
      .text((r) => `${r.returned} (${pct(r.returned / r.queens)})`);
    g.append('rect').attr('x', 0).attr('width', W).attr('height', row).attr('fill', 'transparent')
      .on('pointermove', (event, r) => tip.show(event, [r.name, `${r.returned} of ${r.queens} queens came back (${pct(r.returned / r.queens)})`,
        ...returnKeys.map(([k, label]) => `${label}: ${r[k]}`)]))
      .on('pointerleave', () => tip.hide());
  });

  // ---------- records (whole show, or one franchise: data-scope="franchise")
  const scopeSeasons = (el) => {
    if (el.dataset.scope !== 'franchise') return null;
    const fid = drFranchise();
    return new Set(dash.data('seasons').data.filter((s) => s.franchise_id === fid).map((s) => s.season_id));
  };
  dash.draw('records', (el) => {
    const st = drReady('season_records', 'seasons');
    drMessage(el, st, 'The records');
    if (st !== 'ok') { el.querySelectorAll('.dr-card').forEach((n) => n.remove()); return; }
    const only = scopeSeasons(el);
    // The Switch (Chile) runs on duels, so its win and lip sync counts aren't comparable: kept
    // out of the show-wide records, as from the models, and shown on its own franchise page.
    const sBy = drBy('seasons', 'season_id');
    const recs = dash.data('season_records').data.filter((r) => (only ? only.has(r.season_id) : sBy.get(r.season_id).franchise_id !== 'cl'));
    const winners = recs.filter((r) => r.is_winner);
    const careers = d3.rollups(recs, (v) => ({ name: v[0].name, queen_id: v[0].queen_id, seasons: v.length,
      ls: d3.sum(v, (r) => r.ls_won + r.ls_lost), ls_won: d3.sum(v, (r) => r.ls_won), wins: d3.sum(v, (r) => r.wins) }), (r) => r.queen_id).map(([, v]) => v);
    const top = (rows, value, dir = -1, n = 5) => [...rows].filter((r) => value(r) != null).sort((a, b) => (value(a) - value(b)) * dir).slice(0, n);
    const cards = [
      ['Most challenge wins in one season', top(recs, (r) => r.wins), (r) => `${r.wins}`, true],
      ['Most lip syncs won in one season', top(recs, (r) => r.ls_won), (r) => `${r.ls_won}`, true],
      ['Winners who were in the bottom most', top(winners.filter((r) => r.bottoms > 0), (r) => r.bottoms), (r) => `${r.bottoms}×`, true],
      ['Winners with the fewest challenge wins', top(winners, (r) => r.wins, 1), (r) => `${r.wins}`, true],
      ['Most challenge wins, across seasons', top(careers.filter((r) => r.wins > 0), (r) => r.wins), (r) => `${r.wins}`, false],
      ['Most lip syncs, across seasons', top(careers.filter((r) => r.ls > 0), (r) => r.ls), (r) => `${r.ls} (${r.ls_won} won)`, false],
    ];
    el.querySelectorAll('.dr-card').forEach((n) => n.remove());
    el.append(...cards.map(([title, rows, value, withSeason]) => {
      const card = document.createElement('div'); card.className = 'dr-card dr-record';
      const h = document.createElement('b'); h.textContent = title;
      const ol = document.createElement('ol');
      rows.forEach((r) => {
        const li = document.createElement('li'); const row = document.createElement('div'); row.className = 'dr-record-row';
        const who = drQueenFaced(r.queen_id, r.name, 'xs');
        if (withSeason) { const s = document.createElement('span'); s.className = 'dr-muted'; s.append(' · ', drSeasonLink(r.season_id, !!only)); who.lastChild.append(s); }
        const v = document.createElement('span'); v.className = 'dr-record-value'; v.textContent = value(r);
        row.append(who, v); li.append(row); ol.append(li);
      });
      card.append(h, ol); return card;
    }));
  });

  // ---------- songs and artists (whole show, or one franchise)
  const songTable = (by) => (table) => {
    const st = drReady('lipsyncs', 'seasons');
    drMessage(table.parentElement, st, 'The lip syncs');
    if (st !== 'ok') { table.replaceChildren(); return; }
    const only = scopeSeasons(table);
    const sBy = drBy('seasons', 'season_id');
    const ls = dash.data('lipsyncs').data.filter((l) => l.song && (!only || only.has(l.season_id)));
    const nFranchises = (v) => new Set(v.map((l) => (sBy.get(l.season_id) || {}).franchise_id)).size;
    if (by === 'song') {
      const rows = d3.rollups(ls, (v) => ({ song: v[0].song, artist: v[0].artist || '–', n: v.length, last: v[v.length - 1].season_id }),
        (l) => `${l.song}|${l.artist}`).map(([, v]) => v).filter((r) => r.n > 1);
      drTable(table, rows, [
        { key: 'song', label: 'Song' }, { key: 'artist', label: 'Artist' }, { key: 'n', label: 'Times', num: true },
        { key: 'last', label: 'Last used', cell: (r) => drSeasonLink(r.last, !!only), nosort: true },
      ], { sort: 'n', dir: -1, limit: 12, empty: 'No song was used twice.' });
    } else {
      const rows = d3.rollups(ls.filter((l) => l.artist), (v) => ({ artist: v[0].artist, n: v.length, franchises: nFranchises(v) }),
        (l) => l.artist).map(([, v]) => v);
      drTable(table, rows, [
        { key: 'artist', label: 'Artist' }, { key: 'n', label: 'Lip syncs', num: true }, { key: 'franchises', label: 'Franchises', num: true },
      ], { sort: 'n', dir: -1, limit: 12, empty: 'No artists recorded.' });
    }
  };
  dash.draw('songs', songTable('song'));
  dash.draw('artists', songTable('artist'));

  // ---------- every winner: a gallery of faces in gold rings, in broadcast order
  const winners = () => {
    const recs = dash.data('season_records'), ss = dash.data('seasons');
    if (recs.status !== 'ok' || ss.status !== 'ok') return null;
    const sBy = drBy('seasons', 'season_id');
    return recs.data.filter((r) => r.is_winner && sBy.has(r.season_id))
      .map((r) => ({ ...r, s: sBy.get(r.season_id) }))
      .sort((a, b) => d3.descending(a.s.premiere_date, b.s.premiere_date) || d3.ascending(a.season_id, b.season_id) || d3.ascending(a.name, b.name));
  };
  const GALLERY_FIRST = 18;   // the newest; a button shows the rest
  let galleryAll = false;
  dash.draw('winners-gallery', (el) => {
    const ws = winners();
    drMessage(el, ws ? 'ok' : drReady('season_records', 'seasons'), 'The winners');
    el.querySelectorAll('a, .dr-gallery-more').forEach((n) => n.remove());
    if (!ws) return;
    const shown = galleryAll ? ws : ws.slice(0, GALLERY_FIRST);
    el.append(...shown.map((w) => {
      const a = drLink('', { tab: 'seasons', season: w.season_id }, 'dr-gallery-item');
      a.replaceChildren();
      const name = document.createElement('span'); name.className = 'dr-gallery-name'; name.textContent = w.name;
      const where = document.createElement('span'); where.className = 'dr-gallery-season'; where.textContent = `${drSeasonTag(w.season_id)} · ${w.s.year}`;
      a.append(drPortrait(w.queen_id, w.name, 'md', { gold: true }), name, where);
      a.title = `${w.name}, winner of ${drSeasonLabel(w.season_id)}`;
      return a;
    }));
    if (ws.length > GALLERY_FIRST) {
      const b = document.createElement('button'); b.type = 'button'; b.className = 'dr-button dr-gallery-more';
      b.textContent = galleryAll ? 'Show only the newest' : `Show all ${ws.length} winners`;
      b.setAttribute('aria-expanded', String(galleryAll));
      b.onclick = () => { galleryAll = !galleryAll; dash.setParams({}); if (!galleryAll) el.scrollIntoView({ block: 'start' }); };
      el.append(b);
    }
  });
  dash.draw('winners-gallery-note', (el) => {
    const ws = winners();
    if (!ws) { el.textContent = ''; return; }
    const multi = d3.rollups(ws, (v) => v.length, (w) => w.queen_id).filter(([, n]) => n > 1);
    const named = multi.map(([id, n]) => `${ws.find((w) => w.queen_id === id).name} (${n})`);
    const ties = d3.rollups(ws, (v) => v.length, (w) => w.season_id).filter(([, n]) => n > 1).map(([sid]) => drSeasonLabel(sid));
    el.textContent = `${ws.length} crowns.` + (named.length ? ` Won more than one: ${named.join(', ')}.` : '')
      + (ties.length ? ` Shared crowns: ${ties.join(', ')}.` : '') + ' Photos: Wikimedia Commons; credits on each queen\'s page.';
  });

  // ---------- ask about the queens: random questions the search answers, and a box to ask one
  let askSeed = Math.floor(Math.random() * 2 ** 31);
  dash.draw('ask-form', (form) => {
    if (form._wired) return;
    form._wired = true;
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      const v = form.elements.q.value.trim();
      if (v) dash.go({ tab: 'queens', find: v });
    });
  });
  dash.draw('ask-shuffle', (b) => {
    if (b._wired) return;
    b._wired = true;
    b.addEventListener('click', () => { askSeed = Math.floor(Math.random() * 2 ** 31); askCards(document.querySelector('[data-draw="ask-cards"]')); });
  });
  dash.draw('ask-cards', (el) => askCards(el));
  function askCards(el) {
    const idx = drAskIndex();
    if (!idx) {
      el.replaceChildren(...Array.from({ length: 6 }, () => { const d = document.createElement('div'); d.className = 'dr-card dr-ask-card dash-skeleton'; return d; }));
      return;
    }
    const qs = drAsk.suggest('', idx, { seed: askSeed, fixed: false, limit: 6 });
    el.replaceChildren(...qs.map((x) => {
      const p = drAsk.parse(x.text, idx);
      const hits = p.about ? [] : drAsk.run(p.conds, idx, { sort: p.sort });
      const said = drAsk.answer(p, hits, idx).map((y) => (typeof y === 'string' ? y : y.queen.name)).join('');
      const a = drLink('', { tab: 'queens', find: x.text }, 'dr-card dr-ask-card');
      a.textContent = '';
      const q = document.createElement('span'); q.className = 'dr-ask-q'; q.textContent = x.text.replace(/^./, (c) => c.toUpperCase());
      const ans = document.createElement('span'); ans.className = 'dr-ask-a'; ans.textContent = said;
      const more = document.createElement('span'); more.className = 'dr-ask-more';
      more.textContent = x.ranked ? 'See the ranking →' : x.n == null ? 'See the answer →' : `See ${x.n === 1 ? 'her' : `all ${drFmt(x.n)}`} →`;
      a.append(q, ans, more);
      return a;
    }));
  }
})();
