// Spoilers: results of seasons still airing, or whose finale aired in the last two weeks,
// are hidden by default, everywhere on the page (counts, records, charts, careers, models'
// curves). A reader can show them all, or one season at a time; the choice is kept in this
// browser (localStorage), not in the URL, so a shared link never spoils anyone.
//
// Works as a filter on every dataset (dash.setFilter): rows with a season_id of a hidden
// season are dropped; rows listing seasons (lip sync ratings) lose those seasons. Careers
// and the headline counts are computed in common.js from the filtered rows.
// Loaded after runtime.js and before common.js.

(function () {
  const RECENT_DAYS = 14;
  const KEY = 'dr-spoilers';
  const DAY = 864e5;

  const load = () => {
    try { const v = JSON.parse(localStorage.getItem(KEY)); return { all: !!(v && v.all), seasons: (v && v.seasons) || [] }; }
    catch (e) { return { all: false, seasons: [] }; }
  };
  let choice = load();
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(choice)); } catch (e) { /* private mode */ } };

  // seasons whose results count as spoilers today (airing, or finale in the last RECENT_DAYS)
  const today = () => { const d = new Date(); return Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()); };
  const sensitive = (rows) => rows.filter((s) => s.airing ||
    (s.finale_date && today() - Date.parse(s.finale_date) >= 0 && today() - Date.parse(s.finale_date) < RECENT_DAYS * DAY));

  // seasons hidden right now: sensitive, and not shown by the reader (null until seasons load)
  window.drHidden = () => {
    const s = dash.raw('seasons');
    if (s.status !== 'ok') return null;
    if (choice.all) return new Set();
    return new Set(sensitive(s.data).map((r) => r.season_id).filter((id) => !choice.seasons.includes(id)));
  };
  window.drSensitive = () => { const s = dash.raw('seasons'); return s.status === 'ok' ? sensitive(s.data) : []; };

  const setChoice = (next) => { choice = next; save(); dash.setFilter(filter); };
  window.drSpoilers = {
    showAll: () => setChoice({ all: true, seasons: [] }),
    hideAll: () => setChoice({ all: false, seasons: [] }),
    show: (sid) => setChoice({ all: choice.all, seasons: [...new Set([...choice.seasons, sid])] }),
  };

  // never filtered: no seasons in them, or the full downloads (the Data tab says so)
  const UNFILTERED = new Set(['downloads']);
  function filter(id, rows) {
    if (UNFILTERED.has(id)) return rows;
    const hidden = drHidden();
    if (hidden == null) return id === 'seasons' ? rows : null;
    if (!hidden.size || !rows.length) return rows;
    const first = rows[0];
    if ('season_id' in first) return rows.filter((r) => !hidden.has(r.season_id));
    if (typeof first.seasons === 'string') {
      return rows.flatMap((r) => {
        const keep = r.seasons.split(' ').filter((s) => !hidden.has(s));
        return keep.length ? [{ ...r, seasons: keep.join(' ') }] : [];
      });
    }
    return rows;
  }
  dash.setFilter(filter);

  const button = (label, fn) => {
    const b = document.createElement('button'); b.type = 'button'; b.className = 'dr-linkbtn'; b.textContent = label; b.onclick = fn; return b;
  };
  const label = (s) => s.label;

  // ---------- the banner under the tabs
  dash.draw('spoiler-bar', (el) => {
    const all = drSensitive();
    const hidden = drHidden();
    if (!all.length || hidden == null) { el.replaceChildren(); return; }
    const shut = all.filter((s) => hidden.has(s.season_id));
    const open = all.filter((s) => !hidden.has(s.season_id));
    const p = document.createElement('p');
    if (shut.length) {
      p.append(`Spoiler-free: results of ${shut.map(label).join(', ')} (${shut.some((s) => s.airing) ? 'still airing' : 'just ended'}${shut.length > 1 && shut.some((s) => !s.airing) && shut.some((s) => s.airing) ? ' or just ended' : ''}) are left out of every page. `,
        button('Show them', drSpoilers.showAll));
    } else {
      p.append(`Showing results of ${open.map(label).join(', ')}, which ${open.length > 1 ? 'are' : 'is'} still airing or just ended. `,
        button('Hide them again', drSpoilers.hideAll));
    }
    el.replaceChildren(p);
  });

  // ---------- a gate over a page about a hidden season or a queen known only from one
  // data-scope="season": the chosen season; "queen": the chosen queen
  dash.draw('spoiler-gate', (el) => {
    const panel = el.closest('[data-panel]');
    const block = (on) => { if (panel) panel.toggleAttribute('data-blocked', on); };
    const hidden = drHidden();
    const p = dash.params();
    el.replaceChildren();
    if (!hidden || !hidden.size) { block(false); return; }
    const sBy = new Map(dash.raw('seasons').data.map((s) => [s.season_id, s]));
    let seasons = [], blocked = false, who = '';
    if (el.dataset.scope === 'season') {
      if (p.season && hidden.has(p.season)) { seasons = [p.season]; blocked = true; }
    } else if (el.dataset.scope === 'queen' && p.queen) {
      const cs = dash.raw('career_seasons');
      if (cs.status !== 'ok') { block(false); return; }
      const mine = cs.data.filter((r) => r.queen_id === p.queen && r.cast);
      seasons = mine.map((r) => r.season_id).filter((sid) => hidden.has(sid));
      blocked = mine.length > 0 && seasons.length === mine.length;
      who = mine.length ? mine[0].name : '';
    }
    block(blocked);
    if (!seasons.length) return;
    const card = document.createElement('div'); card.className = blocked ? 'dr-gate' : 'dr-gate dr-gate-small';
    const names = seasons.map((sid) => (sBy.get(sid) || { label: sid }).label);
    const t = document.createElement('p');
    const airing = seasons.some((sid) => sBy.get(sid) && sBy.get(sid).airing);
    const when = airing ? 'is still airing' : 'ended in the last two weeks';
    if (el.dataset.scope === 'season') t.textContent = `Spoiler alert: ${names[0]} ${when}, so its results are hidden.`;
    else if (blocked) t.textContent = `Spoiler alert: ${who} has only been on ${names.join(', ')}, which ${when}, so her results are hidden.`;
    else t.textContent = `${names.join(', ')} ${seasons.length > 1 ? 'are' : 'is'} hidden here (spoilers): ${who}'s record below leaves ${seasons.length > 1 ? 'them' : 'it'} out.`;
    const row = document.createElement('p'); row.className = 'dr-gate-actions';
    seasons.forEach((sid, i) => row.append(button(`Show ${names[i]}`, () => drSpoilers.show(sid)), ' · '));
    row.append(button('Show every season', drSpoilers.showAll));
    card.append(t, row);
    el.append(card);
  });
})();
