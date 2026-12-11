// What if? tab: play a season episode by episode, change any result, and see every
// queen's chance of winning move. The numbers come from whatif-engine.js (the placement
// model's win-probability model, replayed in the browser).
//
// URL: ?tab=whatif&season=us-05&upto=4&alt=3-0-E&branch=home
//   upto    episodes called so far (prediction points)
//   alt     changed results: episode-queenIndex-code, joined by "."
//   branch  what the tree branches on next: home (who goes home) or win (who wins)

(function () {
  const W = drWhatIf;
  const pct = (p) => (p >= 0.995 ? '>99%' : p < 0.005 && p > 0 ? '<1%' : `${Math.round(p * 100)}%`);
  const pts = (d) => `${d > 0 ? '▲' : '▼'} ${Math.abs(Math.round(d * 100))}`;
  const CODES = [['W', 'Won'], ['H', 'High'], ['S', 'Safe'], ['L', 'Low'], ['B', 'Bottom'], ['E', 'Out']];
  const PLACE = { W: 'win', H: 'high', S: 'safe', L: 'low', B: 'bottom', E: 'eliminated' };

  // ---------- state from the URL
  const state = () => {
    const d = dash.data('whatif');
    if (d.status !== 'ok') return { status: d.status };
    const sid = drSeason();
    const S = drBy('whatif', 'season_id').get(sid);
    if (!S) return { status: 'none', sid };
    const p = dash.params();
    const alt = W.decodeAlt(S, p.alt);
    const { pred } = W.points(S, alt);
    const upto = Math.max(0, Math.min(p.upto != null ? +p.upto || 0 : (S.airing ? S.pred.length : 0), pred.length));
    const run = W.replay(S, upto, alt);
    const real = W.replay(S, S.pred.length);
    const name = new Map(S.queens.map((q) => [q.queen_id, q.name]));
    return { status: 'ok', S, alt, upto, pred, run, real, name, branch: p.branch === 'win' ? 'win' : 'home' };
  };
  const go = (st, upto, alt) => dash.setParams({ upto: String(upto), alt: W.encodeAlt(st.S, alt) || null });
  const realAt = (st, episode) => st.real.snaps.find((s) => s.episode === episode);
  const ranked = (p) => [...p.entries()].sort((a, b) => b[1] - a[1]);

  // the result of an episode in this scenario, per queen still in before it: one letter
  // (a change, or what happened: out if she left, else her placement; safe if no record)
  const summary = (c) => (c == null ? 'S' : /E/.test(c) ? 'E' : (c.match(/[WHSLB]/g) || ['S']).pop());
  const episodeCodes = (st, i) => {
    const e = st.pred[i];
    const over = st.alt[e] || {};
    const ev = st.S.events.find((x) => x.episode === e) || { codes: {} };
    const out = {};
    for (const [q, on] of st.run.snaps[i].active) if (on) out[q] = q in over ? over[q] : summary(ev.codes[q]);
    return out;
  };

  // ---------- intro and controls
  dash.draw('whatif-intro', (el) => {
    const st = state();
    el.replaceChildren();
    drMessage(el, st.status === 'ok' || st.status === 'none' ? 'ok' : st.status, 'The season data');
    if (st.status === 'none') {
      const p = document.createElement('p'); p.className = 'dr-muted';
      p.textContent = 'This season is not modelled (The Switch’s duel format is not comparable), so it can’t be played here.';
      el.append(p);
    }
  });

  dash.draw('whatif-controls', (el) => {
    const st = state();
    if (st.status !== 'ok') { el.replaceChildren(); return; }
    const n = st.pred.length, e = st.upto ? st.pred[st.upto - 1] : 0;
    const changed = Object.keys(st.alt).length;
    const btn = (label, fn, disabled, primary) => {
      const b = document.createElement('button'); b.type = 'button'; b.className = 'dr-btn' + (primary ? ' dr-btn-primary' : '');
      b.textContent = label; b.disabled = !!disabled; b.onclick = fn; return b;
    };
    const status = document.createElement('p'); status.className = 'dr-whatif-status';
    status.textContent = st.upto === 0 ? 'Before the first episode.' : `After episode ${e}: ${st.upto} of ${n} called` + (changed ? ` · ${changed} episode${changed > 1 ? 's' : ''} changed` : ' · as it happened');
    const row = document.createElement('div'); row.className = 'dr-controls';
    const nextReal = st.upto < st.S.pred.length;
    row.append(
      btn('↺ Start', () => go(st, 0, {}), st.upto === 0 && !changed),
      btn('◀ Back', () => {
        const keep = Object.fromEntries(Object.entries(st.alt).filter(([ep]) => +ep <= (st.upto > 1 ? st.pred[st.upto - 2] : 0)));
        go(st, st.upto - 1, keep);
      }, st.upto === 0),
      btn(nextReal ? 'Next episode, as it happened ▶' : 'No more aired episodes', () => go(st, st.upto + 1, st.alt), !nextReal, true),
      btn('Undo my changes', () => go(st, Math.min(st.upto, st.S.pred.length), {}), !changed),
      btn('Skip to the end', () => go(st, st.S.pred.length, st.alt), st.upto >= st.S.pred.length),
    );
    el.replaceChildren(status, row);
  });

  // ---------- current chances: of winning (with its 80% range), of reaching the finale, of
  // going home next (the last two simulated from here, in the engine)
  dash.draw('whatif-measure', (el) => { el.replaceChildren(drChanceSwitch('Chance to')); });
  dash.draw('whatif-bars', (el) => {
    const st = state();
    if (st.status !== 'ok') { el.replaceChildren(); return; }
    const [measure] = drChance();
    const snap = st.run.snaps[st.upto];
    const real = st.upto <= st.S.pred.length ? st.real.snaps[st.upto] : null;
    const changed = Object.keys(st.alt).length > 0;
    let val, rng = new Map(), realVal = null, note = '';
    if (measure === 'win') {
      val = snap.p; rng = W.ranges(st.S, snap);
      if (real) realVal = real.p;
    } else {
      const key = measure === 'finale' ? 'finale' : 'outNext';
      const sim = W.simulate(st.S, snap, st.upto);
      if (measure === 'out' && [...sim.values()].every((v) => v.outNext == null)) note = 'The next episode is the finale: nobody else goes home before it.';
      else if (measure === 'out' && [...sim.values()].every((v) => !v.outNext)) note = `Nobody went home in the next episode${st.pred[st.upto] != null ? ` (${st.pred[st.upto]})` : ''}: it had no elimination, and the simulation follows the season’s real schedule.`;
      val = new Map([...sim].map(([q, v]) => [q, v[key] ?? 0]));
      if (real && changed) { const rs = W.simulate(st.S, real, st.upto); realVal = new Map([...rs].map(([q, v]) => [q, v[key] ?? 0])); }
    }
    const max = Math.max(...val.values(), ...[...rng.values()].map((v) => v[1]));
    const scale = (v) => `${Math.min(100, (v / Math.max(max, 0.2)) * 100)}%`;
    const rows = note ? [] : ranked(val).map(([q, p]) => {
      const row = document.createElement('div'); row.className = 'dr-chance';
      const nm = document.createElement('span'); nm.className = 'dr-chance-name'; nm.append(drQueenFaced(q, st.name.get(q), 'xs', { gold: false }));
      const track = document.createElement('span'); track.className = 'dr-chance-track';
      if (rng.has(q)) {
        const [lo, hi] = rng.get(q);
        const band = document.createElement('span'); band.className = 'dr-chance-range';
        band.style.left = scale(lo); band.style.width = `calc(${scale(hi)} - ${scale(lo)})`; band.style.background = dash.colors[0];
        band.title = `Likely range (80%): ${pct(lo)}–${pct(hi)}`; track.append(band);
      }
      const bar = document.createElement('span'); bar.className = 'dr-chance-bar'; bar.style.width = `max(1%, ${scale(p)})`;
      bar.style.background = dash.colors[0]; track.append(bar);
      const v = document.createElement('span'); v.className = 'dr-chance-value'; v.textContent = pct(p);
      if (rng.has(q)) v.title = `Likely range (80%): ${pct(rng.get(q)[0])}–${pct(rng.get(q)[1])}`;
      const dlt = document.createElement('span'); dlt.className = 'dr-chance-delta';
      if (changed && realVal) {
        const rp = realVal.get(q) || 0, d = p - rp;
        if (Math.abs(d) >= 0.005) { dlt.textContent = pts(d); dlt.classList.add(d > 0 ? 'up' : 'down'); dlt.title = `In reality: ${pct(rp)}`; }
      }
      row.append(nm, track, v, dlt); return row;
    });
    const out = [...snap.active].filter(([, on]) => !on).map(([q]) => st.name.get(q));
    const foot = document.createElement('p'); foot.className = 'dr-muted';
    const bits = [];
    if (note) bits.push(note);
    if (out.length) bits.push(`Out: ${out.join(', ')}.`);
    if (measure === 'win' && rng.size) bits.push('The pale band is the likely range (80%), from the model’s own uncertainty.');
    if (measure !== 'win') bits.push('Simulated: the rest of the season played out 2,000 times from here, with as many going home each episode as really did.');
    if (changed && realVal) bits.push('▲▼ points compared with what really happened at this point.');
    foot.textContent = bits.join(' ');
    el.replaceChildren(...rows, foot);
  });

  // ---------- the path so far, and the branches from here
  dash.draw('whatif-tree', (el) => {
    const st = state();
    if (st.status !== 'ok') { el.replaceChildren(); return; }
    const nodes = [];
    const node = (cls, title, detail, fav, onclick) => {
      const n = document.createElement(onclick ? 'button' : 'div');
      if (onclick) { n.type = 'button'; n.onclick = onclick; }
      n.className = `dr-node ${cls}`;
      const t = document.createElement('span'); t.className = 'dr-node-title'; t.textContent = title;
      const d = document.createElement('span'); d.className = 'dr-node-detail'; d.textContent = detail;
      const f = document.createElement('span'); f.className = 'dr-node-fav'; f.textContent = fav;
      n.append(t, d, f); return n;
    };
    const favText = (p) => { const [q, v] = ranked(p)[0]; return `${st.name.get(q)} ${pct(v)}`; };
    nodes.push(node('dr-node-root', 'Start', `${st.S.queens.length} queens`, `everyone ${pct(1 / st.S.queens.length)}`,
      st.upto ? () => go(st, 0, {}) : null));
    for (let i = 0; i < st.upto; i++) {
      const e = st.pred[i], codes = episodeCodes(st, i);
      const won = Object.keys(codes).filter((q) => codes[q] === 'W').map((q) => st.name.get(q));
      const out = Object.keys(codes).filter((q) => codes[q] === 'E').map((q) => st.name.get(q));
      const detail = [won.length ? `won: ${won.join(', ')}` : '', out.length ? `out: ${out.join(', ')}` : 'nobody out'].filter(Boolean).join(' · ');
      nodes.push(node(`dr-node-path${st.alt[e] ? ' dr-node-changed' : ''}`, `Episode ${e}${st.alt[e] ? ' (changed)' : ''}`, detail, favText(st.run.snaps[i + 1].p),
        () => go(st, i + 1, Object.fromEntries(Object.entries(st.alt).filter(([ep]) => +ep <= e)))));
    }
    const path = document.createElement('div'); path.className = 'dr-path'; path.append(...nodes);

    // branches
    const fan = document.createElement('div'); fan.className = 'dr-fan';
    const snap = st.run.snaps[st.upto];
    const nActive = [...snap.active.values()].filter(Boolean).length;
    const nextE = st.pred[st.upto];
    const canAdd = st.S.airing && nActive > 3;
    if (nextE == null && !canAdd) {
      const p = document.createElement('p'); p.className = 'dr-finale';
      const winners = st.S.queens.filter((q) => q.final_rank === 1);
      const mine = Object.keys(st.alt).length > 0;
      if (st.S.airing) p.textContent = `Final ${nActive}: the model's favourite is ${favText(snap.p)}.`;
      else if (!winners.length) p.textContent = 'The finale.';
      else {
        const names = winners.map((q) => q.name).join(' and ');
        const inn = winners.filter((q) => snap.p.has(q.queen_id));
        const chances = inn.map((q) => `${winners.length > 1 ? `${q.name} ` : ''}${pct(snap.p.get(q.queen_id))}`).join(', ');
        p.textContent = `The finale. ${names} won${winners.length > 1 ? ' (co-winners)' : ''}`
          + (inn.length ? `; going in, ${mine ? 'your version' : 'the model'} gave ${winners.length > 1 ? 'them' : 'her'} ${chances}.`
            : `, but in your version ${winners.length > 1 ? 'they were' : 'she was'} already out.`)
          + (mine || !inn.length ? ` Your favourite going in: ${favText(snap.p)}.` : '');
      }
      fan.append(p);
    } else {
      const head = document.createElement('div'); head.className = 'dr-fan-head';
      const label = document.createElement('span');
      const { last } = W.points(st.S, st.alt);
      label.textContent = nextE != null ? `Episode ${nextE}:` : `Episode ${Math.max(last, ...st.pred) + 1} (not aired yet):`;
      const seg = document.createElement('span'); seg.className = 'dr-seg'; seg.setAttribute('role', 'group');
      [['home', 'who goes home?'], ['win', 'who wins?']].forEach(([k, txt]) => {
        const b = document.createElement('button'); b.type = 'button'; b.textContent = txt; b.setAttribute('aria-pressed', String(st.branch === k));
        b.onclick = () => dash.setParams({ branch: k === 'home' ? null : k }); seg.append(b);
      });
      head.append(label, seg);
      fan.append(head);
      const opts = [];
      if (nextE != null && st.upto < st.S.pred.length) {
        const r = W.replay(st.S, st.upto + 1, st.alt);
        const codes = st.S.events.find((x) => x.episode === nextE).codes;
        const outs = Object.keys(codes).filter((q) => /E/.test(codes[q]) && snap.active.get(q)).map((q) => st.name.get(q));
        const wins = Object.keys(codes).filter((q) => /W/.test(codes[q])).map((q) => st.name.get(q));
        opts.push(node('dr-node-branch dr-node-real', '★ As it happened', [wins.length ? `won: ${wins.join(', ')}` : '', outs.length ? `out: ${outs.join(', ')}` : 'nobody out'].filter(Boolean).join(' · '),
          favText(r.snaps.at(-1).p), () => go(st, st.upto + 1, st.alt)));
      }
      const code = st.branch === 'win' ? 'W' : 'E';
      for (const [q, p] of ranked(snap.p)) {
        const alt = W.branchAlt(st.S, st.upto, st.alt, q, code, canAdd);
        if (!alt) continue;
        const r = W.replay(st.S, st.upto + 1, alt);
        const after = r.snaps.at(-1).p;
        const title = code === 'E' ? `If ${st.name.get(q)} goes home` : `If ${st.name.get(q)} wins`;
        const detail = code === 'E' ? 'everyone else safe' : `her chance ${pct(p)} → ${pct(after.get(q))} · everyone else safe`;
        opts.push(node('dr-node-branch', title, detail, favText(after), () => go(st, st.upto + 1, alt)));
      }
      const list = document.createElement('div'); list.className = 'dr-fan-list'; list.append(...opts);
      fan.append(list);
    }
    el.replaceChildren(path, fan);
  });

  // ---------- the record so far, editable
  dash.draw('whatif-grid', (table) => {
    const st = state();
    if (st.status !== 'ok') { table.replaceChildren(); return; }
    const eps = st.pred.slice(0, st.upto);
    const thead = document.createElement('thead'); const hr = document.createElement('tr');
    const th0 = document.createElement('th'); th0.textContent = 'Queen'; hr.append(th0);
    eps.forEach((e) => { const th = document.createElement('th'); th.className = 'dr-epcol'; th.textContent = e; if (st.alt[e]) th.classList.add('dr-changed'); hr.append(th); });
    const thp = document.createElement('th'); thp.className = 'num'; thp.textContent = 'Chance'; hr.append(thp);
    thead.append(hr);
    const tb = document.createElement('tbody');
    const codesBy = eps.map((_, i) => episodeCodes(st, i));
    const now = st.run.snaps[st.upto].p;
    for (const q of st.S.queens) {
      const tr = document.createElement('tr');
      const td0 = document.createElement('td'); td0.append(drQueenLink(q.queen_id, q.name)); tr.append(td0);
      eps.forEach((e, i) => {
        const td = document.createElement('td'); td.className = 'dr-cellpick';
        const c = codesBy[i][q.queen_id];
        if (c != null) {
          // a coloured letter, with an invisible native select over it (full labels in the picker)
          const box = document.createElement('span'); box.className = 'dr-pick';
          box.textContent = c; box.style.background = drPlacement.fill(PLACE[c]); box.style.color = drPlacement.ink(PLACE[c]);
          if (st.alt[e] && q.queen_id in st.alt[e]) box.classList.add('dr-changed');
          const sel = document.createElement('select');
          sel.setAttribute('aria-label', `${q.name}, episode ${e}`);
          CODES.forEach(([k, label]) => sel.append(new Option(`${k} · ${label}`, k)));
          sel.value = c;
          sel.onchange = () => {
            const alt = JSON.parse(JSON.stringify(st.alt));
            (alt[e] = alt[e] || {})[q.queen_id] = sel.value;
            go(st, st.upto, alt);
          };
          box.append(sel);
          td.append(box);
        }
        tr.append(td);
      });
      const tdp = document.createElement('td'); tdp.className = 'num';
      tdp.textContent = now.has(q.queen_id) ? pct(now.get(q.queen_id)) : '–'; tr.append(tdp);
      tb.append(tr);
    }
    table.replaceChildren(thead, tb);
  });

  // ---------- chances over the episodes called: this version (solid) and reality (dashed)
  dash.draw('whatif-chart', (el) => {
    el.querySelectorAll('svg, .dr-legend').forEach((n) => n.remove());
    const st = state();
    if (st.status !== 'ok' || st.upto === 0) return;
    const snaps = st.run.snaps;
    const lead = ranked(snaps[st.upto].p).slice(0, 3).map(([q]) => q);
    const changed = Object.keys(st.alt).length > 0;
    const xs = snaps.map((s, i) => i);
    const W_ = el.clientWidth, H = 240, m = { t: 10, r: 12, b: 36, l: 40 };
    const x = d3.scaleLinear().domain([0, Math.max(1, st.upto)]).range([m.l, W_ - m.r]);
    const top = Math.max(...lead.flatMap((q) => [...snaps, ...(changed ? st.real.snaps.slice(0, st.upto + 1) : [])].map((s) => s.p.get(q) || 0)));
    const y = d3.scaleLinear().domain([0, Math.min(1, Math.max(0.2, top * 1.1))]).nice().range([H - m.b, m.t]);
    const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${W_} ${H}`).attr('height', H).attr('role', 'img')
      .attr('aria-label', 'Lines: the three likeliest winners in this version, their chance after each episode; dashed lines show what really happened.');
    svg.append('g').attr('class', 'dr-grid').attr('transform', `translate(${m.l},0)`)
      .call(d3.axisLeft(y).ticks(4).tickSize(-(W_ - m.l - m.r)).tickFormat('')).call((g) => g.select('.domain').remove());
    svg.append('g').attr('transform', `translate(0,${H - m.b})`)
      .call(d3.axisBottom(x).tickValues(xs.filter((i) => i % Math.ceil(xs.length / Math.max(2, Math.floor(W_ / 40))) === 0)).tickFormat((i) => (i ? st.pred[i - 1] : 'start')).tickSizeOuter(0));
    svg.append('g').attr('transform', `translate(${m.l},0)`).call(d3.axisLeft(y).ticks(4).tickFormat(d3.format('.0%')).tickSizeOuter(0)).call((g) => g.select('.domain').remove());
    svg.append('text').attr('class', 'dr-axis-label').attr('x', W_ - m.r).attr('y', H - 4).attr('text-anchor', 'end').text('after episode');
    const line = d3.line().defined((d) => d != null).x((d, i) => x(i)).y((d) => y(d));
    lead.forEach((q, k) => {
      if (changed) {
        const realLine = st.real.snaps.slice(0, st.upto + 1).map((s) => (s.p.has(q) ? s.p.get(q) : (s.episode ? 0 : null)));
        svg.append('path').datum(realLine).attr('d', line).attr('fill', 'none').style('stroke', dash.colors[k]).attr('stroke-width', 1.5).attr('stroke-dasharray', '4 4').attr('opacity', 0.7);
      }
      svg.append('path').datum(snaps.map((s) => (s.p.has(q) ? s.p.get(q) : 0))).attr('d', line).attr('fill', 'none').style('stroke', dash.colors[k]).attr('stroke-width', 2.5).attr('stroke-linejoin', 'round');
    });
    const legend = document.createElement('div'); legend.className = 'dr-legend';
    legend.append(...lead.map((q, k) => { const s = document.createElement('span'); const sw = document.createElement('i'); sw.className = 'dr-swatch'; sw.style.background = dash.colors[k]; s.append(sw, document.createTextNode(st.name.get(q))); return s; }));
    if (changed) { const s = document.createElement('span'); s.textContent = 'dashed: what really happened'; legend.append(s); }
    el.prepend(legend);
  });
})();
