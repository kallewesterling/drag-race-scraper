// The queen search (web/js/ask-engine.js): sentences become the right conditions, and the
// queens found are exactly those the data says, checked here against the rows directly.
// Run by tests/test_ask_engine.py; prints a JSON summary.
const path = require('path');
const root = path.resolve(__dirname, '..');
const A = require(path.join(root, 'web/js/ask-engine.js'));
const rows = (n) => require(path.join(root, `web/data/${n}.json`)).rows;
const recs = rows('season_records'), lipsyncs = rows('lipsyncs'), seasons = rows('seasons');
const names = new Map(recs.map((r) => [r.queen_id, r.name]));
const idx = A.index({ careers: [...names].map(([queen_id, name]) => ({ queen_id, name })), records: recs, lipsyncs, seasons });
const ids = (q) => { const p = A.parse(q, idx); return { p, got: A.run(p.conds, idx).map((h) => h.queen.id).sort() }; };
const same = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);
const by = (f) => [...new Set(recs.filter(f).map((r) => r.queen_id))].sort();
const sum = (id, f, keep = () => true) => recs.filter((r) => r.queen_id === id && keep(r)).reduce((a, r) => a + (+r[f] || 0), 0);
const allQ = [...names.keys()];
const S = new Map(seasons.map((s) => [s.season_id, s]));
const lsOf = (id) => lipsyncs.filter((l) => l.queens.some((q) => q.queen_id === id));
const res = (l, id) => { const r = l.queens.find((q) => q.queen_id === id).result || ''; return /won/.test(r) ? 'won' : /lost/.test(r) ? 'lost' : null; };

