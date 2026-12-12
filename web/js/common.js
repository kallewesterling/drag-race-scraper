// Shared helpers: tabs, links between tabs, lookups, tables, the track-record grid, tooltips.
// Loaded after runtime.js and before the tab scripts.

(function () {
  const fmt = d3.format(',');
  window.drFmt = fmt;
  window.drPct = d3.format('.0%');

  // ---------- tabs
  const TABS = [['overview', 'Overview'], ['franchises', 'Franchises'], ['seasons', 'Seasons'], ['whatif', 'What if?'], ['queens', 'Queens'], ['models', 'Models'], ['data', 'Data']];
  window.drTab = () => {
    const p = dash.params();
    if (TABS.some(([k]) => k === p.tab)) return p.tab;
    if (p.season) return 'seasons';
    if (p.queen) return 'queens';
    if (p.franchise) return 'franchises';
    return 'overview';
  };
  dash.draw('tabs', (nav) => {
    const tab = drTab();
    document.querySelectorAll('[data-panel]').forEach((p) => { p.hidden = p.dataset.panel !== tab; });
    nav.replaceChildren(...TABS.map(([k, label]) => {
      const a = drLink(label, { ...dash.params(), tab: k });
      a.setAttribute('role', 'tab');
      a.setAttribute('aria-selected', String(k === tab));
      if (k === tab) a.setAttribute('aria-current', 'page');
      return a;
    }));
    const cur = nav.querySelector('[aria-selected="true"]');
    if (cur && cur.scrollIntoView && nav.scrollWidth > nav.clientWidth) cur.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    const label = TABS.find(([k]) => k === tab)[1];
    document.title = tab === 'overview' ? 'The Werkroom: Drag Race in Data' : `${label} · The Werkroom`;
  });

  // ---------- links between tabs
  window.drLink = (text, params, cls) => {
    const a = document.createElement('a');
    a.href = '?' + new URLSearchParams(Object.entries(params).filter(([, v]) => v != null && v !== '')).toString();
    a.dataset.nav = '';
    if (cls) a.className = cls;
    a.textContent = text;
    return a;
  };
  window.drQueenLink = (id, name) => (id ? drLink(name, { tab: 'queens', queen: id }) : document.createTextNode(name || '–'));
  // short: drop the franchise name where the context already gives it ("Season 2")
  window.drSeasonLink = (sid, short) => drLink(short ? drSeasonShort(sid) : drSeasonLabel(sid), { tab: 'seasons', season: sid });
  window.drFranchiseLink = (fid, name) => drLink(name, { tab: 'franchises', franchise: fid });

  // ---------- lookups (cached per loaded dataset)
  const cache = new WeakMap();
  const memo = (arr, key, make) => {
    let m = cache.get(arr); if (!m) { m = {}; cache.set(arr, m); }
    if (!(key in m)) m[key] = make();
    return m[key];
  };
  window.drBy = (id, field) => {
    const d = dash.data(id);
    return d.status === 'ok' ? memo(d.data, 'by:' + field, () => new Map(d.data.map((r) => [r[field], r]))) : new Map();
  };
  window.drGroup = (id, field) => {
    const d = dash.data(id);
    return d.status === 'ok' ? memo(d.data, 'group:' + field, () => d3.group(d.data, (r) => r[field])) : new Map();
  };
  window.drSeasonLabel = (sid) => {
    const s = drBy('seasons', 'season_id').get(sid);
    return s ? s.label : sid;
  };
  // a franchise's name, short: "RuPaul's Drag Race" -> "US", "Canada's Drag Race: Canada vs. the World" -> "Canada vs the World"
  window.drFranchiseShort = (n) => n.replace(/^RuPaul's /, '').replace(/^Canada's Drag Race: /, '').replace(/^Canada's Drag Race/, 'Canada')
    .replace(/^Drag Race: /, '').replace(/^Drag Race (Philippines|México): /, '').replace(/^Drag Race /, '').replace(/ vs\. the World$/i, ' vs the World').replace(/^Drag Race$/, 'US');
  // a season, short with its franchise: "US 6", "All Stars 4", "UK vs the World 1"
  window.drSeasonTag = (sid) => {
    const s = drBy('seasons', 'season_id').get(sid);
    if (!s) return sid;
    return `${drFranchiseShort(s.franchise)}${s.number != null ? ` ${s.number}` : ''}`;
  };
  window.drSeasonShort = (sid) => {
    const s = drBy('seasons', 'season_id').get(sid);
    if (!s) return sid;
    const rest = s.label.replace(s.franchise, '').trim();
    return rest ? rest[0].toUpperCase() + rest.slice(1) : s.label;
  };
  // the search's index (ask-engine.js) over the page's datasets, spoiler-filtered; null while
  // they load (asking for them starts the load); remade when the data or the filter change
  let askIdx = null, askKey = null;
  window.drAskIndex = () => {
    const ids = ['careers', 'season_records', 'lipsyncs', 'seasons', 'track_records', 'episodes'];
    if (drReady(...ids) !== 'ok') return null;
    const key = ids.map((id) => dash.data(id).data);
    if (!askIdx || key.some((d, i) => d !== askKey[i])) {
      askIdx = drAsk.index({ careers: key[0], records: key[1], lipsyncs: key[2], seasons: key[3], track: key[4], episodes: key[5] }); askKey = key;
    }
    return askIdx;
  };
  window.drReady = (...ids) => {
    const st = ids.map((id) => dash.data(id).status);
    return st.includes('error') ? 'error' : st.every((s) => s === 'ok') ? 'ok' : 'loading';
  };
  window.drMessage = (el, status, what) => {
    el.querySelectorAll(':scope > .dr-error, :scope > .dr-note').forEach((n) => n.remove());
    if (status === 'error') { const p = document.createElement('p'); p.className = 'dr-error'; p.textContent = `${what} could not be loaded.`; el.append(p); }
    if (status === 'loading') { const p = document.createElement('p'); p.className = 'dr-muted dr-note'; p.textContent = 'Loading…'; el.append(p); }
  };
  window.drRankText = (rank) => {
    if (rank == null) return '–';
    const n = Math.round(+rank);
    if (n === 1) return 'Winner';
    const s = ['th', 'st', 'nd', 'rd'], v = n % 100;
    return n + (s[(v - 20) % 10] || s[v] || s[0]);
  };

  // ---------- careers and headline counts, summed from per-season rows (so seasons hidden
  // as spoilers drop out; with nothing hidden they equal careers.json and summary.json)
  dash.calc('careers', {
    inputs: ['career_seasons'],
    fn: (rows) => {
      const out = d3.groups(rows, (r) => r.queen_id).flatMap(([queen_id, all]) => {
        const rs = all.filter((r) => r.cast);   // seasons she was cast in
        if (!rs.length) return [];
        const ranks = rs.map((r) => r.final_rank).filter((v) => v != null);
        const sum = (k) => d3.sum(rs, (r) => r[k]);
        return {
          queen_id, name: rs[0].name, n_seasons: rs.length, n_franchises: new Set(rs.map((r) => r.franchise_id)).size,
          best_rank: ranks.length ? Math.min(...ranks) : null, n_titles: rs.filter((r) => r.is_winner).length,
          challenge_wins: sum('challenge_wins'), bottoms: sum('bottoms'),
          lipsync_wins: d3.sum(all, (r) => r.lipsync_wins), lipsync_losses: d3.sum(all, (r) => r.lipsync_losses),
          seasons: rs.map((r) => r.season_id).join(' '),
        };
      });
      return out.sort((a, b) => b.n_seasons - a.n_seasons || b.challenge_wins - a.challenge_wins);
    },
  });
  dash.calc('summary', {
    inputs: ['seasons', 'careers'],
    fn: (seasons, careers) => {
      const years = seasons.map((s) => +String(s.premiere_date).slice(0, 4));
      return [{
        seasons: seasons.length, franchises: new Set(seasons.map((s) => s.franchise_id)).size, queens: careers.length,
        episodes: d3.sum(seasons, (s) => s.n_episodes), lipsyncs: d3.sum(seasons, (s) => s.n_lipsyncs),
        first_year: d3.min(years), last_year: d3.max(years),
        multi_franchise_queens: careers.filter((c) => c.n_franchises > 1).length,
      }];
    },
  });

  // ---------- current choices (from the URL, with defaults)
  window.drSeason = () => {
    const s = dash.data('seasons');
    if (s.status !== 'ok') return null;
    const p = dash.params().season;
    if (p && s.data.some((r) => r.season_id === p)) return p;
    const done = s.data.filter((r) => r.franchise_id === 'us' && r.winner);
    return (done[done.length - 1] || s.data[0]).season_id;
  };
  window.drFranchise = () => {
    const s = dash.data('seasons');
    if (s.status !== 'ok') return null;
    const p = dash.params().franchise;
    return p && s.data.some((r) => r.franchise_id === p) ? p : 'us';
  };
  window.drQueen = () => {
    const c = dash.data('careers');
    if (c.status !== 'ok') return null;
    const p = dash.params().queen;
    return p && c.data.some((r) => r.queen_id === p) ? p : c.data[0].queen_id;
  };

  // ---------- tables: drTable(tableEl, rows, cols, {sort, dir, limit, empty})
  // cols: [{key, label, num, cell(r) -> string | Node, sortValue(r)}]; click a header to sort.
  window.drTable = (table, rows, cols, opts = {}) => {
    const state = table._sort || { key: opts.sort, dir: opts.dir || -1 };
    const col = cols.find((c) => c.key === state.key);
    let sorted = rows;
    if (col) {
      const v = col.sortValue || ((r) => r[col.key]);
      sorted = [...rows].sort((a, b) => {
        const x = v(a), y = v(b);
        if (x == null && y == null) return 0;
        if (x == null) return 1;
        if (y == null) return -1;
        return (typeof x === 'string' ? x.localeCompare(y) : x - y) * state.dir;
      });
    }
    if (opts.limit) sorted = sorted.slice(0, opts.limit);
    const thead = document.createElement('thead'); const hr = document.createElement('tr');
    cols.forEach((c) => {
      const th = document.createElement('th'); th.scope = 'col';
      if (c.num) th.className = 'num';
      if (c.nosort) { th.textContent = c.label; } else {
        const b = document.createElement('button'); b.type = 'button'; b.className = 'dr-sort';
        b.textContent = c.label + (state.key === c.key ? (state.dir > 0 ? ' ↑' : ' ↓') : '');
        th.setAttribute('aria-sort', state.key === c.key ? (state.dir > 0 ? 'ascending' : 'descending') : 'none');
        b.onclick = () => {
          table._sort = { key: c.key, dir: state.key === c.key ? -state.dir : (c.num ? -1 : 1) };
          dash.setParams({});
        };
        th.append(b);
      }
      hr.append(th);
    });
    thead.append(hr);
    const tb = document.createElement('tbody');
    if (!sorted.length && opts.empty) {
      const tr = document.createElement('tr'); const td = document.createElement('td'); td.colSpan = cols.length;
      td.className = 'dr-muted'; td.textContent = opts.empty; tr.append(td); tb.append(tr);
    }
    sorted.forEach((r) => {
      const tr = document.createElement('tr');
      cols.forEach((c) => {
        const td = document.createElement('td'); if (c.num) td.className = 'num';
        const v = c.cell ? c.cell(r) : r[c.key];
        if (v instanceof Node) td.append(v); else td.textContent = v == null || v === '' ? '–' : (typeof v === 'number' ? fmt(v) : v);
        tr.append(td);
      });
      tb.append(tr);
    });
    table.replaceChildren(thead, tb);
  };

  // ---------- the theme button: Auto → Light → Dark (the choice itself lives in index.html's <head>)
  const THEMES = { auto: ['◐', 'Auto', 'follows your device'], light: ['☀', 'Light', 'light'], dark: ['☾', 'Dark', 'dark'] };
  dash.draw('theme-toggle', (btn) => {
    if (!window.drTheme) { btn.hidden = true; return; }
    const c = drTheme.choice(), next = { auto: 'light', light: 'dark', dark: 'auto' }[c];
    const [icon, label, says] = THEMES[c];
    btn.replaceChildren(Object.assign(document.createElement('span'), { className: 'dr-theme-icon', textContent: icon }),
      Object.assign(document.createElement('span'), { className: 'dr-theme-label', textContent: label }));
    btn.setAttribute('aria-label', `Colour theme: ${label} (${says}). Switch to ${THEMES[next][1]}.`);
    btn.title = `Theme: ${label} (${says}) · click for ${THEMES[next][1]}`;
    btn.onclick = () => drTheme.set(next);
  });
  document.addEventListener('dr-themechoice', () => dash.setParams({}));   // redraw the button

  // ---------- portraits: her picture from Wikimedia Commons (via Wikidata) in a circle, or
  // her initials; a ring of shimmering gold if she has won a season. The credit the
  // licence asks for is on her page (drPhotoCredit), and in each picture's tooltip.
  window.drFace = (qid) => {
    const d = dash.data('queen_images');
    return d.status === 'ok' ? drBy('queen_images', 'queen_id').get(qid) || null : null;
  };
  window.drInitials = (name) => (name || '?').replace(/[^\p{L}\p{N}\s'-]/gu, ' ').split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join('').toUpperCase();
  // opts.gold: whether to give the gold ring (default: she has won any season)
  window.drPortrait = (qid, name, size = 'sm', opts = {}) => {
    const face = drFace(qid);
    const c = (dash.data('careers').data || []).find((r) => r.queen_id === qid);
    const gold = opts.gold ?? !!(c && c.n_titles);
    const el = document.createElement('span');
    el.className = `dr-face dr-face-${size}` + (gold ? ' dr-face-gold' : '');
    if (face && face.thumb_url) {
      const img = document.createElement('img');
      img.src = face.thumb_url; img.loading = 'lazy'; img.decoding = 'async';
      img.alt = size === 'lg' ? `Photo of ${name}` : '';
      img.title = `${name} · photo: ${(face.author || 'see Wikimedia Commons').replace(/^https?:\/\/(www\.)?/, '').replace(/\/+$/, '')}, ${face.license || ''}`;
      img.referrerPolicy = 'no-referrer';
      img.onerror = () => { img.remove(); el.dataset.initials = drInitials(name); };
      el.append(img);
    } else {
      el.dataset.initials = drInitials(name);
      el.setAttribute('aria-hidden', 'true');
    }
    return el;
  };
  // a face and her linked name, side by side (tables and lists); returns the wrapper, whose
  // second child is the span holding the link (for anything added after the name)
  window.drQueenFaced = (qid, name, size = 'sm', opts = {}) => {
    const wrap = document.createElement('span'); wrap.className = 'dr-with-face';
    const span = document.createElement('span'); span.append(drQueenLink(qid, name));
    wrap.append(drPortrait(qid, name, size, opts), span);
    return wrap;
  };
  window.drPhotoCredit = (qid) => {
    const face = drFace(qid);
    if (!face) return null;
    const frag = document.createDocumentFragment();
    const a = (href, text) => { if (!href) return document.createTextNode(text); const l = document.createElement('a'); l.href = href; l.textContent = text; l.rel = 'noopener'; return l; };
    // an author given only as a web address (a Flickr profile): the user name, linked
    const url = /^https?:\/\//.test(face.author || '') ? face.author : null;
    const who = url ? a(url, (url.replace(/\/+$/, '').split('/').pop() || url) + (/flickr\.com/.test(url) ? ' on Flickr' : '')) : face.author || 'unknown author';
    frag.append('Photo: ', who, ', ', a(face.license_url, face.license || 'licence on Commons'), ', via ', a(face.file_page_url, 'Wikimedia Commons'), '.');
    return frag;
  };

  // ---------- tiles: drTiles(el, [[label, value | Node], ...])
  // a value with a footnote: the text, then a "†" that carries the note for screen readers and hover
  window.drNoted = (text, note) => {
    const span = document.createElement('span'); span.append(text);
    if (note) {
      const m = document.createElement('sup'); m.className = 'dr-fn'; m.textContent = '†';
      m.title = note; m.setAttribute('aria-label', `Note: ${note}`); span.append(m);
    }
    return span;
  };

  // a third item, 'gold' | 'silver' | 'bronze', dresses the tile as a medal (a shimmering strip)
  window.drMetal = (rank) => ({ 1: 'gold', 2: 'silver', 3: 'bronze' })[Math.round(+rank)] || null;
  window.drTiles = (el, items) => {
    el.replaceChildren(...items.map(([label, value, metal]) => {
      const card = document.createElement('div'); card.className = 'dr-card' + (metal ? ` dr-medal dr-medal-${metal}` : '');
      const l = document.createElement('div'); l.className = 'dr-tile-label'; l.textContent = label;
      const v = document.createElement('div'); v.className = 'dr-tile-value' + (typeof value === 'string' && value.length > 8 ? ' dr-tile-text' : '');
      if (value instanceof Node) { v.classList.add('dr-tile-text'); v.append(value); } else v.textContent = value == null ? '–' : (typeof value === 'number' ? fmt(value) : value);
      card.append(l, v); return card;
    }));
  };

  // ---------- tooltips
  // Tooltips. With a mouse: shown on hover. On a touchscreen there is no hover, so a tap
  // shows the tip (and it stays until a tap elsewhere), and a mark that opens something
  // (tip.go) opens on the second tap, so the first one can say what it is.
  window.drTip = (host) => {
    let tip = host.querySelector(':scope > .dr-tip');
    if (!tip) { tip = document.createElement('div'); tip.className = 'dr-tip'; tip.hidden = true; host.appendChild(tip); }
    if (!host._drTouch) {
      host._drTouch = { touch: false, target: null };
      host.addEventListener('pointerdown', (e) => {
        host._drTouch.touch = e.pointerType === 'touch';
        if (!host._drTouch.touch) return;
        const before = host._drTouch.target;
        if (e.target !== before) { tip.hidden = true; host._drTouch.target = null; }
        // a tap doesn't move: show the tip as if the finger had hovered
        e.target.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, clientX: e.clientX, clientY: e.clientY, pointerType: 'touch' }));
        host._drTouch.armed = before === e.target;   // second tap on the same mark
      }, { capture: true });
    }
    const st = host._drTouch;
    return {
      show(event, lines, opts = {}) {
        const all = lines.filter(Boolean);
        if (st.touch && opts.action) all.push(`Tap again to ${opts.action}`);
        tip.replaceChildren(...all.map((l, i) => { const e = document.createElement(i ? 'div' : 'b'); e.textContent = l; return e; }));
        tip.hidden = false;
        if (st.touch) st.target = event.target;
        const r = host.getBoundingClientRect();
        const x = event.clientX - r.left + host.scrollLeft, y = event.clientY - r.top;
        const w = tip.offsetWidth;
        tip.style.left = Math.max(0, Math.min(x + 12, host.scrollLeft + host.clientWidth - w - 4)) + 'px';
        tip.style.top = (y + 14) + 'px';
      },
      // on touch the finger "leaves" as it lifts: keep the tip until the next tap
      hide() { if (!st.touch) tip.hidden = true; },
      // open something from a mark: at once with a mouse, on the second tap on touch
      go(event, fn) { if (!st.touch || st.armed) fn(); },
    };
  };

  // ---------- placements: fills, ink and labels shared by every track-record view
  window.drPlacement = {
    order: ['win', 'high', 'safe', 'low', 'bottom', 'eliminated'],
    label: { win: 'Won the challenge', high: 'High', safe: 'Safe', low: 'Low', bottom: 'Bottom', eliminated: 'Eliminated',
             winner: 'Winner', runner_up: 'Runner-up', quit: 'Quit', withdrew: 'Withdrew', disqualified: 'Disqualified',
             returned: 'Returned', returned_lost: 'Lost the return', other: 'Other' },
    letter: { win: 'W', high: 'H', safe: 'S', low: 'L', bottom: 'B', eliminated: 'E', winner: '★', runner_up: 'R' },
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
    ink(p) { return ['win', 'winner', 'eliminated', 'bottom', 'runner_up'].includes(p) ? '#ffffff' : 'var(--color-fg)'; },
  };
  dash.draw('placement-legend', (el) => {
    const items = ['win', 'high', 'safe', 'low', 'bottom', 'eliminated', 'winner', 'runner_up'];
    el.replaceChildren(...items.map((p) => {
      const s = document.createElement('span'); const sw = document.createElement('i');
      sw.className = 'dr-swatch'; sw.style.background = drPlacement.fill(p); sw.style.color = drPlacement.ink(p); sw.textContent = drPlacement.letter[p];
      s.append(sw, document.createTextNode(drPlacement.label[p])); return s;
    }));
  });

  // ---------- track-record grid: one row per group (a queen, or one of a queen's seasons)
  // groups: [{label, side, rs: [{episode, placement, letter}]}]
  window.drGrid = (el, groups, aria) => {
    el.querySelectorAll('svg').forEach((n) => n.remove());
    if (!groups.length) return;
    const eps = [...new Set(groups.flatMap((g) => g.rs.map((r) => +r.episode)))].sort((a, b) => a - b);
    const probe = d3.select(el).append('svg').attr('width', 0).attr('height', 0);
    const nameW = d3.max(groups, (g) => probe.append('text').attr('class', 'dr-axis-label').text(g.label).node().getComputedTextLength()) || 80;
    const sideW = d3.max(groups, (g) => probe.append('text').attr('class', 'dr-axis-label').text(g.side || '').node().getComputedTextLength()) || 0;
    probe.remove();
    const cell = Math.max(el.clientWidth < 560 ? 17 : 20, Math.min(30, (el.clientWidth - nameW - sideW - 24) / Math.max(1, eps.length)));
    const m = { t: 22, l: nameW + sideW + 20 };
    const W = m.l + eps.length * cell + 4, H = m.t + groups.length * cell + 4;
    const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${W} ${H}`).attr('width', W).attr('height', H)
      .style('width', W + 'px').attr('role', 'img').attr('aria-label', aria);
    svg.append('g').selectAll('text').data(eps).join('text').attr('class', 'dr-axis-label')
      .attr('x', (e, i) => m.l + i * cell + cell / 2).attr('y', 14).attr('text-anchor', 'middle')
      .style('font-size', cell < 20 ? '10px' : null).text((e) => e);
    svg.append('g').selectAll('text').data(groups).join('text').attr('class', 'dr-axis-label')
      .attr('x', 0).attr('y', (g, i) => m.t + i * cell + cell / 2 + 4).text((g) => g.label);
    svg.append('g').selectAll('text').data(groups).join('text').attr('class', 'dr-axis-label')
      .attr('x', m.l - 8).attr('text-anchor', 'end').attr('y', (g, i) => m.t + i * cell + cell / 2 + 4).text((g) => g.side || '');
    const tip = drTip(el);
    groups.forEach((g, i) => {
      const row = svg.append('g');
      row.selectAll('rect').data(g.rs).join('rect')
        .attr('x', (r) => m.l + eps.indexOf(+r.episode) * cell + 1).attr('y', m.t + i * cell + 1)
        .attr('width', cell - 2).attr('height', cell - 2).attr('rx', 3)
        .style('fill', (r) => drPlacement.fill(r.placement))
        .on('pointermove', (event, r) => tip.show(event, [g.label, `Episode ${r.episode}: ${drPlacement.label[r.placement] || r.placement}`]))
        .on('pointerleave', () => tip.hide());
      row.selectAll('text').data(g.rs).join('text')
        .attr('x', (r) => m.l + eps.indexOf(+r.episode) * cell + cell / 2).attr('y', m.t + i * cell + cell / 2 + 4)
        .attr('text-anchor', 'middle').attr('pointer-events', 'none')
        .style('font-size', '10px').style('font-weight', 600).style('fill', (r) => drPlacement.ink(r.placement)).text((r) => r.letter);
    });
  };

  // ---------- lip sync results in words
  window.drLipsyncResult = (q) => ({
    won: 'won', lost: q.eliminated ? 'eliminated' : 'lost', tie_won: 'tie, both stay',
    tie_lost: q.eliminated ? 'tie, both out' : 'tie', no_result: 'performed',
  })[q.result] || q.result || '';

  // ---------- footer: when the data were built
  dash.draw('built-at', (el) => {
    const d = dash.raw('seasons');
    const at = d.status === 'ok' && d.meta && d.meta.data_built;
    el.textContent = at ? String(at).slice(0, 10) : '';
  });
})();

// which chance the frontrunners chart (models.js) and the what-if bars (whatif.js) show: ?chance=
(function () {
  // [param, field, in a sentence, on the switch]
  const CHANCES = [['win', 'p_win', 'winning', 'win'], ['finale', 'p_finale', 'reaching the finale', 'reach the finale'], ['out', 'p_out_next', 'going home next', 'go home next']];
  window.drChance = () => CHANCES.find(([k]) => k === dash.params().chance) || CHANCES[0];
  window.drChanceSwitch = (label) => {
    const wrap = document.createElement('div'); wrap.className = 'dr-controls';
    const l = document.createElement('span'); l.className = 'dr-muted'; l.textContent = label;
    const seg = document.createElement('span'); seg.className = 'dr-seg'; seg.setAttribute('role', 'group'); seg.setAttribute('aria-label', label);
    const [cur] = drChance();
    CHANCES.forEach(([k, , , text]) => {
      const b = document.createElement('button'); b.type = 'button'; b.textContent = text; b.setAttribute('aria-pressed', String(k === cur));
      b.onclick = () => dash.setParams({ chance: k === 'win' ? null : k }); seg.append(b);
    });
    wrap.append(l, seg); return wrap;
  };
})();

// ---------- on phones: a link in a table or records list opens a summary sheet first,
// with a clear button to the page (a tap in a dense table is easy to make by mistake)
(function () {
  const touch = () => window.matchMedia('(hover: none) and (pointer: coarse)').matches;
  const rows = (name) => { const d = dash.data(name); return d.status === 'ok' ? d.data : null; };
  const fmtDate = (x) => (x ? new Date(x).toLocaleDateString('en-GB', { month: 'short', year: 'numeric' }) : '…');

  const facts = (params) => {
    if (params.season) {
      const s = (rows('seasons') || []).find((r) => r.season_id === params.season);
      if (!s) return null;
      return { title: s.label, open: 'Open the season', items: [
        ['Aired', `${fmtDate(s.premiere_date)} – ${fmtDate(s.finale_date)}`],
        ['Winner', s.winner || (s.airing ? 'Still airing' : '–')],
        ['Runner-up', s.runner_up || '–'],
        ['Miss Congeniality', s.miss_congeniality ? s.miss_congeniality + (s.miss_congeniality_note ? ' †' : '') : '–'],
        ['Queens · episodes', `${s.n_queens} · ${s.n_episodes}`],
        ['Lip syncs', String(s.n_lipsyncs)],
      ], note: s.miss_congeniality_note ? `† ${s.miss_congeniality_note}` : null };
    }
    if (params.queen) {
      const c = (rows('careers') || []).find((r) => r.queen_id === params.queen);
      if (!c) return null;
      const seasons = c.seasons.split(' ').map((sid) => drSeasonLabel(sid)).join(', ');
      return { title: c.name, queen: c.queen_id, open: 'Open her page', items: [
        ['Seasons', `${c.n_seasons}: ${seasons}`],
        ['Best placing', c.n_titles ? `Won ${c.n_titles === 1 ? 'once' : `${c.n_titles} times`}` : c.best_rank ? drRankText(c.best_rank) : '–'],
        ['Challenge wins', String(c.challenge_wins)],
        ['Lip syncs', `${c.lipsync_wins} won, ${c.lipsync_losses} lost`],
      ] };
    }
    if (params.franchise) {
      const ss = (rows('seasons') || []).filter((r) => r.franchise_id === params.franchise);
      if (!ss.length) return null;
      const years = ss.map((r) => +r.year);
      return { title: ss[0].franchise, open: 'Open the franchise', items: [
        ['Seasons', `${ss.length} (${Math.min(...years)}${Math.max(...years) > Math.min(...years) ? `–${Math.max(...years)}` : ''})`],
        ['Queens', String(d3.sum(ss, (r) => r.n_queens))],
        ['Latest winner', (ss.filter((r) => r.winner).pop() || {}).winner || '–'],
      ] };
    }
    return null;
  };

  let dlg;
  const sheet = (a, f) => {
    if (!dlg) {
      dlg = document.createElement('dialog'); dlg.className = 'dr-sheet';
      dlg.addEventListener('click', (e) => { if (e.target === dlg) dlg.close(); });   // tap outside
      document.body.append(dlg);
    }
    const h = document.createElement('h3'); h.textContent = f.title;
    if (f.queen) { h.classList.add('dr-sheet-queen'); h.prepend(drPortrait(f.queen, f.title, 'md')); }
    const dl = document.createElement('dl');
    f.items.forEach(([k, v]) => { const dt = document.createElement('dt'); dt.textContent = k; const dd = document.createElement('dd'); dd.textContent = v; dl.append(dt, dd); });
    const go = document.createElement('a'); go.className = 'dr-sheet-go'; go.href = a.href; go.textContent = f.open + ' →';
    go.addEventListener('click', (e) => { e.preventDefault(); dlg.close(); dash.go(Object.fromEntries(new URL(a.href, location.href).searchParams)); });
    const close = document.createElement('button'); close.type = 'button'; close.className = 'dr-sheet-close'; close.textContent = 'Close';
    close.onclick = () => dlg.close();
    const parts = [h, dl];
    if (f.note) { const n = document.createElement('p'); n.className = 'dr-muted'; n.textContent = f.note; parts.push(n); }
    const actions = document.createElement('div'); actions.className = 'dr-sheet-actions'; actions.append(go, close);
    dlg.replaceChildren(...parts, actions);
    dlg.showModal();
    go.focus();
  };

  // capture phase: runs before the runtime's own link handling
  document.addEventListener('click', (e) => {
    if (!touch() || e.button !== 0 || e.metaKey || e.ctrlKey) return;
    const a = e.target.closest && e.target.closest('.dr-table a[data-nav], .dr-card ol a[data-nav]');
    if (!a || (dlg && dlg.contains(a))) return;
    const f = facts(Object.fromEntries(new URL(a.href, location.href).searchParams));
    if (!f) return;   // nothing to summarise: follow the link
    e.preventDefault(); e.stopPropagation();
    sheet(a, f);
  }, true);
})();
