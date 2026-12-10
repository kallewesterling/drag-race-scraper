// What-if engine: replay a season's track records, with any episode changed, and give each
// queen's chance of winning after every episode. It is the placement model's "unfolding"
// model (analysis/placement_model.py: season_records + GroupedLogit) rewritten for the
// browser: a queen's score is coef · (wins, highs, lows, bottoms so far); her chance is
// the softmax of the scores of the queens still in the competition.
//
// Season data (data/whatif.json, one row per season):
//   coef     [wins, highs, lows, bottoms] weights fitted without this season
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

  function softmax(coef, counts, active) {
    const ids = [...active.entries()].filter(([, on]) => on).map(([q]) => q);
    const s = ids.map((q) => counts.get(q).reduce((a, c, i) => a + c * coef[i], 0));
    const m = Math.max(...s);
    const e = s.map((v) => Math.exp(v - m));
    const z = e.reduce((a, b) => a + b, 0);
    return new Map(ids.map((q, i) => [q, e[i] / z]));
  }

  // all prediction points: the season's own, then any added episodes (in alt) after its last
  function points(S, alt = {}) {
    const last = Math.max(...S.events.map((e) => e.episode), ...S.pred);
    const added = Object.keys(alt).map(Number).filter((e) => e > last).sort((a, b) => a - b);
    return { pred: [...S.pred, ...added], added, last };
  }

  function replay(S, upto, alt = {}) {
    const { pred, added } = points(S, alt);
    const counts = new Map(S.queens.map((q) => [q.queen_id, [0, 0, 0, 0]]));
    const active = new Map(S.queens.map((q) => [q.queen_id, true]));
    const userOut = new Set(); // sent home by a change: her later real results no longer count
    const called = new Set(pred.slice(0, upto));
    const lastEp = upto > 0 ? pred[Math.min(upto, pred.length) - 1] : -Infinity;
    const events = [...S.events, ...added.map((e) => ({ episode: e, codes: {} }))];
    const snaps = [{ episode: 0, p: softmax(S.coef, counts, active), active: new Map(active) }];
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
          if (c === 'E') { active.set(q, false); if (q in over) userOut.add(q); } else if (c === 'R') active.set(q, true);
        }
      }
      if (called.has(ev.episode)) snaps.push({ episode: ev.episode, p: softmax(S.coef, counts, active), active: new Map(active) });
    }
    return { snaps, counts, active, pred };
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

  const api = { replay, branchAlt, actualCode, points, encodeAlt, decodeAlt };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.drWhatIf = api;
})(typeof window !== 'undefined' ? window : globalThis);
