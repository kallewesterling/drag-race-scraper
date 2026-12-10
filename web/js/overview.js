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
  dash.draw('trend-legend', legend);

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

  dash.draw('trend', (el) => {
    const d = dash.data('season_stats');
    el.querySelectorAll('svg').forEach((n) => n.remove());
    drMessage(el, d.status, 'The season measures');
    if (d.status !== 'ok') return;
    const [key, label, f] = metric();
    const rows = d.data.filter((r) => r[key] != null && !Number.isNaN(r[key]));
    const W = el.clientWidth, H = 260, m = { t: 10, r: 12, b: 26, l: 40 };
    const x = d3.scaleTime().domain(d3.extent(rows, (r) => r.date)).nice().range([m.l, W - m.r]);
    const y = d3.scaleLinear().domain([Math.min(0, d3.min(rows, (r) => r[key])), d3.max(rows, (r) => r[key])]).nice().range([H - m.b, m.t]);
    const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H).attr('role', 'img')
      .attr('aria-label', `Dots: ${label} for every season, by premiere date, coloured by format; the line is the yearly average.`);
    svg.append('g').attr('class', 'dr-grid').attr('transform', `translate(${m.l},0)`)
      .call(d3.axisLeft(y).ticks(4).tickSize(-(W - m.l - m.r)).tickFormat('')).call((g) => g.select('.domain').remove());
    svg.append('g').attr('transform', `translate(0,${H - m.b})`).call(d3.axisBottom(x).ticks(Math.max(2, Math.floor(W / 80))).tickSizeOuter(0));
    svg.append('g').attr('transform', `translate(${m.l},0)`).call(d3.axisLeft(y).ticks(4).tickFormat(f).tickSizeOuter(0)).call((g) => g.select('.domain').remove());
    // yearly average, as a quiet reference line
    const byYear = d3.rollups(rows, (v) => d3.mean(v, (r) => r[key]), (r) => +r.year).sort((a, b) => a[0] - b[0]);
    svg.append('path').datum(byYear).attr('fill', 'none').style('stroke', 'var(--cds-chart-reference)').attr('stroke-width', 2)
      .attr('d', d3.line().x(([yr]) => x(new Date(yr, 6, 1))).y(([, v]) => y(v)));
    const color = (r) => dash.colors[Math.max(0, formats.findIndex(([k]) => k === r.format))];
    const tip = drTip(el);
    svg.append('g').selectAll('circle').data(rows).join('circle')
      .attr('cx', (r) => x(r.date)).attr('cy', (r) => y(r[key])).attr('r', 4.5)
      .style('fill', color).style('stroke', 'var(--color-bg)').attr('stroke-width', 1.5)
      .style('cursor', 'pointer')
      .on('pointermove', (event, r) => tip.show(event, [r.label, `${label}: ${f(r[key])}`, `${formatLabel[r.format]}, ${r.year}`]))
      .on('pointerleave', () => tip.hide())
      .on('click', (event, r) => dash.go({ tab: 'seasons', season: r.season_id }));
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
    sw.className = 'dr-swatch'; sw.style.background = dash.colors[[0, 6, 1][i]];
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
          .attr('width', Math.max(1, x(x0 + r[k]) - x(x0) - (x0 ? 1 : 0))).attr('rx', 2).style('fill', dash.colors[[0, 6, 1][i]]);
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
        const who = document.createElement('span'); who.append(drQueenLink(r.queen_id, r.name));
        if (withSeason) { const s = document.createElement('span'); s.className = 'dr-muted'; s.append(' · ', drSeasonLink(r.season_id, !!only)); who.append(s); }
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
})();
