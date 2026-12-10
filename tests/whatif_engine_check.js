// Replaying every season as it happened in web/js/whatif-engine.js must reproduce the
// placement model's own win probabilities (output/analysis/placement.json).
// Run by tests/test_whatif_engine.py; prints a JSON summary.
const path = require('path');
const root = path.resolve(__dirname, '..');
const W = require(path.join(root, 'web/js/whatif-engine.js'));
const data = require(path.join(root, 'web/data/whatif.json')).rows;
const model = require(path.join(root, 'output/analysis/placement.json')).unfolding.seasons;
let worst = 0, n = 0;
const bad = [];
for (const S of data) {
  const M = model.find((m) => m.season_id === S.season_id);
  const { snaps } = W.replay(S, S.pred.length);
  M.episodes.forEach((e, i) => {
    const snap = snaps.find((s) => s.episode === e);
    for (const q of M.queens) {
      const want = q.p_win[i], got = snap ? snap.p.get(q.queen_id) : undefined;
      if (want == null && got == null) continue;
      const d = Math.abs((want ?? 0) - (got ?? 0)); n += 1;
      worst = Math.max(worst, d);
      if (d > 0.001) bad.push(`${S.season_id} ep${e} ${q.queen_id}: model ${want}, engine ${got}`);
    }
  });
}
// a changed result removes the queen and renormalises; the URL form round-trips
const S = data.find((s) => s.season_id === 'us-05');
const alt = { 3: { 'jinkx-monsoon': 'E' } };
const r = W.replay(S, 4, alt);
const total = [...r.snaps.at(-1).p.values()].reduce((a, b) => a + b, 0);
console.log(JSON.stringify({
  compared: n, worst, mismatches: bad.slice(0, 10), n_mismatches: bad.length,
  scenario_ok: !r.snaps.at(-1).p.has('jinkx-monsoon') && Math.abs(total - 1) < 1e-9,
  roundtrip_ok: JSON.stringify(W.decodeAlt(S, W.encodeAlt(S, alt))) === JSON.stringify(alt),
}));
