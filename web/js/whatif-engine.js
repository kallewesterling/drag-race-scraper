// What-if engine: replay a season's track records, with any episode changed, and give each
// queen's chance of winning after every episode. It is the placement model's "unfolding"
// model (analysis/placement_model.py: season_records + GroupedLogit) rewritten for the
// browser: a queen's score is coef · (wins, highs, lows, bottoms so far); her chance is
// the softmax of the scores of the queens still in the competition.
//
// Season data (data/whatif.json, one row per season):
//   coef     [wins, highs, lows, bottoms] weights fitted without this season
//   temp     [a, b]: calibration, the score is multiplied by exp(a + b * log(queens left / 8))
//   chol     Cholesky factor of the coefficients' covariance: 80% ranges come from 200
//            coefficient draws (mulberry32, seed 20261210, Box-Muller), as in the model
//   ep, el   episode-placement and elimination weights on the record as rates, and
//   targets  queens left after each prediction episode: the season simulation
//            (analysis/season_sim.py), played forward by `simulate`
//   pred     episodes after which the model predicts (in order)
//   events   [{episode, codes: {queen_id: "W"|"H"|"S"|"L"|"B"|"E"|"R"|"1"|"2", ...}}]
//            one character per row: placements, E out, R returned, 1/2 finale
//   queens   [{queen_id, name, final_rank}]
//
// A scenario: `upto` (how many prediction points are called) and `alt`
// ({episode: {queen_id: code}}): changed results. Episodes after the season's last one
// can be added in `alt` (playing an airing season forward).