const cases = [
  ['won UK 2', by((r) => r.season_id === 'uk-02' && +r.final_rank === 1)],
  ['runner-up on US 6', by((r) => r.season_id === 'us-06' && +r.final_rank === 2)],
  ['first out on UK 1', by((r) => r.season_id === 'uk-01' && +r.final_rank === Math.max(...recs.filter((x) => x.season_id === 'uk-01').map((x) => +x.final_rank)))],
  ['never in the bottom on season 6', by((r) => r.season_id === 'us-06' && +r.bottoms === 0)],
  ['won at least 6 challenges', allQ.filter((q) => sum(q, 'wins') >= 6).sort()],
  ['won exactly 4 challenges on all stars', allQ.filter((q) => recs.some((r) => r.queen_id === q && S.get(r.season_id).franchise_id === 'us-as') && sum(q, 'wins', (r) => S.get(r.season_id).franchise_id === 'us-as') === 4).sort()],
  ['Miss Congeniality who came back', allQ.filter((q) => recs.filter((r) => r.queen_id === q).length >= 2 && recs.some((r) => r.queen_id === q && [true, 'True', 'true'].includes(r.miss_congeniality))).sort()],
  ['competed in 3 franchises', allQ.filter((q) => new Set(recs.filter((r) => r.queen_id === q).map((r) => S.get(r.season_id).franchise_id)).size === 3).sort()],
  ['won a lip sync to Whitney Houston', allQ.filter((q) => lsOf(q).some((l) => /Whitney Houston/.test(l.artist || '') && res(l, q) === 'won')).sort()],
  ['lip synced to Toxic', allQ.filter((q) => lsOf(q).some((l) => (l.song || '').trim() === 'Toxic')).sort()],
  ['lost a lip sync to Bianca Del Rio', allQ.filter((q) => lsOf(q).some((l) => res(l, q) === 'lost' && l.queens.some((o) => o.queen_id === 'bianca-del-rio'))).sort()],
  ['won a lip sync against Alyssa', allQ.filter((q) => lsOf(q).some((l) => res(l, q) === 'won' && l.queens.some((o) => o.queen_id !== q && ['alyssa-edwards', 'alyssa-hunter'].includes(o.queen_id)))).sort()],
  ['won a lip sync against a winner', allQ.filter((q) => lsOf(q).some((l) => res(l, q) === 'won' && l.queens.some((o) => o.queen_id !== q && recs.some((r) => r.queen_id === o.queen_id && +r.final_rank === 1)))).sort()],
  ['beat Monét X Change in a lip sync on All Stars', allQ.filter((q) => lsOf(q).some((l) => S.get(l.season_id).franchise_id === 'us-as' && res(l, q) === 'won' && l.queens.some((o) => o.queen_id !== q && o.queen_id === 'monet-x-change'))).sort()],
  ['won the lip sync against jinkx', allQ.filter((q) => lsOf(q).some((l) => res(l, q) === 'won' && l.queens.some((o) => o.queen_id !== q && o.queen_id === 'jinkx-monsoon'))).sort()],
  ['lost a lip sync', allQ.filter((q) => lsOf(q).some((l) => res(l, q) === 'lost')).sort()],
  ['beat the winner of UK 1 in a lip sync', allQ.filter((q) => lsOf(q).some((l) => res(l, q) === 'won' && l.queens.some((o) => o.queen_id !== q && recs.some((r) => r.queen_id === o.queen_id && r.season_id === 'uk-01' && +r.final_rank === 1)))).sort()],
  ['queens who never won their season', allQ.filter((q) => recs.some((r) => r.queen_id === q) && !recs.some((r) => r.queen_id === q && +r.final_rank === 1)).sort()],
  ['has anyone won twice?', allQ.filter((q) => recs.filter((r) => r.queen_id === q && +r.final_rank === 1).length === 2).sort()],
  ['who did Bob send home?', allQ.filter((q) => lsOf(q).some((l) => res(l, q) === 'lost' && l.queens.find((o) => o.queen_id === q).eliminated && l.queens.some((o) => o.queen_id === 'bob-the-drag-queen'))).sort()],
  ['queens over 40', by((r) => +r.age > 40)],
  ['won a lip sync against jinx monsoon', allQ.filter((q) => lsOf(q).some((l) => res(l, q) === 'won' && l.queens.some((o) => o.queen_id !== q && o.queen_id === 'jinkx-monsoon'))).sort()],
  ['who was 21 and won', by((r) => +r.age === 21).filter((q) => recs.some((r) => r.queen_id === q && +r.final_rank === 1)).sort()],
];
const failed = [];
for (const [q, want] of cases) {
  const { p, got } = ids(q);
  if (p.unknown.length || !same(got, want)) failed.push({ q, unknown: p.unknown, conds: p.conds.map((c) => c.text), got: got.length, want: want.length, extra: got.filter((x) => !want.includes(x)).slice(0, 5), missing: want.filter((x) => !got.includes(x)).slice(0, 5) });
}
// what it must not do: guess at what it doesn't know, or turn plain words into names
const pizza = A.parse('won 3 challenges and likes pizza', idx);
const name = A.parse('bianca', idx);
const usPronoun = A.parse('tell us who won', idx);
// superlatives and questions about one queen, against the rows
const top = (q) => { const p = A.parse(q, idx); const h = A.run(p.conds, idx, { sort: p.sort }); return h.filter((x) => x.value === h[0].value).map((x) => x.queen.id).sort(); };
const winsOf = (q) => sum(q, 'wins');
const mostWins = Math.max(...allQ.map(winsOf));
const winAges = recs.filter((r) => +r.final_rank === 1 && r.age != null && r.age !== '').map((r) => +r.age);
const say = (q) => { const p = A.parse(q, idx); return A.answer(p, A.run(p.conds, idx, { sort: p.sort }), idx).map((x) => (typeof x === 'string' ? x : x.queen.name)).join(''); };
const supers = {
  most_challenges: same(top('Who won the most challenges?'), allQ.filter((q) => winsOf(q) === mostWins).sort()),
  youngest_winner: same(top('the youngest winner'), [...new Set(recs.filter((r) => +r.final_rank === 1 && +r.age === Math.min(...winAges)).map((r) => r.queen_id))].sort()),
  fact_wins: say('how many challenges did Jinkx win?').startsWith(`Jinkx Monsoon won ${winsOf('jinkx-monsoon')} challenges`),
  fact_ls: say('How many lip syncs did Jujubee win?') === `Jujubee won ${sum('jujubee', 'ls_won')} lip syncs and lost ${sum('jujubee', 'ls_lost')}.`,
  typo_read: A.parse('jinx monsoon', idx).fixed.some((x) => x.to === 'Jinkx Monsoon'),
  how_many: say('how many queens won UK?').startsWith(`${by((r) => S.get(r.season_id).franchise_id === 'uk' && +r.final_rank === 1).length} queens won UK`),
};
const checks = {
  superlatives: Object.values(supers).every(Boolean),
  unknown_reported: pizza.unknown.join(' ') === 'likes pizza' && pizza.conds.length === 1,
  name_search: name.conds.length === 0 && name.names.some((n) => n.id === 'bianca-del-rio'),
  us_pronoun: usPronoun.conds.length === 1 && usPronoun.conds[0].kind === 'rank',
  short_song_needs_context: A.parse('if she won', idx).conds.every((c) => c.kind !== 'ls'),
  nonempty_cases: cases.every(([, w]) => w.length > 0),
};
console.log(JSON.stringify({ cases: cases.length, failed, checks, supers }));
