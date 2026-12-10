// Data tab: download the full tables, bundles, model outputs and the dashboard's own data.
// The list comes from data/downloads.json, written by dashboard/export.py.

(function () {
  const size = (b) => (b >= 1e6 ? `${(b / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1e3))} KB`);
  const file = (href, text, bytes) => {
    const a = document.createElement('a'); a.href = href; a.setAttribute('download', '');
    a.textContent = text;
    if (bytes != null) { const s = document.createElement('span'); s.className = 'dr-muted'; s.textContent = ` ${size(bytes)}`; const w = document.createElement('span'); w.append(a, s); return w; }
    return a;
  };
  const rows = (kind) => {
    const d = dash.data('downloads');
    return d.status === 'ok' ? d.data.filter((r) => r.kind === kind) : [];
  };

  dash.draw('downloads-bundles', (el) => {
    drMessage(el, dash.data('downloads').status, 'The downloads');
    el.querySelectorAll('.dr-card').forEach((n) => n.remove());
    el.append(...rows('bundle').map((r) => {
      const card = document.createElement('div'); card.className = 'dr-card dr-download';
      const a = document.createElement('a'); a.href = r.file; a.setAttribute('download', ''); a.className = 'dr-download-link';
      a.textContent = r.name;
      const p = document.createElement('p'); p.className = 'dr-muted'; p.textContent = `${r.description} · ${size(r.bytes)}`;
      card.append(a, p); return card;
    }));
  });

  dash.draw('downloads-tables', (table) => {
    const st = dash.data('downloads').status;
    drMessage(table.parentElement, st, 'The table list');
    if (st !== 'ok') { table.replaceChildren(); return; }
    drTable(table, rows('table'), [
      { key: 'name', label: 'Table', cell: (r) => { const c = document.createElement('code'); c.textContent = r.name; return c; } },
      { key: 'csv_bytes', label: 'Download', nosort: true, cell: (r) => {
        const span = document.createElement('span'); span.className = 'dr-nowrap';
        span.append(file(r.csv, 'CSV', r.csv_bytes), document.createElement('br'), file(r.parquet, 'Parquet', r.parquet_bytes)); return span;
      } },
      { key: 'rows', label: 'Rows', num: true },
      { key: 'description', label: 'One row is', nosort: true },
      { key: 'columns', label: 'Columns', nosort: true, cell: (r) => {
        const d = document.createElement('details'); const s = document.createElement('summary');
        s.textContent = `${r.columns.split(', ').length} columns`; const p = document.createElement('p'); p.className = 'dr-muted';
        p.textContent = r.columns; d.append(s, p); return d;
      } },
    ], {});
  });

  dash.draw('downloads-models', (table) => {
    const st = dash.data('downloads').status;
    if (st !== 'ok') { table.replaceChildren(); return; }
    drTable(table, rows('model'), [
      { key: 'name', label: 'File', cell: (r) => file(r.file, r.name) },
      { key: 'description', label: 'Contents', nosort: true },
      { key: 'bytes', label: 'Size', num: true, cell: (r) => size(r.bytes) },
    ], {});
  });

  dash.draw('downloads-dashboard', (table) => {
    const st = dash.data('downloads').status;
    if (st !== 'ok') { table.replaceChildren(); return; }
    drTable(table, rows('dashboard'), [
      { key: 'name', label: 'Dataset', cell: (r) => file(r.file, `${r.name}.json`) },
      { key: 'rows', label: 'Rows', num: true },
      { key: 'bytes', label: 'Size', num: true, cell: (r) => size(r.bytes) },
    ], { sort: 'name', dir: 1 });
  });

  dash.draw('downloads-built', (el) => {
    const d = dash.data('downloads');
    el.textContent = d.status === 'ok' && d.meta ? String(d.meta.data_built).slice(0, 10) : '…';
  });
  dash.draw('cite-year', (el) => {
    const d = dash.data('downloads');
    el.textContent = d.status === 'ok' && d.meta ? String(d.meta.data_built).slice(0, 4) : '';
  });
})();