(function (root) {
  const KEY = { W: 0, H: 1, L: 2, B: 3 };
  const N_DRAWS = 200, SEED = 20261210, RANGE = [20, 179];

  function mulberry32(seed) {
    let a = seed >>> 0;
    return function () {
      a = (a + 0x6D2B79F5) >>> 0;
      let t = Math.imul(a ^ (a >>> 15), a | 1) >>> 0;
      t = ((t + Math.imul(t ^ (t >>> 7), t | 61)) >>> 0 ^ t) >>> 0;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  let Z = null; // N_DRAWS x 4 standard normals, in the model's order
  function draws() {
    if (Z) return Z;
    const rnd = mulberry32(SEED), flat = [];
    for (let i = 0; i < N_DRAWS * 4; i++) {
      const u1 = 1 - rnd(), u2 = rnd();
      flat.push(Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2));
    }
    Z = Array.from({ length: N_DRAWS }, (_, k) => flat.slice(k * 4, k * 4 + 4));
    return Z;
  }

  const tau = (S, n) => (S.temp ? Math.exp(S.temp[0] + S.temp[1] * Math.log(n / 8)) : 1);

  function softmax(coef, counts, active, S) {
    const ids = [...active.entries()].filter(([, on]) => on).map(([q]) => q);
    const t = tau(S || {}, ids.length);
    const s = ids.map((q) => t * coef.reduce((a, w, i) => a + w * counts.get(q)[i], 0));
    const m = Math.max(...s);
    const e = s.map((v) => Math.exp(v - m));
    const z = e.reduce((a, b) => a + b, 0);
    return new Map(ids.map((q, i) => [q, e[i] / z]));
  }

  // 80% range of each chance at a snapshot, from the coefficients' uncertainty
  function ranges(S, snap) {
    if (!S.chol) return new Map();
    const per = new Map([...snap.p.keys()].map((q) => [q, []]));
    for (const z of draws()) {
      const coef = S.coef.map((c, i) => c + S.chol[i].reduce((a, l, j) => a + l * z[j], 0));
      for (const [q, v] of softmax(coef, snap.counts, snap.active, S)) per.get(q).push(v);
    }
    return new Map([...per].map(([q, v]) => { v.sort((a, b) => a - b); return [q, [v[RANGE[0]], v[RANGE[1]]]]; }));
  }

  // all prediction points: the season's own, then any added episodes (in alt) after its last
  function points(S, alt = {}) {
    const last = Math.max(...S.events.map((e) => e.episode), ...S.pred);
    const added = Object.keys(alt).map(Number).filter((e) => e > last).sort((a, b) => a - b);
    return { pred: [...S.pred, ...added], added, last };
  }

  function replay(S, upto, alt = {}) {
    const { pred, added } = points(S, alt);
    const counts = new Map(S.queens.map((q) => [q.queen_id, [0, 0, 0, 0, 0]])); // wins, highs, lows, bottoms, episodes
    const active = new Map(S.queens.map((q) => [q.queen_id, true]));
    const userOut = new Set(); // sent home by a change: her later real results no longer count
    const called = new Set(pred.slice(0, upto));
    const lastEp = upto > 0 ? pred[Math.min(upto, pred.length) - 1] : -Infinity;
    const events = [...S.events, ...added.map((e) => ({ episode: e, codes: {} }))];
    const snap = (episode) => ({ episode, p: softmax(S.coef, counts, active, S), active: new Map(active),
      counts: new Map([...counts].map(([q, c]) => [q, [...c]])) });
    const snaps = [snap(0)];
    for (const ev of events) {
      if (ev.episode > lastEp) break;
      const over = alt[ev.episode] || {};
      const ids = new Set([...Object.keys(ev.codes), ...Object.keys(over)]);
      for (const q of ids) {
        if (!counts.has(q)) continue;
        let code;
        if (q in over) code = over[q];
        else if (userOut.has(q)) continue;
        else code = ev.codes[q];
        for (const c of code) {
          if (c in KEY) counts.get(q)[KEY[c]] += 1;
          if ('WHSLB'.includes(c)) counts.get(q)[4] += 1;
          if (c === 'E') { active.set(q, false); if (q in over) userOut.add(q); } else if (c === 'R') active.set(q, true);
        }
      }
      if (called.has(ev.episode)) snaps.push(snap(ev.episode));
    }
    return { snaps, counts, active, pred };
  }

  // ---------- the rest of the season, simulated (analysis/season_sim.py: simulate)
  // From snapshot `i` (after i prediction episodes): each later episode ranks the queens
  // by their record as rates plus Gumbel noise (Plackett-Luce), puts them in tiers
  // (tierSizes), sends home as many as the season really lost then (S.targets) from the
  // bottom, and ends with the win model among the finalists. Returns per queen her
  // chance to reach the finale, to go home in the next episode (null if the next is the
  // finale) and to win.
  function tierSizes(cur, k) {
    const b = Math.min(cur - 1, k ? k + 1 : 2);
    const rest = Math.max(0, cur - 1 - b);
    const h = Math.min(2, Math.floor(rest / 2));
    const lo = Math.min(2, Math.floor((rest - h) / 2));
    return [1, h, lo, b];
  }
  const rateScore = (c, coef) => coef.reduce((a, w, m) => a + (w * c[m]) / (c[4] + 2), 0);

  function simulate(S, snap, i, nSims = 2000, seed = 1) {
    const ids = [...snap.active].filter(([, on]) => on).map(([q]) => q);
    const targets = (S.targets || []).slice(i);
    const Q = ids.length, rnd = mulberry32(seed);
    const fin = new Array(Q).fill(0), out = new Array(Q).fill(0), win = new Array(Q).fill(0);
    const gumbel = () => -Math.log(-Math.log(rnd() * (1 - 2e-12) + 1e-12));
    const byScore = (a, b) => b[1] - a[1];
    for (let s = 0; s < nSims; s++) {
      const C = ids.map((q) => [...snap.counts.get(q)]);
      const alive = new Array(Q).fill(true);
      let cur = Q;
      targets.forEach((target, j) => {
        const k = Math.max(0, Math.min(cur - 1, cur - target));
        const [, h, lo, b] = tierSizes(cur, k);
        const perf = [];
        for (let x = 0; x < Q; x++) if (alive[x]) perf.push([x, rateScore(C[x], S.ep) + gumbel()]);
        perf.sort(byScore);
        const gone = new Set(k ? perf.slice(cur - b).map(([x]) => [x, rateScore(C[x], S.el) + gumbel()]).sort(byScore).slice(0, k).map(([x]) => x) : []);
        perf.forEach(([x], pos) => {
          if (gone.has(x)) return;
          C[x][4] += 1;
          if (pos === 0) C[x][0] += 1;
          else if (pos < 1 + h) C[x][1] += 1;
          else if (pos >= cur - b) C[x][3] += 1;
          else if (pos >= cur - b - lo) C[x][2] += 1;
        });
        for (const x of gone) { alive[x] = false; if (j === 0) out[x] += 1; }
        cur -= k;
      });
      const t = tau(S, cur);
      const sc = C.map((c, x) => (alive[x] ? t * S.coef.reduce((a, w, m) => a + w * c[m], 0) : -Infinity));
      const mx = Math.max(...sc), e = sc.map((v) => Math.exp(v - mx)), z = e.reduce((a, b) => a + b, 0);
      for (let x = 0; x < Q; x++) { if (alive[x]) fin[x] += 1; win[x] += e[x] / z; }
    }
    return new Map(ids.map((q, x) => [q, { finale: fin[x] / nSims, outNext: targets.length ? out[x] / nSims : null, win: win[x] / nSims }]));
  }

  // the result of one episode for one queen, as it happened (last placement character)
  function actualCode(S, episode, q) {
    const ev = S.events.find((e) => e.episode === episode);
    const c = ev && ev.codes[q];
    return c ? c[c.length - 1] : null;
  }

  // the next episode, decided: queen `q` gets `code` (E goes home, W wins), everyone else
  // still in is safe. Returns the alt for that scenario, or null if there is no next episode.
  function branchAlt(S, upto, alt, q, code, allowAdd) {
    const { pred, last } = points(S, alt);
    let e = pred[upto];
    if (e == null) {
      if (!allowAdd) return null;
      e = Math.max(last, ...pred) + 1;
    }
    const { active } = replay(S, upto, alt);
    const ep = {};
    for (const [id, on] of active) if (on) ep[id] = 'S';
    ep[q] = code;
    return { ...alt, [e]: ep };
  }

  // URL form: "episode-queenIndex-code" joined by "."
  function encodeAlt(S, alt) {
    const idx = new Map(S.queens.map((q, i) => [q.queen_id, i]));
    return Object.entries(alt).flatMap(([e, m]) => Object.entries(m)
      .filter(([q, c]) => c !== (S.events.find((x) => x.episode === +e) || { codes: {} }).codes[q])
      .map(([q, c]) => `${e}-${idx.get(q)}-${c}`)).join('.');
  }
  function decodeAlt(S, str) {
    const alt = {};
    (str || '').split('.').filter(Boolean).forEach((part) => {
      const [e, i, c] = part.split('-');
      const q = S.queens[+i];
      if (!q || !/^[WHSLBE]$/.test(c) || !(+e > 0)) return;
      (alt[+e] = alt[+e] || {})[q.queen_id] = c;
    });
    return alt;
  }

  const api = { replay, ranges, simulate, branchAlt, actualCode, points, encodeAlt, decodeAlt, mulberry32 };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.drWhatIf = api;
})(typeof window !== 'undefined' ? window : globalThis);
