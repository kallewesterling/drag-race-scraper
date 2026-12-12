// The queen search (web/js/ask-engine.js): sentences become the right conditions, and the
// queens found are exactly those the data says, checked here against the rows directly.
// Run by tests/test_ask_engine.py; prints a JSON summary.
const path = require('path');
const root = path.resolve(__dirname, '..');
const A = require(path.join(root, 'web/js/ask-engine.js'));
const rows = (n) => require(path.join(root, `web/data/${n}.json`)).rows;
const recs = rows('season_records'), lipsyncs = rows('lipsyncs'), seasons = rows('seasons');
const names = new Map(recs.map((r) => [r.queen_id, r.name]));
const track = rows('track_records'), episodes = rows('episodes');
const idx = A.index({ careers: [...names].map(([queen_id, name]) => ({ queen_id, name })), records: recs, lipsyncs, seasons, track, episodes });
const ids = (q) => { const p = A.parse(q, idx); return { p, got: A.run(p.conds, idx).map((h) => h.queen.id).sort() }; };
const same = (a, b) => a.length === b.length && a.every((x, i) => x === b[i]);
const by = (f) => [...new Set(recs.filter(f).map((r) => r.queen_id))].sort();
const sum = (id, f, keep = () => true) => recs.filter((r) => r.queen_id === id && keep(r)).reduce((a, r) => a + (+r[f] || 0), 0);
const allQ = [...names.keys()];
const S = new Map(seasons.map((s) => [s.season_id, s]));
const lsOf = (id) => lipsyncs.filter((l) => l.queens.some((q) => q.queen_id === id));
const res = (l, id) => { const r = l.queens.find((q) => q.queen_id === id).result || ''; return /won/.test(r) ? 'won' : /lost/.test(r) ? 'lost' : null; };

const EP = new Map(episodes.map((e) => [`${e.season_id}:${e.episode}`, e]));
const tr = (f) => [...new Set(track.filter(f).map((t) => t.queen_id))].sort();
const runOf = (q, pl) => { let best = 0, cur = 0, last = null; for (const t of track.filter((x) => x.queen_id === q).sort((a, b) => a.season_id.localeCompare(b.season_id) || a.episode - b.episode)) { if (t.season_id !== last) { cur = 0; last = t.season_id; } cur = pl.includes(t.placement) ? cur + 1 : 0; best = Math.max(best, cur); } return best; };
const firstEp = (q, sid) => Math.min(...track.filter((t) => t.queen_id === q && t.season_id === sid).map((t) => t.episode));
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
  ['won Snatch Game', tr((t) => t.placement === 'win' && (EP.get(`${t.season_id}:${t.episode}`) || {}).challenge_type === 'snatch_game')],
  ['who went home in episode 3 of UK 2?', tr((t) => t.season_id === 'uk-02' && t.episode === 3 && t.placement === 'eliminated')],
  ['won 3 challenges in a row', allQ.filter((q) => runOf(q, ['win']) >= 3).sort()],
  ['won a challenge in her first episode', tr((t) => t.placement === 'win' && t.episode === firstEp(t.queen_id, t.season_id))],
  ['queens from Texas', by((r) => String(r.hometown || '').split(',').some((x) => x.trim() === 'Texas'))],
  ['double shantay', allQ.filter((q) => lsOf(q).some((l) => l.queens.find((o) => o.queen_id === q).result === 'tie_won')).sort()],
  ['went home in a Rusical', tr((t) => t.placement === 'eliminated' && (EP.get(`${t.season_id}:${t.episode}`) || {}).challenge_type === 'rusical')],
  ['won a main season', by((r) => S.get(r.season_id).format === 'main' && +r.final_rank === 1)],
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
  wins_list: say('which challenges did Jinkx win?').startsWith(`Jinkx Monsoon won ${track.filter((t) => t.queen_id === 'jinkx-monsoon' && t.placement === 'win').length} challenges`),
  snatch_most: same(top('who won the most snatch games'), (() => { const c = new Map(); for (const t of track) if (t.placement === 'win' && (EP.get(`${t.season_id}:${t.episode}`) || {}).challenge_type === 'snatch_game') c.set(t.queen_id, (c.get(t.queen_id) || 0) + 1); const m = Math.max(...c.values()); return [...c].filter(([, v]) => v === m).map(([k]) => k).sort(); })()),
  how_many: say('how many queens won UK?').startsWith(`${by((r) => S.get(r.season_id).franchise_id === 'uk' && +r.final_rank === 1).length} queens won UK`),
};
// suggestions: every question offered is read in full, and its count is what the search finds
const SUGGEST_INPUTS = ['jin', 'jinkx', 'who won', 'snatch', 'uk 2', 'texas', 'britney', 'the you', 'lady gaga', 'most', 'dou', 'all stars 7', 'won a lip sync aga', 'won snatch game', 'ginger', 'beat jujubee', 'uk'];
const suggestBad = [];
for (const [x, seed] of [...SUGGEST_INPUTS.map((x) => [x, 0]), ...[1, 42, 999, 123456789, 2024].map((n) => ['', n])]) {
  const sug = A.suggest(x, idx, { seed });
  if (!sug.length) suggestBad.push({ x, why: 'none' });
  for (const g of sug.filter((y) => y.kind === 'ask')) {
    const p = A.parse(g.text, idx);
    const n = A.run(p.conds, idx, { sort: p.sort }).length;
    if (p.unknown.length || (g.n != null && g.n !== n)) suggestBad.push({ x, text: g.text, unknown: p.unknown, n: g.n, got: n });
  }
}
const checks = {
  suggestions: !suggestBad.length && A.suggest('jinkx', idx)[0].kind === 'queen' && A.suggest('jinkx', idx)[0].queen.id === 'jinkx-monsoon',
  superlatives: Object.values(supers).every(Boolean),
  unknown_reported: pizza.unknown.join(' ') === 'likes pizza' && pizza.conds.length === 1,
  name_search: name.conds.length === 0 && name.names.some((n) => n.id === 'bianca-del-rio'),
  us_pronoun: usPronoun.conds.length === 1 && usPronoun.conds[0].kind === 'rank',
  short_song_needs_context: A.parse('if she won', idx).conds.every((c) => c.kind !== 'ls'),
  nonempty_cases: cases.every(([, w]) => w.length > 0),
};
console.log(JSON.stringify({ cases: cases.length, failed, checks, supers, suggestBad }));
