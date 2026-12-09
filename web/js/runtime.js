// A small runtime for the dashboard: loads the datasets in data/, and redraws every
// [data-draw] element when data arrives, the page width or colour scheme changes, or a
// parameter (the chosen season) changes. One function draws each element ("one writer").
//
//   dash.draw(name, fn)      fn(el) fills every element with data-draw="name"
//   dash.data(id)            {status: 'loading' | 'ok' | 'error', data: rows}; loads data/<id>.json
//   dash.calc(id, {inputs, fn})  a dataset computed from others: fn(...inputRows)
//   dash.params()            the page's parameters, kept in the URL (?season=us-16)
//   dash.setParams(obj)      change parameters and redraw
//   dash.colors              the categorical series colours, resolved for the current scheme

(function () {
  const loaded = new Map();   // id -> {status, data}
  const calcs = new Map();    // id -> {inputs, fn, key, value}
  const draws = [];           // [name, fn]
  let params = Object.fromEntries(new URLSearchParams(location.search));
  let queued = false;

  function readColors() {
    const s = getComputedStyle(document.documentElement);
    return Array.from({ length: 8 }, (_, i) => s.getPropertyValue(`--series-${i + 1}`).trim());
  }

  function schedule() {
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => { queued = false; run(); });
  }

  function run() {
    for (const [name, fn] of draws) {
      document.querySelectorAll(`[data-draw="${CSS.escape(name)}"]`).forEach((el) => {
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
    return loaded.get(id) || load(id);
  }

  window.dash = {
    colors: readColors(),
    draw(name, fn) { draws.push([name, fn]); schedule(); },
    data,
    calc(id, { inputs, fn }) { calcs.set(id, { inputs, fn, key: [], value: null }); },
    params: () => ({ ...params }),
    setParams(next) {
      params = { ...params, ...next };
      for (const k of Object.keys(params)) if (params[k] == null || params[k] === '') delete params[k];
      const q = new URLSearchParams(params).toString();
      history.replaceState(null, '', `${location.pathname}${q ? `?${q}` : ''}${location.hash}`);
      schedule();
    },
  };

  // redraw on width changes (charts size themselves to their container) and scheme changes
  let lastWidth = document.documentElement.clientWidth;
  new ResizeObserver(() => {
    const w = document.documentElement.clientWidth;
    if (w !== lastWidth) { lastWidth = w; schedule(); }
  }).observe(document.documentElement);
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => { window.dash.colors = readColors(); schedule(); });
})();
