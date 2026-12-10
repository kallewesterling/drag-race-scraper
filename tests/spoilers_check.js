// Loads the dashboard in jsdom and checks the spoiler filter:
//  - with nothing hidden, the careers and headline counts computed in the page equal
//    careers.json and summary.json from the export
//  - with the airing seasons hidden, none of their rows reach any dataset
// Run by tests/test_spoilers.py; prints a JSON summary.
const { JSDOM, VirtualConsole } = require('jsdom');
const fs = require('fs'); const path = require('path');
const root = path.resolve(__dirname, '..', 'web');
const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
const json = (n) => JSON.parse(fs.readFileSync(path.join(root, 'data', n + '.json'), 'utf8'));

function page(stored) {
  const errors = [];
  const vc = new VirtualConsole(); vc.on('error', (e) => errors.push(String(e && e.stack || e)));
  const dom = new JSDOM(html, { url: 'http://localhost/?tab=overview', runScripts: 'outside-only', pretendToBeVisual: true, virtualConsole: vc });
  const w = dom.window;
  if (stored) w.localStorage.setItem('dr-spoilers', JSON.stringify(stored));
  Object.defineProperty(w.HTMLElement.prototype, 'clientWidth', { get() { return 1000; } });
  w.SVGElement.prototype.getComputedTextLength = function () { return 50; };
  w.ResizeObserver = class { observe() {} }; w.CSS = { escape: (s) => s }; w.scrollTo = () => {};
  w.matchMedia = () => ({ matches: false, addEventListener() {} }); w.HTMLElement.prototype.scrollIntoView = function () {};
  w.fetch = (url) => Promise.resolve({ ok: true, json: () => Promise.resolve(JSON.parse(fs.readFileSync(path.join(root, new URL(url, 'http://localhost/').pathname), 'utf8'))) });
  for (const src of [...html.matchAll(/<script src="([^"]+)"/g)].map((m) => m[1])) w.eval(fs.readFileSync(path.join(root, src), 'utf8'));
  return { w, errors };
}
const settle = (w, ids) => new Promise((res) => {
  const tick = () => (ids.every((id) => w.dash.data(id).status === 'ok') ? res() : setTimeout(tick, 50));
  ids.forEach((id) => w.dash.data(id)); tick();
});
const norm = (rows) => JSON.stringify([...rows].map((r) => ({ ...r, best_rank: r.best_rank == null ? null : +r.best_rank })).sort((a, b) => (a.queen_id < b.queen_id ? -1 : 1)));

(async () => {
  const out = {};
  // 1. everything shown
  const A = page({ all: true });
  await settle(A.w, ['careers', 'summary']);
  out.careers_equal = norm(A.w.dash.data('careers').data) === norm(json('careers').rows);
  out.summary_equal = JSON.stringify(A.w.dash.data('summary').data[0]) === JSON.stringify(json('summary').rows[0]);
  if (!out.summary_equal) out.summary = [A.w.dash.data('summary').data[0], json('summary').rows[0]];
  // 2. default: sensitive seasons hidden
  const B = page(null);
  const ids = ['seasons', 'season_records', 'track_records', 'lipsyncs', 'frontrunners', 'whatif', 'career_seasons', 'lipsync_ratings', 'careers', 'summary'];
  await settle(B.w, ids);
  const hidden = [...B.w.drHidden()];
  out.hidden = hidden;
  out.leaks = ids.flatMap((id) => B.w.dash.data(id).data.filter((r) => hidden.includes(r.season_id) || (typeof r.seasons === 'string' && r.seasons.split(' ').some((s) => hidden.includes(s)))).map(() => id));
  out.leaks = [...new Set(out.leaks)];
  out.fewer_seasons = B.w.dash.data('summary').data[0].seasons === json('summary').rows[0].seasons - hidden.length;
  out.errors = [...A.errors, ...B.errors].slice(0, 5);
  console.log(JSON.stringify(out));
  process.exit(0);
})();
