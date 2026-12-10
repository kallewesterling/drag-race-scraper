// Replaying every season as it happened in web/js/whatif-engine.js must reproduce the
// placement model's own win probabilities (output/analysis/placement.json).
// Run by tests/test_whatif_engine.py; prints a JSON summary.
const path = require('path');
const root = path.resolve(__dirname, '..');
const W = require(path.join(root, 'web/js/whatif-engine.js'));
const data = require(path.join(root, 'web/data/whatif.json')).rows;
const model = require(path.join(root, 'output/analysis/placement.json')).unfolding.seasons;
let worst = 0, n = 0, nr = 0;
const bad = [];
for (const S of data) {
  const M = model.find((m) => m.season_id === S.season_id);
  const { snaps } = W.replay(S, S.pred.length);
  M.episodes.forEach((e, i) => {
    const snap = snaps.find((s) => s.episode === e);
    const rg = snap && i % 3 === 0 ? W.ranges(S, snap) : null; // ranges: every third point (slow-ish)
    for (const q of M.queens) {
      const want = q.p_win[i], got = snap ? snap.p.get(q.queen_id) : undefined;
      if (want == null && got == null) continue;
      const d = Math.abs((want ?? 0) - (got ?? 0)); n += 1;
      worst = Math.max(worst, d);
      if (d > 0.001) bad.push(`${S.season_id} ep${e} ${q.queen_id}: model ${want}, engine ${got}`);
      if (rg && rg.has(q.queen_id) && q.p_lo[i] != null) {
        const [lo, hi] = rg.get(q.queen_id); nr += 1;
        if (Math.abs(lo - q.p_lo[i]) > 0.001 || Math.abs(hi - q.p_hi[i]) > 0.001) bad.push(`${S.season_id} ep${e} ${q.queen_id}: range model ${q.p_lo[i]}-${q.p_hi[i]}, engine ${lo}-${hi}`);
      }
    }
  });
}
// the simulation matches analysis/season_sim.py within simulation noise (every 7th point)
const sim = require(path.join(root, 'output/analysis/season_sim.json')).seasons;
let simN = 0, simSum = 0, simSigned = 0, simWorst = 0;
for (const S of data) {
  const M = sim.find((m) => m.season_id === S.season_id);
  if (!M) continue;
  const { snaps } = W.replay(S, S.pred.length);
  snaps.forEach((snap, i) => {
    if ((i + S.season_id.length) % 7) return;
    const got = W.simulate(S, snap, i, 4000, 7);
    for (const row of M.snapshots.filter((r) => r.episode === snap.episode)) {
      const g = got.get(row.queen_id);
      if (!g) { bad.push(`${S.season_id} ep${snap.episode} ${row.queen_id}: not in the engine's simulation`); continue; }
      for (const [a, b] of [[g.finale, row.p_finale], [g.outNext, row.p_out_next]]) {
        if (a == null || b == null) { if (a !== b) bad.push(`${S.season_id} ep${snap.episode} ${row.queen_id}: out-next ${b} vs ${a}`); continue; }
        const d = Math.abs(a - b); simN += 1; simSum += d; simSigned += a - b; simWorst = Math.max(simWorst, d);
      }
    }
  });
}
// a changed result removes the queen and renormalises; the URL form round-trips
const S = data.find((s) => s.season_id === 'us-05');
const alt = { 3: { 'jinkx-monsoon': 'E' } };
const r = W.replay(S, 4, alt);
const total = [...r.snaps.at(-1).p.values()].reduce((a, b) => a + b, 0);
console.log(JSON.stringify({
  compared: n, ranges_compared: nr, worst, sim_compared: simN, sim_mean_diff: simSum / Math.max(simN, 1), sim_bias: simSigned / Math.max(simN, 1), sim_worst: simWorst, mismatches: bad.slice(0, 10), n_mismatches: bad.length,
  scenario_ok: !r.snaps.at(-1).p.has('jinkx-monsoon') && Math.abs(total - 1) < 1e-9,
  roundtrip_ok: JSON.stringify(W.decodeAlt(S, W.encodeAlt(S, alt))) === JSON.stringify(alt),
}));
