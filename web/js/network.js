// Networks: how queens and franchises connect.
//   Overview: degrees of separation between two queens (shared seasons), and the franchises
//   joined by the queens they share. Queens tab: a queen's lip sync web.
// Everything is computed here from career_seasons (cast only) and lipsyncs, after the
// spoiler filter, so hidden seasons add no links.

(function () {
  const formatIndex = { main: 0, all_stars: 1, versus: 2 };
  const colorOf = (fmt) => dash.colors[formatIndex[fmt] ?? 0];

  // ---------- the cast-mate graph: queens and seasons, from the seasons each was cast in
  dash.calc('castmates', {
    inputs: ['career_seasons'],
    fn: (rows) => {
      const cast = rows.filter((r) => r.cast);
      const seasonsOf = d3.group(cast, (r) => r.queen_id);
      const queensIn = d3.group(cast, (r) => r.season_id);
      const name = new Map(cast.map((r) => [r.queen_id, r.name]));
      return [{ seasonsOf, queensIn, name, cast }];
    },
  });

  // breadth-first search from one queen: distance and the step that reached each queen
  const bfs = (g, from) => {
    const dist = new Map([[from, 0]]), via = new Map(), queue = [from], seen = new Set();
    for (let i = 0; i < queue.length; i++) {
      const q = queue[i];
      for (const r of g.seasonsOf.get(q) || []) {
        if (seen.has(r.season_id)) continue;
        seen.add(r.season_id);
        for (const o of g.queensIn.get(r.season_id)) {
          if (dist.has(o.queen_id)) continue;
          dist.set(o.queen_id, dist.get(q) + 1); via.set(o.queen_id, [q, r.season_id]); queue.push(o.queen_id);
        }
      }
    }
    return { dist, via };
  };

  // the whole graph's shape: components, average separation, the furthest pair
  dash.calc('castmate_stats', {
    inputs: ['castmates'],
    fn: ([g]) => {
      const queens = [...g.seasonsOf.keys()];
      const comp = new Map(); const sizes = [];
      for (const q of queens) {
        if (comp.has(q)) continue;
        const { dist } = bfs(g, q);
        for (const o of dist.keys()) comp.set(o, sizes.length);
        sizes.push(dist.size);
      }
      const big = sizes.indexOf(d3.max(sizes));
      const main = queens.filter((q) => comp.get(q) === big);
      let far = { d: 0 }, total = 0, pairs = 0;
      for (const q of main) {
        const { dist } = bfs(g, q);
        for (const [o, d] of dist) {
          if (o <= q) continue;
          total += d; pairs += 1;
          if (d > far.d) far = { d, a: q, b: o };
        }
      }
      const outside = queens.filter((q) => comp.get(q) !== big);
      const outsideSeasons = [...new Set(outside.flatMap((q) => g.seasonsOf.get(q).map((r) => r.season_id)))];
      return [{ n: queens.length, connected: main.length, mean: total / pairs, far, outsideSeasons }];
    },
  });

  const nameToId = () => {
    const d = dash.data('castmates');
    return d.status === 'ok' ? new Map([...d.data[0].name].map(([id, n]) => [n.toLowerCase(), id])) : new Map();
  };

  dash.draw('sep-inputs', (el) => {
    const d = dash.data('castmates'), st = dash.data('castmate_stats');
    if (d.status !== 'ok' || st.status !== 'ok') { el.replaceChildren(); return; }
    const g = d.data[0], { far } = st.data[0];
    const p = dash.params();
    const from = g.name.has(p.sepa) ? p.sepa : far.a, to = g.name.has(p.sepb) ? p.sepb : far.b;
    if (!el.querySelector('input')) {
      const list = document.createElement('datalist'); list.id = 'sep-names';
      list.append(...[...g.name.values()].sort(d3.ascending).map((n) => new Option(n)));
      const field = (key, label) => {
        const l = document.createElement('label'); l.className = 'dr-muted'; l.textContent = label;
        const i = document.createElement('input'); i.type = 'search'; i.className = 'dash-select dr-search'; i.setAttribute('list', 'sep-names');
        i.autocomplete = 'off'; i.dataset.key = key; i.setAttribute('aria-label', label);
        i.addEventListener('change', () => { const id = nameToId().get(i.value.trim().toLowerCase()); if (id) dash.setParams({ [key]: id }); });
        l.htmlFor = i.id = `sep-${key}`;
        return [l, i];
      };
      const swap = document.createElement('button'); swap.type = 'button'; swap.className = 'dr-button'; swap.textContent = '⇄ Swap';
      swap.onclick = () => { const q = dash.params(); dash.setParams({ sepa: q.sepb || far.b, sepb: q.sepa || far.a }); };
      const rnd = document.createElement('button'); rnd.type = 'button'; rnd.className = 'dr-button'; rnd.textContent = 'Two at random';
      rnd.onclick = () => {
        const ids = [...g.name.keys()];
        const pick = () => ids[Math.floor(Math.random() * ids.length)];
        dash.setParams({ sepa: pick(), sepb: pick() });
      };
      el.append(list, ...field('sepa', 'From'), ...field('sepb', 'To'), swap, rnd);
    }
    // a redraw must not wipe what is being typed
    [['sepa', from], ['sepb', to]].forEach(([k, id]) => { const i = el.querySelector(`[data-key="${k}"]`); if (i !== document.activeElement) i.value = g.name.get(id); });
  });

  dash.draw('sep-path', (el) => {
    const d = dash.data('castmates'), st = dash.data('castmate_stats');
    drMessage(el, d.status === 'ok' ? st.status : d.status, 'The cast-mate network');
    el.querySelectorAll('ol, .dr-sep-result').forEach((n) => n.remove());
    if (d.status !== 'ok' || st.status !== 'ok') return;
    const g = d.data[0], { far } = st.data[0], p = dash.params();
    const from = g.name.has(p.sepa) ? p.sepa : far.a, to = g.name.has(p.sepb) ? p.sepb : far.b;
    const { dist, via } = bfs(g, from);
    const res = document.createElement('p'); res.className = 'dr-sep-result';
    if (from === to) { res.textContent = 'Pick two different queens.'; el.append(res); return; }
    if (!dist.has(to)) {
      res.textContent = `${g.name.get(from)} and ${g.name.get(to)} aren't connected: no queen from one's seasons ever competed with the other's.`;
      el.append(res); return;
    }
    const n = dist.get(to);
    res.textContent = `${n} step${n === 1 ? '' : 's'}: ${n === 1 ? 'they competed together' : `${n - 1} queen${n === 2 ? '' : 's'} in between`}.`;
    const chain = [to]; const seasons = [];
    while (chain[0] !== from) { const [q, sid] = via.get(chain[0]); seasons.unshift(sid); chain.unshift(q); }
    const ol = document.createElement('ol'); ol.className = 'dr-sep';
    chain.forEach((q, i) => {
      const li = document.createElement('li'); li.className = 'dr-sep-queen'; li.append(drPortrait(q, g.name.get(q), 'sm'), drQueenLink(q, g.name.get(q))); ol.append(li);
      if (i < seasons.length) {
        const s = document.createElement('li'); s.className = 'dr-sep-season dr-muted'; s.append('together in ', drSeasonLink(seasons[i])); ol.append(s);
      }
    });
    el.append(res, ol);
  });

  dash.draw('sep-stats', (el) => {
    const st = dash.data('castmate_stats');
    if (st.status !== 'ok') { el.textContent = ''; return; }
    const s = st.data[0], g = dash.data('castmates').data[0];
    const out = s.outsideSeasons.length ? ` The other ${s.n - s.connected} are in seasons no returning queen links to the rest (${s.outsideSeasons.map(drSeasonLabel).join(', ')}).` : '';
    el.textContent = `${drFmt(s.connected)} of the ${drFmt(s.n)} queens are linked through shared seasons; two of them are on average ${s.mean.toFixed(1)} steps apart. `
      + `The furthest apart: ${g.name.get(s.far.a)} and ${g.name.get(s.far.b)}, ${s.far.d} steps (shown first).${out}`;
  });

  // ---------- franchises joined by the queens they share
  dash.calc('franchise_links', {
    inputs: ['career_seasons', 'seasons'],
    fn: (rows, seasons) => {
      const name = new Map(seasons.map((s) => [s.franchise_id, s.franchise]));
      const formatOf = new Map(seasons.map((s) => [s.franchise_id, s.format]));
      const cast = rows.filter((r) => r.cast);
      const byQueen = d3.groups(cast, (r) => r.queen_id);
      const nodes = new Map();
      const links = new Map();
      for (const [, rs] of byQueen) {
        const fs = [...new Set(rs.map((r) => r.franchise_id))].sort();
        for (const f of fs) {
          const n = nodes.get(f) || { id: f, name: name.get(f) || f, format: formatOf.get(f) || 'main', queens: 0 };
          n.queens += 1; nodes.set(f, n);
        }
        for (let i = 0; i < fs.length; i++) for (let j = i + 1; j < fs.length; j++) {
          const k = `${fs[i]}|${fs[j]}`;
          links.set(k, (links.get(k) || 0) + 1);
        }
      }
      return [{ nodes: [...nodes.values()], links: [...links].map(([k, n]) => { const [a, b] = k.split('|'); return { source: a, target: b, n }; }) }];
    },
  });

  const shortName = (n) => n.replace(/^RuPaul's /, '').replace(/^Canada's Drag Race: /, '').replace(/^Canada's Drag Race/, 'Canada')
    .replace(/^Drag Race: /, '').replace(/^Drag Race (Philippines|México): /, '').replace(/^Drag Race /, '').replace(/ vs\. the World$/i, ' vs the World').replace(/^Drag Race$/, 'US');

  // keep labels inside the chart; a label that collides with an earlier one (or a dot)
  // tries the other places in turn, and is hidden if none is free (the tooltip names it)
  const tidyLabels = (texts, W, alts = [], obstacles = []) => {
    const boxes = [...obstacles];
    if (!texts.node() || typeof texts.node().getBBox !== 'function' || !texts.node().parentNode.transform?.baseVal) return;   // no layout (tests)
    texts.each(function (d) {
      const t = d3.select(this);
      const fit = () => {
        const b = this.getBBox(), m = this.parentNode.transform.baseVal.consolidate()?.matrix, ox = m ? m.e : 0;
        const left = ox + b.x, right = left + b.width;
        if (left < 2) t.attr('x', +t.attr('x') + 2 - left); else if (right > W - 2) t.attr('x', +t.attr('x') - (right - W + 2));
        const b2 = this.getBBox(), m2 = this.parentNode.transform.baseVal.consolidate()?.matrix;
        return { x: (m2 ? m2.e : 0) + b2.x, y: (m2 ? m2.f : 0) + b2.y, w: b2.width, h: b2.height };
      };
      const hit = (a) => boxes.some((b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h);
      let box = fit();
      for (const alt of alts) { if (!hit(box)) break; alt(t, d); box = fit(); }
      if (hit(box)) { t.attr('display', 'none'); return; }
      boxes.push(box);
    });
  };

  dash.draw('franchise-net', (el) => {
    const d = dash.data('franchise_links');
    el.querySelectorAll('svg').forEach((n) => n.remove());
    drMessage(el, d.status, 'The franchise network');
    if (d.status !== 'ok') return;
    const { nodes: n0, links: l0 } = d.data[0];
    const nodes = n0.map((n) => ({ ...n })), links = l0.map((l) => ({ ...l }));
    const W = el.clientWidth, narrow = W < 560, H = narrow ? 560 : 520;
    const r = d3.scaleSqrt().domain([1, d3.max(nodes, (n) => n.queens)]).range([narrow ? 4 : 5, narrow ? 18 : 26]);
    const w = d3.scaleLinear().domain([1, d3.max(links, (l) => l.n)]).range([1, narrow ? 7 : 10]);
    const sim = d3.forceSimulation(nodes).randomSource(d3.randomLcg(7))
      .force('link', d3.forceLink(links).id((n) => n.id).distance((l) => 70 - Math.min(40, l.n)).strength((l) => Math.min(1, 0.15 + l.n / 40)))
      .force('charge', d3.forceManyBody().strength(narrow ? -160 : -260))
      .force('center', d3.forceCenter(W / 2, H / 2))
      .force('collide', d3.forceCollide((n) => r(n.queens) + 14))
      .force('x', d3.forceX(W / 2).strength(narrow ? 0.14 : 0.06)).force('y', d3.forceY(H / 2).strength(narrow ? 0.03 : 0.08))
      .stop();
    for (let i = 0; i < 400; i++) sim.tick();
    // fit the layout into the box
    const pad = 30;
    const [x0, x1] = d3.extent(nodes, (n) => n.x), [y0, y1] = d3.extent(nodes, (n) => n.y);
    const k = Math.min((W - 2 * pad) / (x1 - x0 || 1), (H - 2 * pad) / (y1 - y0 || 1), 1.4);
    nodes.forEach((n) => { n.x = pad + (n.x - x0) * k + ((W - 2 * pad) - (x1 - x0) * k) / 2; n.y = pad + (n.y - y0) * k + ((H - 2 * pad) - (y1 - y0) * k) / 2; });
    const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H).attr('role', 'img')
      .attr('aria-label', `Network of ${nodes.length} franchises: dots sized by queens, lines by the number of queens two franchises share. The strongest links are listed below.`);
    const edge = svg.append('g').selectAll('line').data(links).join('line')
      .attr('x1', (l) => l.source.x).attr('y1', (l) => l.source.y).attr('x2', (l) => l.target.x).attr('y2', (l) => l.target.y)
      .style('stroke', 'var(--cds-chart-reference)').attr('stroke-width', (l) => w(l.n)).attr('stroke-linecap', 'round').attr('opacity', 0.45);
    const tip = drTip(el);
    const focus = (id) => {
      edge.attr('opacity', (l) => (!id ? 0.45 : l.source.id === id || l.target.id === id ? 0.9 : 0.08));
      node.attr('opacity', (n) => (!id || n.id === id || links.some((l) => (l.source.id === id && l.target.id === n.id) || (l.target.id === id && l.source.id === n.id)) ? 1 : 0.25));
    };
    const node = svg.append('g').selectAll('g').data(nodes).join('g').attr('transform', (n) => `translate(${n.x},${n.y})`).style('cursor', 'pointer');
    node.append('circle').attr('r', (n) => r(n.queens)).style('fill', (n) => colorOf(n.format)).style('stroke', 'var(--color-bg)').attr('stroke-width', 2);
    node.append('text').attr('class', 'dr-axis-label').attr('text-anchor', 'middle').attr('y', (n) => r(n.queens) + 12)
      .style('paint-order', 'stroke').style('stroke', 'var(--color-bg)').attr('stroke-width', 3).text((n) => shortName(n.name));
    // bigger franchises label first, so they keep theirs
    const labels = node.selectAll('text');
    const dots = nodes.map((n) => ({ x: n.x - r(n.queens), y: n.y - r(n.queens), w: 2 * r(n.queens), h: 2 * r(n.queens) }));
    tidyLabels(d3.selectAll(labels.nodes().sort((a, b) => d3.select(b).datum().queens - d3.select(a).datum().queens)), W,
      [(t, n) => t.attr('y', -r(n.queens) - 5),
        (t, n) => t.attr('text-anchor', 'start').attr('x', r(n.queens) + 4).attr('y', 4),
        (t, n) => t.attr('text-anchor', 'end').attr('x', -r(n.queens) - 4).attr('y', 4)], dots);
    node.append('circle').attr('r', (n) => Math.max(16, r(n.queens) + 4)).attr('fill', 'transparent')
      .on('pointermove', (event, n) => {
        focus(n.id);
        const mine = links.filter((l) => l.source.id === n.id || l.target.id === n.id)
          .map((l) => [l.source.id === n.id ? l.target : l.source, l.n]).sort((a, b) => b[1] - a[1]);
        tip.show(event, [n.name, `${n.queens} queens`,
          mine.length ? `Shares queens with ${mine.length}: ` + mine.slice(0, 5).map(([o, c]) => `${shortName(o.name)} (${c})`).join(', ') + (mine.length > 5 ? '…' : '') : 'Shares no queens'],
        { action: 'open the franchise' });
      })
      .on('pointerleave', () => { tip.hide(); if (!el._drTouch?.touch) focus(null); })
      .on('click', (event, n) => tip.go(event, () => dash.go({ tab: 'franchises', franchise: n.id })));
  });

  dash.draw('franchise-net-list', (el) => {
    const d = dash.data('franchise_links');
    if (d.status !== 'ok') { el.replaceChildren(); return; }
    const { nodes, links } = d.data[0];
    const nm = new Map(nodes.map((n) => [n.id, shortName(n.name)]));
    const top = [...links].sort((a, b) => b.n - a.n).slice(0, 8);
    const hub = nodes.map((n) => [n, links.filter((l) => l.source === n.id || l.target === n.id).length]).sort((a, b) => b[1] - a[1])[0];
    el.textContent = `Strongest links: ${top.map((l) => `${nm.get(l.source)} – ${nm.get(l.target)} (${l.n})`).join(', ')}. `
      + `Most connected: ${shortName(hub[0].name)}, which shares queens with ${hub[1]} of the other ${nodes.length - 1} franchises.`;
  });

  // ---------- a queen's lip sync web (Queens tab)
  // edges between the queens of each lip sync: winner -> loser; a tie (both stayed or both
  // went) has no direction
  dash.calc('lipsync_edges', {
    inputs: ['lipsyncs'],
    fn: (rows) => {
      const out = [];
      for (const l of rows) {
        const qs = (l.queens || []).filter((q) => q.queen_id);
        for (let i = 0; i < qs.length; i++) for (let j = i + 1; j < qs.length; j++) {
          const a = qs[i], b = qs[j];
          // winner -> loser; a tie between them (both stayed, or both went) has no direction;
          // two winners or two losers of a three-way lip sync, or unknown results: no link
          let from = a, to = b, dir = true;
          const ra = a.result, rb = b.result;
          if (ra === 'won' && rb === 'lost') { /* a beat b */ } else if (rb === 'won' && ra === 'lost') { from = b; to = a; }
          else if (ra && ra === rb && ra.startsWith('tie')) dir = false;
          else continue;
          out.push({ from: from.queen_id, to: to.queen_id, fromName: from.name, toName: to.name, dir, elim: dir && !!to.eliminated, season_id: l.season_id, episode: l.episode, song: l.song });
        }
      }
      return out;
    },
  });

  dash.draw('queen-web', (el) => {
    const d = dash.data('lipsync_edges');
    el.querySelectorAll('svg, .dr-note').forEach((n) => n.remove());
    drMessage(el, d.status, 'Her lip sync web');
    if (d.status !== 'ok') return;
    const me = drQueen();
    if (!me) return;
    const edges = d.data;
    const touching = (q) => edges.filter((e) => e.from === q || e.to === q);
    const mine = touching(me);
    if (!mine.length) { const p = document.createElement('p'); p.className = 'dr-muted dr-note'; p.textContent = 'She never lip synced against another queen.'; el.append(p); return; }
    const other = (e, q) => (e.from === q ? e.to : e.from);
    const names = new Map(); edges.forEach((e) => { names.set(e.from, e.fromName); names.set(e.to, e.toName); });
    // ring 1: her opponents, with her record against each
    const ring1 = d3.groups(mine, (e) => other(e, me)).map(([id, es]) => ({
      id, es, won: es.filter((e) => e.dir && e.from === me).length, lost: es.filter((e) => e.dir && e.to === me).length,
      home: es.filter((e) => e.dir && e.to === me && e.elim).length,
    }));
    ring1.sort((a, b) => d3.ascending(d3.min(a.es, (e) => e.season_id + String(e.episode).padStart(2, '0')), d3.min(b.es, (e) => e.season_id + String(e.episode).padStart(2, '0'))));
    const inner = new Set([me, ...ring1.map((o) => o.id)]);
    // ring 2: the queens they faced (one step further), attached to the first opponent who faced them
    const ring2 = new Map();
    ring1.forEach((o) => touching(o.id).forEach((e) => { const x = other(e, o.id); if (!inner.has(x) && !ring2.has(x)) ring2.set(x, { id: x, parent: o.id }); }));
    const W = el.clientWidth, narrow = W < 560, H = narrow ? 380 : 460, cx = W / 2, cy = H / 2;
    const R1 = Math.min(W, H) * (narrow ? 0.22 : 0.25), R2 = Math.min(W / 2 - 16, H / 2 - 16, R1 * 1.75);
    const pos = new Map([[me, { x: cx, y: cy }]]);
    ring1.forEach((o, i) => { const a = -Math.PI / 2 + (2 * Math.PI * i) / ring1.length; o.a = a; pos.set(o.id, { x: cx + R1 * Math.cos(a), y: cy + R1 * Math.sin(a) }); });
    const byParent = d3.group([...ring2.values()], (n) => n.parent);
    const span = (2 * Math.PI) / ring1.length;
    ring1.forEach((o) => (byParent.get(o.id) || []).forEach((n, i, arr) => {
      const a = o.a + (arr.length === 1 ? 0 : (-0.5 + i / (arr.length - 1)) * span * 0.8);
      pos.set(n.id, { x: cx + R2 * Math.cos(a), y: cy + R2 * Math.sin(a) });
    }));
    const blue = dash.colors[0], red = 'var(--cds-chart-status-critical)', deep = 'var(--dr-sent-home)', grey = 'var(--cds-chart-reference)';
    // she never beat them: red, a deeper red if one of those losses sent her home
    const kind = (o) => (o.won && !o.lost ? 'blue' : o.lost && !o.won ? (o.home ? 'deep' : 'red') : 'grey');
    const colorOf = { blue, red, deep, grey };
    const tone = (o) => colorOf[kind(o)];
    const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('height', H).attr('role', 'img')
      .attr('aria-label', `${names.get(me)}'s lip syncs: ${ring1.length} opponents around her, blue if she beat them, red if they beat her; the small grey dots are the queens they faced. The table below lists every lip sync.`);
    const defs = svg.append('defs');
    [['blue', blue], ['red', red], ['deep', deep], ['grey', grey]].forEach(([id, c]) => defs.append('marker').attr('id', `dr-arrow-${id}`).attr('viewBox', '0 0 10 10')
      .attr('refX', 10).attr('refY', 5).attr('markerWidth', 6).attr('markerHeight', 6).attr('orient', 'auto-start-reverse')
      .append('path').attr('d', 'M0,0L10,5L0,10z').style('fill', c));
    // ring 2 links (quiet)
    svg.append('g').selectAll('line').data([...ring2.values()]).join('line')
      .attr('x1', (n) => pos.get(n.parent).x).attr('y1', (n) => pos.get(n.parent).y).attr('x2', (n) => pos.get(n.id).x).attr('y2', (n) => pos.get(n.id).y)
      .style('stroke', grey).attr('stroke-width', 1).attr('opacity', 0.35);
    // her links: an arrow from winner to loser, shortened to stop at the dot
    // a queen with a picture is a portrait ringed in her colour; without, a dot
    const face = (id) => { const f = drFace(id); return f && f.thumb_url ? f : null; };
    const rOf = (o) => (face(o.id) ? (narrow ? 13 : 15) : 8);
    const meFace = face(me), meR = meFace ? (narrow ? 22 : 26) : 12;
    const arrow = (o) => {
      const p = pos.get(o.id), dx = p.x - cx, dy = p.y - cy, len = Math.hypot(dx, dy), ux = dx / len, uy = dy / len;
      const out = o.won >= o.lost;   // she won (at least as often): arrow points out
      const nodeR = rOf(o);
      const [sx, sy, tx, ty] = out ? [cx + ux * (meR + 2), cy + uy * (meR + 2), p.x - ux * (nodeR + 3), p.y - uy * (nodeR + 3)]
        : [p.x - ux * (nodeR + 2), p.y - uy * (nodeR + 2), cx + ux * (meR + 3), cy + uy * (meR + 3)];
      return { sx, sy, tx, ty, both: o.won && o.lost, none: !o.won && !o.lost };
    };
    svg.append('g').selectAll('line').data(ring1).join('line')
      .each(function (o) { const a = arrow(o); d3.select(this).attr('x1', a.sx).attr('y1', a.sy).attr('x2', a.tx).attr('y2', a.ty); })
      .style('stroke', tone).attr('stroke-width', (o) => 1.5 + o.es.length).attr('stroke-dasharray', (o) => (!o.won && !o.lost ? '4 3' : null))
      .attr('marker-end', (o) => (!o.won && !o.lost ? null : `url(#dr-arrow-${kind(o)})`));
    const tip = drTip(el);
    const g2 = svg.append('g').selectAll('circle').data([...ring2.values()]).join('circle')
      .attr('cx', (n) => pos.get(n.id).x).attr('cy', (n) => pos.get(n.id).y).attr('r', 3.5).style('fill', grey).attr('opacity', 0.7);
    const g1 = svg.append('g').selectAll('g').data(ring1).join('g').attr('transform', (o) => `translate(${pos.get(o.id).x},${pos.get(o.id).y})`);
    g1.append('circle').attr('r', rOf).style('fill', tone).style('stroke', 'var(--color-bg)').attr('stroke-width', 2);
    const clip = (id, rr) => defs.append('clipPath').attr('id', id).append('circle').attr('r', rr);
    clip('dr-web-clip', (narrow ? 13 : 15) - 3);
    g1.filter((o) => face(o.id)).append('image').attr('href', (o) => face(o.id).thumb_url).attr('clip-path', 'url(#dr-web-clip)')
      .attr('x', (o) => -(rOf(o) - 3)).attr('y', (o) => -(rOf(o) - 3)).attr('width', (o) => 2 * (rOf(o) - 3)).attr('height', (o) => 2 * (rOf(o) - 3))
      .attr('preserveAspectRatio', 'xMidYMin slice');
    // sent her home: an outline ring as well as the colour (dark mode, colour blindness)
    g1.filter((o) => kind(o) === 'deep').append('circle').attr('r', (o) => rOf(o) + 3).attr('fill', 'none').style('stroke', deep).attr('stroke-width', 1.5);
    if (ring1.length <= (narrow ? 10 : 16)) {
      const side = (o) => (narrow ? 0 : Math.cos(o.a) > 0.3 ? 1 : Math.cos(o.a) < -0.3 ? -1 : 0);
      g1.append('text').attr('class', 'dr-axis-label').attr('text-anchor', (o) => ['end', 'middle', 'start'][side(o) + 1])
        .attr('x', (o) => side(o) * (rOf(o) + 4)).attr('y', (o) => (side(o) ? 4 : Math.sin(o.a) > -0.1 ? rOf(o) + 14 : -(rOf(o) + 5)))
        .style('paint-order', 'stroke').style('stroke', 'var(--color-bg)').attr('stroke-width', 3).text((o) => names.get(o.id));
      tidyLabels(g1.selectAll('text'), W, [(t, o) => t.attr('text-anchor', 'middle').attr('x', 0).attr('y', Math.sin(o.a) > -0.1 ? -(rOf(o) + 5) : rOf(o) + 14)]);
    }
    svg.append('circle').attr('cx', cx).attr('cy', cy).attr('r', meR).style('fill', 'var(--color-fg)');
    if (meFace) {
      clip('dr-web-clip-me', meR - 3);
      svg.append('image').attr('href', meFace.thumb_url).attr('clip-path', 'url(#dr-web-clip-me)').attr('transform', `translate(${cx},${cy})`)
        .attr('x', -(meR - 3)).attr('y', -(meR - 3)).attr('width', 2 * (meR - 3)).attr('height', 2 * (meR - 3)).attr('preserveAspectRatio', 'xMidYMin slice');
    }
    svg.append('text').attr('class', 'dr-axis-label').attr('x', cx).attr('y', cy + meR + 14).attr('text-anchor', 'middle').style('font-weight', 600)
      .style('paint-order', 'stroke').style('stroke', 'var(--color-bg)').attr('stroke-width', 3).text(names.get(me));
    const line = (e) => `${drSeasonLabel(e.season_id)}, ep. ${e.episode}${e.song ? `: “${e.song}”` : ''} — ${!e.dir ? 'a tie' : e.from === me ? (e.elim ? 'she won, sending her home' : 'she won') : e.elim ? 'she lost and was sent home' : 'she lost'}`;
    g1.append('circle').attr('r', (o) => Math.max(16, rOf(o) + 3)).attr('fill', 'transparent').style('cursor', 'pointer')
      .on('pointermove', (event, o) => tip.show(event, [names.get(o.id), ...o.es.map(line)], { action: 'open her page' }))
      .on('pointerleave', () => tip.hide())
      .on('click', (event, o) => tip.go(event, () => dash.go({ tab: 'queens', queen: o.id })));
    g2.style('cursor', 'pointer')
      .on('pointermove', (event, n) => tip.show(event, [names.get(n.id), `Lip synced against ${names.get(n.parent)}`], { action: 'open her page' }))
      .on('pointerleave', () => tip.hide())
      .on('click', (event, n) => tip.go(event, () => dash.go({ tab: 'queens', queen: n.id })));
  });

  dash.draw('queen-web-legend', (el) => {
    const items = [[dash.colors[0], 'She won'], ['var(--cds-chart-status-critical)', 'She lost'], ['var(--dr-sent-home)', 'She lost and was sent home', true], ['var(--cds-chart-reference)', 'Both, or a tie']];
    el.replaceChildren(...items.map(([c, label, ring]) => {
      const s = document.createElement('span'); const sw = document.createElement('i'); sw.className = 'dr-swatch'; sw.style.background = c;
      if (ring) sw.style.outline = `1.5px solid ${c}`, sw.style.outlineOffset = '2px', sw.style.margin = '0 2px 0 3px';
      s.append(sw, document.createTextNode(label)); return s;
    }));
  });
})();
