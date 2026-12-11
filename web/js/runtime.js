// A small runtime for the dashboard: loads the datasets in data/, and redraws every
// [data-draw] element when data arrives, the page width or colour scheme changes, or a
// parameter (the chosen season) changes. One function draws each element ("one writer").
//
//   dash.draw(name, fn)      fn(el) fills every element with data-draw="name"
//   dash.data(id)            {status: 'loading' | 'ok' | 'error', data: rows}; loads data/<id>.json
//   dash.calc(id, {inputs, fn})  a dataset computed from others: fn(...inputRows)
//   dash.params()            the page's parameters, kept in the URL (?season=us-16)
//   dash.setParams(obj)      change parameters and redraw (replaces the history entry)
//   dash.go(obj)             navigate: set exactly these parameters, as a new history entry
//   <a data-nav href="?tab=queens&queen=x">  a link handled by dash.go (no page load)
//
// Elements inside a [hidden] panel are not drawn; they are drawn when their tab is shown.
//   dash.colors              the categorical series colours, resolved for the current scheme
//   dash.setFilter(fn)       fn(id, rows) -> rows (or null: not ready) for every loaded dataset;
//                            call again (same or new fn) to re-filter and redraw (spoilers.js)
//   dash.raw(id)             a loaded dataset, unfiltered

(function () {
  const loaded = new Map();   // id -> {status, data}
  const calcs = new Map();    // id -> {inputs, fn, key, value}
  const draws = [];           // [name, fn]
  let params = Object.fromEntries(new URLSearchParams(location.search));
  let queued = false;
  let filter = null, filterVersion = 0;

  function readColors() {
    const s = getComputedStyle(document.documentElement);
    return Array.from({ length: 8 }, (_, i) => s.getPropertyValue(`--series-${i + 1}`).trim());
  }

  function schedule() {
    if (queued) return;
    queued = true;
    // next frame, or a timer if frames are paused (background tabs, some headless browsers)
    const go = () => { if (!queued) return; queued = false; run(); };
    requestAnimationFrame(go);
    setTimeout(go, 100);
  }

  function run() {
    for (const [name, fn] of draws) {
      document.querySelectorAll(`[data-draw="${CSS.escape(name)}"]`).forEach((el) => {
        if (el.closest('[hidden]')) return;
        try { fn(el); } catch (e) { console.error(`draw "${name}" failed`, e); }
      });
    }
  }

  function load(id) {
    const entry = { status: 'loading', data: [] };
    loaded.set(id, entry);
    fetch(`data/${encodeURIComponent(id)}.json`)
      .then((r) => { if (!r.ok) throw new Error(`${r.status} ${r.statusText}`); return r.json(); })
      .then((j) => { entry.status = 'ok'; entry.data = j.rows; entry.meta = j.meta; })
      .catch((e) => { entry.status = 'error'; entry.error = e; console.error(`dataset "${id}" failed to load`, e); })
      .finally(schedule);
    return entry;
  }

  function data(id) {
    const c = calcs.get(id);
    if (c) {
      const ins = c.inputs.map(data);
      if (ins.some((d) => d.status === 'error')) return { status: 'error', data: [] };
      if (ins.some((d) => d.status !== 'ok')) return { status: 'loading', data: [] };
      if (c.key.length !== ins.length || c.key.some((d, i) => d !== ins[i].data)) {
        c.key = ins.map((d) => d.data);
        c.value = { status: 'ok', data: c.fn(...c.key) };
      }
      return c.value;
    }
    return view(id, raw(id));
  }

  function raw(id) { return loaded.get(id) || load(id); }

  // the filtered rows, cached until the raw rows or the filter change (so caches keyed on
  // the rows array, such as drBy and dash.calc, stay valid in between)
  function view(id, entry) {
    if (!filter || entry.status !== 'ok') return entry;
    if (entry.viewOf !== entry.data || entry.viewVersion !== filterVersion) {
      const rows = filter(id, entry.data);
      if (rows == null) return { status: 'loading', data: [] };
      entry.view = rows === entry.data ? entry : { status: 'ok', data: rows, meta: entry.meta };
      entry.viewOf = entry.data; entry.viewVersion = filterVersion;
    }
    return entry.view;
  }

  window.dash = {
    colors: readColors(),
    draw(name, fn) { draws.push([name, fn]); schedule(); },
    data,
    raw,
    setFilter(fn) { filter = fn; filterVersion += 1; schedule(); },
    calc(id, { inputs, fn }) { calcs.set(id, { inputs, fn, key: [], value: null }); },
    params: () => ({ ...params }),
    setParams(next) { navigate({ ...params, ...next }, false); },
    go(next) { navigate({ ...next }, true); },
  };

  function navigate(next, push) {
    params = next;
    for (const k of Object.keys(params)) if (params[k] == null || params[k] === '') delete params[k];
    const q = new URLSearchParams(params).toString();
    const url = `${location.pathname}${q ? `?${q}` : ''}`;
    if (push) { history.pushState(null, '', url); window.scrollTo(0, 0); } else history.replaceState(null, '', url + location.hash);
    schedule();
  }

  window.addEventListener('popstate', () => { params = Object.fromEntries(new URLSearchParams(location.search)); schedule(); });
  document.addEventListener('click', (e) => {
    const a = e.target.closest && e.target.closest('a[data-nav]');
    if (!a || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    window.dash.go(Object.fromEntries(new URL(a.href, location.href).searchParams));
  });

  // redraw on width changes (charts size themselves to their container) and scheme changes
  let lastWidth = document.documentElement.clientWidth;
  new ResizeObserver(() => {
    const w = document.documentElement.clientWidth;
    if (w !== lastWidth) { lastWidth = w; schedule(); }
  }).observe(document.documentElement);
  // the theme changed (the device's setting, or the theme button): re-read the colours, redraw
  document.addEventListener('dr-themechange', () => { window.dash.colors = readColors(); schedule(); });
})();
