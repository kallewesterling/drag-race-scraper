// "Ask" engine: find the queens a sentence describes, without AI. "Who won 4 challenges and
// lip synced to Britney Spears?" is read by fixed rules, not a model: the text is normalised,
// names the data knows (queens, songs, artists, seasons, franchises) are found in it, and
// phrase patterns around them become conditions. What no rule recognises is reported back,
// never guessed. The same sentence always gives the same answer.
//
//   const idx = drAsk.index({ careers, records, lipsyncs, seasons })   // the page's datasets
//   const q = drAsk.parse('won 4 challenges and never in the bottom', idx)
//     -> { conds: [{id, kind, text, ...}], unknown: ['…'], names: [queen rows, when no condition] }
//   drAsk.run(q.conds, idx, { off: Set of cond ids to ignore })
//     -> [{ queen, recs (her seasons in scope), hits (lip syncs that matched) }]
//
// Counts ("won 4 challenges") are summed over the seasons in scope: every season, or the
// seasons and franchises the sentence names. A plain number means exactly that many.

(function (root) {
  // ---------- text
  const NUM = { zero: 0, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10,
    eleven: 11, twelve: 12, thirteen: 13, fourteen: 14, fifteen: 15, sixteen: 16, seventeen: 17, eighteen: 18, nineteen: 19, twenty: 20 };
  const ORD = { first: 1, second: 2, third: 3, fourth: 4, fifth: 5, sixth: 6, seventh: 7, eighth: 8, ninth: 9, tenth: 10,
    eleventh: 11, twelfth: 12, thirteenth: 13, fourteenth: 14, fifteenth: 15, sixteenth: 16 };
  const sfx = (n) => (n % 100 >= 11 && n % 100 <= 13 ? 'th' : ['th', 'st', 'nd', 'rd'][n % 10] || 'th');

  function norm(s) {
    let t = String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/(\d+)\s*\+/g, '$1 or more ')
      .replace(/[’'`]/g, '').replace(/&/g, ' and ').replace(/[^a-z0-9§]+/g, ' ');
    t = ` ${t} `
      .replace(/ lip ?syncs? /g, ' lipsync ').replace(/ lip ?sync(ed|ing|s)? /g, (m, e) => ` lipsync${e || ''} `)
      .replace(/ lipsynced /g, ' lipsynced ').replace(/ runners? up /g, ' runnerup ')
      .replace(/ (\d+)(st|nd|rd|th) /g, (m, n) => ` ${+n}${sfx(+n)} `)
      .replace(/ once /g, ' 1 times ').replace(/ twice /g, ' 2 times ').replace(/ thrice /g, ' 3 times ')
      .replace(/\b[a-z]+\b/g, (w) => (w in NUM ? `${NUM[w]}` : w in ORD ? `${ORD[w]}${sfx(ORD[w])}` : w));
    return t.replace(/\s+/g, ' ').trim();
  }

  // words a sentence is made of, and that are never the name of a thing on their own
  const STOP = new Set(('who which what whom queen queens the a an and or but did does do has have had was were is are be been being ' +
    'that also both she her he his they their them it its on in of at to from for by as ever any all some time times ' +
    'season seasons drag race show competed competing appeared contestant contestants girl girls one ones there then than ' +
    'when where while with this these those not been so just got get made make making only find show me list tell ' +
    'someone somebody anyone person people please i we you is s').split(' '));
  const GLUE = new Set(('us tell show give know wondering wonder remember looking look trying try think named called every ever ' +
    'anybody went go gone later then eventually afterwards history alltime time ago can could would you guys hey hi ok okay').split(' '));
  const COMMON = new Set(('if try hot toy wow sos diva nada loca exes xl tba mio up go come get love baby girl boy man woman night day ' +
    'time life dance music party fire wind earth heart star stars gold money run free stop move work hello sorry believe ' +
    'happy again more best better good bad crazy wild young old new real true high low safe bottom top won win lost lose out ' +
    'home first last next back down over under around about never always only alone together tonight forever').split(' '));

  // ---------- franchises: short names and the words people use for them
  const SHORT = (n) => n.replace(/^RuPaul's /, '').replace(/^Canada's Drag Race: /, '').replace(/^Canada's Drag Race/, 'Canada')
    .replace(/^Drag Race: /, '').replace(/^Drag Race (Philippines|México): /, '').replace(/^Drag Race /, '')
    .replace(/ vs\. the World$/i, ' vs the World').replace(/^Drag Race$/, 'US');
  const ALIAS = {
    us: ['us', 'american', 'rpdr', 'rupauls drag race', 'drag race us', 'us drag race'],
    'us-as': ['all stars', 'as', 'us all stars', 'all stars us', 'rupauls drag race all stars'],
    uk: ['uk', 'british', 'drag race uk', 'rupauls drag race uk'],
    'uk-vtw': ['uk vs the world', 'uk vs world', 'uk versus the world', 'vs the world', 'versus the world'],
    du: ['down under', 'drag race down under', 'australia', 'australian', 'new zealand'],
    'du-vtw': ['down under vs the world', 'down under versus the world'],
    ca: ['canada', 'canadian', 'canadas drag race', 'cdr'],
    'ca-as': ['canada all stars', 'canadian all stars', 'canadas drag race all stars'],
    'ca-vtw': ['canada vs the world', 'canada versus the world', 'cvtw'],
    'global-as': ['global all stars', 'global'],
    es: ['espana', 'spain', 'spanish', 'drag race espana'], 'es-as': ['espana all stars', 'spain all stars', 'spanish all stars'],
    fr: ['france', 'french', 'drag race france'], 'fr-as': ['france all stars', 'french all stars'],
    it: ['italia', 'italy', 'italian'], nl: ['holland', 'netherlands', 'dutch'], th: ['thailand', 'thai'],
    ph: ['philippines', 'filipino', 'filipina'], 'ph-sr': ['slaysian royale', 'slaysian'],
    mx: ['mexico', 'mexican'], 'mx-lr': ['latina royale'], br: ['brasil', 'brazil', 'brazilian'],
    be: ['belgique', 'belgium', 'belgian'], de: ['germany', 'german'], se: ['sverige', 'sweden', 'swedish'],
    cl: ['the switch', 'switch', 'chile', 'chilean'],
  };

  // ---------- the index: per queen her seasons and lip syncs; every name the parser can find
  function index({ careers, records, lipsyncs, seasons }) {
    const num = (v) => (v == null || v === '' || v === 'None' ? null : +v);
    const bool = (v) => v === true || v === 'True' || v === 'true';
    const S = new Map(seasons.map((s) => [s.season_id, { ...s, number: num(s.number), year: num(s.year) }]));
    const maxRank = new Map();
    const Q = new Map(careers.map((c) => [c.queen_id, { id: c.queen_id, name: c.name, recs: [], ls: [] }]));
    for (const r of records) {
      const q = Q.get(r.queen_id); const s = S.get(r.season_id);
      if (!q || !s) continue;
      const rec = { season_id: r.season_id, franchise_id: s.franchise_id, year: s.year, date: Date.parse(s.finale_date || s.premiere_date) || null, rank: num(r.final_rank),
        winner: bool(r.is_winner), age: num(r.age), wins: num(r.wins) || 0, highs: num(r.highs) || 0, lows: num(r.lows) || 0,
        bottoms: num(r.bottoms) || 0, ls_won: num(r.ls_won) || 0, ls_lost: num(r.ls_lost) || 0, mc: bool(r.miss_congeniality) };
      q.recs.push(rec);
      if (rec.rank != null) maxRank.set(r.season_id, Math.max(maxRank.get(r.season_id) || 0, rec.rank));
    }
    const songs = new Map(); const artists = new Map();
    for (const l of lipsyncs) {
      const song = (l.song || '').trim(); const artist = (l.artist || '').trim();
      const parts = artist ? [artist, ...artist.split(/\s*(?:,|&| and | ft\.? | feat\.? | featuring | x | with | vs\.? )\s*/i)] : [];
      for (const p of l.queens || []) {
        const q = Q.get(p.queen_id);
        if (!q) continue;
        q.ls.push({ lipsync_id: l.lipsync_id, season_id: l.season_id, episode: +l.episode, song, artist,
          songKey: norm(song), artistKeys: new Set(parts.map(norm).filter(Boolean)),
          result: /won/.test(p.result || '') ? 'won' : /lost/.test(p.result || '') ? 'lost' : null,
          eliminated: !!p.eliminated,
          opp: (l.queens || []).filter((o) => o.queen_id !== p.queen_id).map((o) => ({ id: o.queen_id, eliminated: !!o.eliminated })) });
      }
      if (song) songs.set(norm(song), song);
      for (const a of parts) if (a.trim()) artists.set(norm(a), a.trim());
    }
    // the names, longest first: [alias, {type, key, label}]
    const ents = [];
    const add = (alias, e) => { const a = norm(alias); if (a && !a.split(' ').every((w) => STOP.has(w))) ents.push([a, e]); };
    for (const q of Q.values()) add(q.name, { type: 'queen', key: [q.id], label: q.name });
    for (const [k, v] of songs) add(v, { type: 'song', key: k, label: v });
    for (const [k, v] of artists) add(v, { type: 'artist', key: k, label: v });
    // an artist's first name alone ("Britney"), when no other artist shares it
    const first = new Map();   // first word -> the two-word names it starts ("whitney" -> {"whitney houston"})
    for (const k of artists.keys()) { const w = k.split(' '); if (w.length > 1 && w[0].length >= 5) (first.get(w[0]) || first.set(w[0], new Set()).get(w[0])).add(w.slice(0, 2).join(' ')); }
    for (const [w, two] of first) {
      const k = [...two][0];
      if (two.size === 1 && artists.has(k) && !COMMON.has(w)) add(w, { type: 'artist', key: k, label: artists.get(k) });
    }
    // a distinctive word of a queen's name alone ("Vanjie", "Bianca"), when no other queen has it
    // ... or shared by a few ("Alyssa": Alyssa Edwards or Alyssa Hunter), counted only where the
    // sentence makes it a queen ("against Alyssa", "beat Alyssa")
    const qword = new Map();
    for (const q of Q.values()) norm(q.name).split(' ').forEach((w, i, ws) => { if ((w.length >= 5 || (i === 0 && ws.length > 1 && w.length >= 3)) && !(qword.get(w) || []).includes(q)) (qword.get(w) || qword.set(w, []).get(w)).push(q); });
    for (const [w, qs] of qword) {
      if (COMMON.has(w) || STOP.has(w) || GLUE.has(w) || w in NUM || artists.has(w) || songs.has(w) || qs.length > 4) continue;
      if (w.length < 5 && qs.length > 1) continue;
      if (qs.length === 1) add(w, { type: 'queen', key: [qs[0].id], label: qs[0].name });
      else add(w, { type: 'queen', key: qs.map((q) => q.id), label: qs.map((q) => q.name).join(' or '), multi: true });
    }
    const fr = new Map();
    for (const s of S.values()) {
      if (!fr.has(s.franchise_id)) fr.set(s.franchise_id, { name: s.franchise, seasons: [] });
      fr.get(s.franchise_id).seasons.push(s.season_id);
    }
    for (const [fid, f] of fr) {
      const names = [...new Set([f.name, SHORT(f.name), `drag race ${SHORT(f.name)}`, ...(ALIAS[fid] || [])].map(norm))];
      const label = SHORT(f.name);
      for (const n of names) add(n, { type: 'franchise', key: fid, label, seasons: f.seasons });
      for (const sid of f.seasons) {
        const s = S.get(sid); if (s.number == null) continue;
        const tag = `${label} ${s.number}`;
        for (const n of names) {
          for (const a of [`${n} ${s.number}`, `${n} season ${s.number}`, `season ${s.number} of ${n}`, `${n} s${s.number}`])
            add(a, { type: 'season', key: sid, label: tag, seasons: [sid] });
          if (!n.includes(' ') && n.length <= 3) add(`${n}${s.number}`, { type: 'season', key: sid, label: tag, seasons: [sid] });
        }
        if (fid === 'us') add(`season ${s.number}`, { type: 'season', key: sid, label: tag, seasons: [sid] });
      }
    }
    ents.sort((a, b) => b[0].length - a[0].length);
    const names = [...Q.values()].map((q) => [norm(q.name), q]);
    return { Q, S, maxRank, ents, names };
  }

  // ---------- parse
  // a superlative's chip, most first: [highest, lowest]
  const SORT = {
    wins: ['the most challenge wins', 'the fewest challenge wins'], ls_won: ['the most lip syncs won', 'the fewest lip syncs won'],
    ls_lost: ['the most lip syncs lost', 'the fewest lip syncs lost'], ls: ['the most lip syncs', 'the fewest lip syncs'],
    bottoms: ['the most times in the bottom', 'the fewest times in the bottom'], highs: ['the most highs', 'the fewest highs'],
    lows: ['the most lows', 'the fewest lows'], seasons: ['the most seasons', 'the fewest seasons'],
    franchises: ['the most franchises', 'the fewest franchises'], titles: ['the most titles', 'the fewest titles'],
    age: ['the oldest', 'the youngest'], date: ['the most recent', 'the first'],
  };
  const CMP = '(at least|more than|over|fewer than|less than|under|at most|no more than|exactly|only|just)';
  const OR = '(or more|or fewer|or less|or over|or under)';
  const op = (pre, post) => {
    if (post === 'or more' || post === 'or over' || pre === 'at least') return '>=';
    if (post === 'or fewer' || post === 'or less' || post === 'or under' || pre === 'at most' || pre === 'no more than') return '<=';
    if (pre === 'more than' || pre === 'over') return '>';
    if (pre === 'fewer than' || pre === 'less than' || pre === 'under') return '<';
    return '=';
  };
  const OPTXT = { '=': 'exactly', '>=': 'at least', '<=': 'at most', '>': 'more than', '<': 'fewer than' };
  const cmp = (a, o, n) => (o === '=' ? a === n : o === '>=' ? a >= n : o === '<=' ? a <= n : o === '>' ? a > n : a < n);
  const plural = (n, w, ws) => `${n} ${n === 1 ? w : ws || `${w}s`}`;
  const countText = (o, n, w, ws) => (n === 0 && (o === '=' || o === '<=' || o === '<') ? `no ${ws || `${w}s`}` : `${OPTXT[o]} ${plural(n, w, ws)}`);

  // a weak name (a short or everyday word: the songs "Hot", "Try", "If") only counts right after lip sync words
  const isWeak = (alias) => alias.length < 4 || (!alias.includes(' ') && (alias.length < 6 || COMMON.has(alias)));
  const QUEEN_CONTEXT = / (against|vs|versus|beat|beating|defeated|to|by|with|sent|eliminated|alongside|as|and|or|did|does|has|had|was|is|about|for) $/;
  const LS_CONTEXT = /(lipsync|lipsynced|lipsyncing|lipsyncs) (to|with)( the song)? $|(song|track) $|(won|lost)( a lipsync)? (to|with) $/;

  // one queen or several ("against Alyssa Edwards and Coco Montrese"): token numbers
  const QL = '§(\\d+)((?: (?:and|or) §\\d+)*)';
  const KIND = '(?:a |an |the |another |someone who was a |a queen who was a )?(?:future |former |past |eventual |previous )?(winner|champion|runnerup|(?:someone|a queen) who won(?: (?:her|their|a) season)?)';

  // ---------- names misspelt: "jinx monsoon", "bianca del ri"
  // Only words nothing else understood are tried, against queens' names: a name one or two
  // letters off (by length), or the start of just one queen's full name. The answer says
  // what it read them as.
  function lev(a, b, max) {
    if (Math.abs(a.length - b.length) > max) return max + 1;
    let prev = Array.from({ length: b.length + 1 }, (_, j) => j);
    for (let i = 1; i <= a.length; i++) {
      const cur = [i]; let low = i;
      for (let j = 1; j <= b.length; j++) {
        cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
        low = Math.min(low, cur[j]);
      }
      if (low > max) return max + 1;
      prev = cur;
    }
    return prev[b.length];
  }
  function guessName(words, unknown, idx) {
    let best = null;
    for (let k = Math.min(4, words.length); k >= 1; k--) {
      for (let i = 0; i + k <= words.length; i++) {
        const span = words.slice(i, i + k);
        if (!span.some((w) => unknown.has(w)) || span.every((w) => STOP.has(w) || GLUE.has(w))) continue;
        if (STOP.has(span[0]) || STOP.has(span[k - 1])) continue;
        const w = span.join(' ');
        if (w.length < 4) continue;
        const max = w.length >= 9 ? 2 : w.length >= 5 ? 1 : 0;
        const hits = [];
        for (const [name, q] of idx.names) {
          if (name.split(' ').length === k) { const d = lev(w, name, max); if (d <= max) hits.push([d, q, name]); }
          if (k > 1 && w.length >= 6 && name.startsWith(w) && name !== w) hits.push([max + 0.5, q, name]);
        }
        if (!hits.length) continue;
        hits.sort((a, b) => a[0] - b[0]);
        const top = hits.filter((h) => h[0] === hits[0][0]);
        if (new Set(top.map((h) => h[1].id)).size !== 1) continue;
        if (!best || k > best.k) best = { k, from: w, to: top[0][2], queen: top[0][1] };
      }
      if (best) return best;
    }
    return null;
  }

  function parse(text, idx) {
    let p = parseOnce(text, idx);
    const fixed = [];
    let t = ` ${norm(text)} `;
    for (let n = 0; n < 3 && p.unknown.length; n++) {
      const g = guessName(t.trim().split(' '), new Set(p.unknown.join(' ').split(' ')), idx);
      if (!g) break;
      t = t.replace(` ${g.from} `, ` ${g.to} `);
      fixed.push({ from: g.from, to: g.queen.name });
      p = parseOnce(t, idx);
    }
    p.fixed = fixed;
    return p;
  }

  function parseOnce(text, idx) {
    let t = ` ${norm(text)} `;
    const found = [];
    // 1. names: longest first, whole words, no overlaps; a token §i takes the name's place
    for (const [alias, e] of idx.ents) {
      let from = 0;
      for (;;) {
        const at = t.indexOf(` ${alias} `, from);
        if (at < 0) break;
        from = at + 1;
        const before = t.slice(0, at + 1);
        if (e.multi && !QUEEN_CONTEXT.test(before)) continue;
        // a short name alone: a queen's ("Jinkx") where the sentence makes it a queen, a song's or an
        // artist's ("Toxic") where it makes it a song
        if (isWeak(alias) && !e.seasons && !(e.type === 'queen' ? QUEEN_CONTEXT.test(before) || t.trim() === alias : LS_CONTEXT.test(before.replace(/§\d+/g, 'x')))) continue;
        // a short franchise name ("us", "uk") after a word that places it: "on US", "won UK 3"
        if (e.type === 'franchise' && alias.length < 4 && !/ (on|in|of|from|won|the|for|than|and|or) $/.test(t.slice(0, at + 1))) continue;
        const i = found.length;
        found.push({ ...e, alias });
        t = `${t.slice(0, at)} §${i} ${t.slice(at + alias.length + 2)}`;
        from = at + 1;
      }
    }
    // a name found more than once (a queen who is also an artist): one token per span, with all readings
    const conds = []; const used = new Set();
    let nid = 0;
    const cond = (c) => { c.id = `c${nid++}`; conds.push(c); return c; };
    const ent = (i) => found[+i];
    const scopeOf = (e) => e.seasons || null;
    let sort = null; let howMany = false; let about = null;
    // a superlative: "the most challenge wins", "the youngest" (rank the queens found by it)
    const most = (f, dir) => { if (!sort) sort = { f, dir, text: SORT[f][dir < 0 ? 0 : 1] }; };
    // a question about one queen: "how many challenges did Jinkx win?"
    const fact = (m, ask) => { const e = ent(m); if (e.type !== 'queen' || e.key.length !== 1) return false; used.add(+m); about = { id: e.key[0], ask }; };

    const rules = [
      // ---- questions about one queen: "how many challenges did Jinkx win", "where did Bob place"
      [/ how many (?:main |maxi )?(?:challenges?|challenge wins|times) (?:did|has|had) §(\d+) (?:win|won|get|got)(?: in total| overall)? /, (m) => fact(m[1], 'wins')],
      [/ how many (?:lipsyncs?|lipsync wins) (?:did|has|had) §(\d+) (win|won|lose|lost|do|done|have|had|been in)? /, (m) => fact(m[1], m[2] && /^w/.test(m[2]) ? 'ls_won' : m[2] && /^lo/.test(m[2]) ? 'ls_lost' : 'ls')],
      [/ how many times (?:did|has|had|was) §(\d+) (?:lipsync|lipsynced|have to lipsync|had to lipsync|lipsync for (?:her|their|his) life)? /, (m) => fact(m[1], 'ls')],
      [/ how many times (?:was|has|did|had) §(\d+) (?:been |land |landed |end up |ended up )?(?:in )?(?:the )?bottom(?: 2)? /, (m) => fact(m[1], 'bottoms')],
      [/ how many (?:seasons|times) (?:was|has|did|had|is) §(\d+) (?:been )?(?:on|in|compete|competed|appear|appeared)? /, (m) => fact(m[1], 'seasons')],
      [/ (?:where|how) did §(\d+) (?:place|finish|rank|do|end up|come) /, (m) => fact(m[1], 'place')],
      [/ what (?:place|placement|rank) did §(\d+) (?:get|come|finish|have)? /, (m) => fact(m[1], 'place')],
      [/ (?:what|which) seasons? (?:was|is|did|has) §(\d+) (?:been )?(?:on|in|compete|competed|appear|appeared)? /, (m) => fact(m[1], 'place')],
      [/ (?:when|what year) (?:was|did) §(\d+) (?:on|compete|competed|on drag race)? /, (m) => fact(m[1], 'place')],
      [/ how old (?:was|is) §(\d+)(?: when (?:she|they|he) competed)? /, (m) => fact(m[1], 'age')],
      [/ (?:did|has) §(\d+) (?:ever )?(?:win|won) (?:a |any )?lipsyncs? /, (m) => fact(m[1], 'ls_won')],
      [/ (?:did|has) §(\d+) (?:ever )?(?:win|won)(?: (?:her|their|the|a) (?:season|crown|title|show))? /, (m) => fact(m[1], 'place')],
      // ---- "how many queens …": the answer leads with the number
      [/ how many (?:queens?|girls|people|contestants|of them)? /, () => { howMany = true; }],
      // ---- superlatives: the queens found, ranked
      [/ (?:who |which queens? )?(?:won |has won |had |has |got |with )?(?:the )?(most|fewest|least|highest number of|lowest number of|biggest number of) (?:main |maxi )?(?:challenge wins?|challenges?|wins)(?: won)? /, (m) => most('wins', /most|highest|biggest/.test(m[1]) ? -1 : 1)],
      [/ (?:(?:who |which queens? )?won (?:the )?(most|fewest|least) lipsyncs?|(?:the )?(most|fewest|least) lipsyncs? (?:won|wins)|(?:the )?(most|fewest|least) lipsync wins) /, (m) => most('ls_won', (m[1] || m[2] || m[3]) === 'most' ? -1 : 1)],
      [/ (?:lost (?:the )?(most|fewest|least) lipsyncs?|(?:the )?(most|fewest|least) lipsyncs? lost) /, (m) => most('ls_lost', (m[1] || m[2]) === 'most' ? -1 : 1)],
      [/ (?:(?:had to )?lipsynced (?:the )?(most|fewest|least)(?: times| often)?|(?:the )?(most|fewest|least) lipsyncs) /, (m) => most('ls', (m[1] || m[2]) === 'most' ? -1 : 1)],
      [/ (?:(?:was |been |landed |placed )?(?:in )?(?:the )?bottom(?: 2)? (?:the )?(most|fewest|least)(?: times| often)?|(?:the )?(most|fewest|least) (?:times in the bottom|bottoms|bottom placements)) /, (m) => most('bottoms', (m[1] || m[2]) === 'most' ? -1 : 1)],
      [/ (?:the )?(most|fewest|least) (highs|lows) /, (m) => most(m[2], m[1] === 'most' ? -1 : 1)],
      [/ (?:(?:on|in|competed in|competed on|been on|did|appeared in|appeared on) )?(?:the )?(most|fewest) (?:seasons|appearances|times) /, (m) => most('seasons', m[1] === 'most' ? -1 : 1)],
      [/ (?:(?:on|in|competed in|been in) )?(?:the )?(most|fewest) (?:franchises|countries|versions) /, (m) => most('franchises', m[1] === 'most' ? -1 : 1)],
      [/ (?:who |which queens? )?won (?:the )?most (?:seasons|titles|crowns|times) /, () => most('titles', -1)],
      [/ (?:who |which queens? )?(?:won|has won) (?:the )?(most|fewest|least)(?: times| often)? /, (m) => most('wins', m[1] === 'most' ? -1 : 1)],
      [/ (?:the )?(youngest|oldest) /, (m) => most('age', m[1] === 'youngest' ? 1 : -1)],
      [/ (?:the )?(?:very )?(1st|earliest|original)(?= (?:winner|queen|champion|ever|season|crowned))/, () => most('date', 1)],
      [/ (?:the )?(most recent|latest|newest|last|current|reigning)(?= (?:winner|queen|champion|crowned))/, () => most('date', -1)],
      // ---- a kind of lip sync opponent ("against a winner", "beat the winner of UK 1"): before the
      // placements below, which would take "winner of UK 1"
      [new RegExp(` (?:(won|lost) (?:a |an |any |the |one )?(?:lipsyncs? )?(?:against|vs|versus|to)|(beat|defeated|beating)|(?:lipsynced|lipsync|lipsyncing) (?:against|vs|versus|with)|against|vs|versus) ${KIND}(?: (?:of|from) §(\\d+))? `), (m) => {
        const rank = m[3] === 'runnerup' ? 2 : 1; const result = m[2] ? 'won' : m[1] || null;
        // "the winner of UK 1": her rank in those seasons only
        const e = m[4] != null ? ent(m[4]) : null; const where = e && e.seasons ? e.seasons : null;
        if (e && !where) return false;
        const who = (rank === 1 ? (where ? 'the winner' : 'a queen who won a season') : 'a runner-up') + (where ? ` of ${e.label}` : '');
        cond({ kind: 'ls', oppRank: rank, oppIn: where, result, text: result === 'won' ? `beat ${who} in a lip sync` : result === 'lost' ? `lost a lip sync to ${who}` : `lip synced against ${who}` });
      }],
      // ---- not: "never won her season", "didn't make the top 3", "wasn't Miss Congeniality"
      [/ (?:never|didnt|did not|has not|hasnt|have not|havent|not|without) (?:win|won|winning) (?:the |her |their |his |a )?(?:season|crown|title|competition|show|whole thing|it all|drag race) /, () => cond({ kind: 'rank', o: '=', n: 1, neg: true, text: 'did not win her season' })],
      [/ (?:never|didnt|did not|not) (?:win|won|winning) §(\d+) /, (m) => {
        const e = ent(m[1]); if (!e.seasons) return false;
        used.add(+m[1]); cond({ kind: 'rank', o: '=', n: 1, neg: true, scope: e.seasons, text: `competed on ${e.label} but did not win` });
      }],
      [/ (?:was )?(?:not|never|wasnt|was not) (?:a |the )?(?:winner|champion)s? /, () => cond({ kind: 'rank', o: '=', n: 1, neg: true, text: 'did not win her season' })],
      [/ (?:never|didnt|did not|not) (?:make|made|making) (?:it )?(?:to |into )?(?:the )?top (\d+) /, (m) => cond({ kind: 'rank', o: '<=', n: +m[1], neg: true, text: `did not make the top ${m[1]}` })],
      [/ (?:never|wasnt|was not|not) (?:named |crowned |won )?miss (?:congeniality|c) /, () => cond({ kind: 'mc', neg: true, text: 'was not Miss Congeniality' })],
      [/ (?:never|didnt|did not|not) (?:came|come|coming) back /, () => cond({ kind: 'career', f: 'seasons', o: '=', n: 1, text: 'competed only once' })],
      [/ (?:only )?(?:competed|appeared|was on) (?:only )?(?:1 times|1 season) /, () => cond({ kind: 'career', f: 'seasons', o: '=', n: 1, text: 'competed only once' })],
      // ---- titles: "won twice", "won 2 seasons", "a double winner"
      [new RegExp(` won (?:${CMP} )?(\\d+)(?: ${OR})? (?:seasons|titles|crowns|times)(?: ${OR})? `), (m) => count(m, 'titles', 'title')],
      [/ (?:double|2 time|two time|multiple|repeat) (?:winners?|champions?) /, () => cond({ kind: 'count', f: 'titles', o: '>=', n: 2, text: 'at least 2 titles' })],
      [/ won (?:multiple|several|more than 1) (?:seasons|titles|crowns|times) /, () => cond({ kind: 'count', f: 'titles', o: '>=', n: 2, text: 'at least 2 titles' })],
      [new RegExp(` (?:placed |finished |came |came in |was )?(\\d+)(?:st|nd|rd|th)(?: place)? (?:${CMP} )?(\\d+)(?: ${OR})? times(?: ${OR})? `), (m) => count([m[0], m[2], m[3], m[4], m[5]], `rank${m[1]}`, `time in ${m[1]}${sfx(+m[1])} place`, `times in ${m[1]}${sfx(+m[1])} place`)],
      [new RegExp(` (?:was )?runnerup (?:${CMP} )?(\\d+)(?: ${OR})? times(?: ${OR})? `), (m) => count(m, 'rank2', 'time as runner-up', 'times as runner-up')],
      // ---- the other way round: "who did Alyssa lip sync against", "who did Bob send home"
      [new RegExp(` (?:who )?did ${QL} (?:lipsync|lipsynced|go up|went up)(?: (?:against|with|vs|versus))? `), (m) => lsQueen(m[1], m[2], null)],
      [new RegExp(` (?:who )?did ${QL} (?:beat|defeat|outlipsync)(?: in (?:a|the) lipsync)? `), (m) => lsQueen(m[1], m[2], 'lost')],
      [new RegExp(` (?:who )?did ${QL} (?:send|eliminate)(?: home)? `), (m) => lsQueen(m[1], m[2], 'lost', false, undefined, undefined, true)],
      [new RegExp(` (?:who )?(?:was |were |got )?(?:sent home|eliminated) by ${QL}(?: in (?:a|the) lipsync)? `), (m) => lsQueen(m[1], m[2], 'lost', false, undefined, undefined, true)],
      // ---- placements bound to a named season or franchise: "won UK 2", "runner-up on All Stars 7"
      [/ (?:won|winner of|winning|crowned (?:on|in)?|crowned winner of|took the crown (?:on|in)?) §(\d+) /, (m) => {
        const e = ent(m[1]); if (!e.seasons) return false;
        used.add(+m[1]); cond({ kind: 'rank', o: '=', n: 1, scope: e.seasons, text: `won ${e.label}` });
      }],
      // ---- lip syncs against a queen
      [new RegExp(` (won|lost) (?:${CMP} )?(\\d+)(?: ${OR})? lipsyncs? (?:against|vs|versus|to) ${QL} `), (m) => lsQueen(m[5], m[6], m[1], false, op(m[2], m[4]), +m[3])],
      [new RegExp(` (?:beat|defeated|beating|won (?:a |an |any |the |one )?(?:lipsyncs? )?(?:against|vs|versus)|outlipsynced) ${QL}(?: in (?:a|the) lipsync)? `), (m) => lsQueen(m[1], m[2], 'won')],
      [new RegExp(` (?:lost (?:a |an |any |the |one )?(?:lipsyncs? )?(?:to|against|vs|versus)|was sent home by|sent home by|was eliminated by|eliminated by|got sent home by) ${QL}(?: in (?:a|the) lipsync)? `), (m) => lsQueen(m[1], m[2], 'lost')],
      [new RegExp(` (?:sent|eliminated) ${QL}(?: home)?(?: in (?:a|the) lipsync)? `), (m) => lsQueen(m[1], m[2], 'won', true)],
      [new RegExp(` (?:lipsynced|lipsync|lipsyncing)(?: (?:\\d+ times|for (?:her|their|his) life))? (?:against|vs|versus|with) ${QL}(?: and (won|lost))? `), (m) => lsQueen(m[1], m[2], m[3] || null)],
      [new RegExp(` (?:against|vs|versus) ${QL}(?: and (won|lost))? `), (m) => lsQueen(m[1], m[2], m[3] || null)],
      [/ (?:competed (?:with|alongside)|was on a season with|on a season with|in a season with|same season as|alongside|with) §(\d+) /, (m) => {
        const e = ent(m[1]); if (e.type !== 'queen') return false;
        used.add(+m[1]); cond({ kind: 'with', q: e.key, text: `was on a season with ${e.label}` });
      }],
      // ---- lip syncs to a song or artist, won or lost
      [/ (?:won|won a lipsync) (?:to|with) §(\d+) /, (m) => lsSong(m, 'won')],
      [/ lost (?:a lipsync )?(?:to|with) §(\d+) /, (m) => lsSong(m, 'lost')],
      [/ (?:lipsynced|lipsync|lipsyncing|performed|danced) (?:to|with)?(?: the song)? §(\d+)(?: and (won|lost))?/, (m) => lsSong(m, m[2] || null)],
      // ---- counts
      [new RegExp(` (?:won|win|wins|winning|with) (?:${CMP} )?(\\d+)(?: ${OR})? (?:main |maxi )?(?:challenges?|challenge wins?)(?: wins?)?(?: ${OR})? `), (m) => count(m, 'wins', 'challenge win')],
      [new RegExp(` (?:${CMP} )?(\\d+)(?: ${OR})? (?:main |maxi )?challenge wins?(?: ${OR})? `), (m) => count(m, 'wins', 'challenge win')],
      [/ (?:never|didnt|did not|without|no) (?:won |win |winning |wins )?(?:a |an |any |the |one )?(?:main |maxi )?challenges?(?: wins?)? /, () => count0('wins', 'challenge win')],
      [/ won (?:a|any|at least 1) (?:main |maxi )?challenge /, () => count1('wins', 'challenge win')],
      [new RegExp(` (?:was |been |landed |placed |ended up )?(?:in )?(?:the )?bottom(?: 2)? (?:${CMP} )?(\\d+)(?: ${OR})? times?(?: ${OR})? `), (m) => count(m, 'bottoms', 'time in the bottom', 'times in the bottom')],
      [new RegExp(` (?:${CMP} )?(\\d+)(?: ${OR})? times? in the bottom(?: 2)?(?: ${OR})? `), (m) => count(m, 'bottoms', 'time in the bottom', 'times in the bottom')],
      [new RegExp(` bottomed (?:out )?(?:${CMP} )?(\\d+)(?: ${OR})? times?(?: ${OR})? `), (m) => count(m, 'bottoms', 'time in the bottom', 'times in the bottom')],
      [/ (?:never|not once|didnt|did not) (?:been |was |landed |placed |land |place |end up |ended up )?(?:in )?(?:the )?bottom(?: 2)? /, () => count0('bottoms', 'time in the bottom', 'times in the bottom')],
      [/ (?:was |been |landed |placed )?in the bottom(?: 2)? /, () => count1('bottoms', 'time in the bottom', 'times in the bottom')],
      [new RegExp(` (won|lost) (?:${CMP} )?(\\d+)(?: ${OR})? lipsyncs?(?: ${OR})? `), (m) => count(m.slice(1), m[1] === 'won' ? 'ls_won' : 'ls_lost', m[1] === 'won' ? 'lip sync won' : 'lip sync lost', m[1] === 'won' ? 'lip syncs won' : 'lip syncs lost', 1)],
      [new RegExp(` (?:had to )?(?:lipsynced|lipsync)(?: for (?:her|their|his) life)? (?:${CMP} )?(\\d+)(?: ${OR})? times?(?: ${OR})? `), (m) => count(m, 'ls', 'lip sync')],
      [new RegExp(` (?:${CMP} )?(\\d+)(?: ${OR})? lipsyncs?(?: ${OR})? `), (m) => count(m, 'ls', 'lip sync')],
      [/ never (won) (?:a |an |any |the |one )?lipsyncs? /, () => count0('ls_won', 'lip sync won', 'lip syncs won')],
      [/ never (lost) (?:a |an |any |the |one )?lipsyncs? /, () => count0('ls_lost', 'lip sync lost', 'lip syncs lost')],
      [/ (?:never|didnt|did not|not once|without) (?:had to |having to |a )?(?:lipsync|lipsynced|lipsyncing)(?: for (?:her|their|his) life)?(?: once)? /, () => count0('ls', 'lip sync')],
      [/ won (?:a|an|any|the|one) lipsync /, () => count1('ls_won', 'lip sync won', 'lip syncs won')],
      [/ lost (?:a|an|any|the|one) lipsync /, () => count1('ls_lost', 'lip sync lost', 'lip syncs lost')],
      [/ (?:had to )?(?:lipsynced|lipsync)(?: for (?:her|their|his) life)? /, () => count1('ls', 'lip sync')],
      [new RegExp(` (?:${CMP} )?(\\d+)(?: ${OR})? (highs|lows)(?: ${OR})? `), (m) => count([m[0], m[1], m[2], m[3] || m[5]], m[4], m[4] === 'highs' ? 'high' : 'low')],
      [new RegExp(` (?:competed (?:in|on) |appeared (?:in|on) |did |was on |been on )?(?:${CMP} )?(\\d+)(?: ${OR})? seasons?(?: ${OR})? `), (m) => career(m, 'seasons', 'season')],
      [new RegExp(` (?:${CMP} )?(\\d+)(?: ${OR})? (?:different )?franchises?(?: ${OR})? `), (m) => career(m, 'franchises', 'franchise')],
      [/ (?:multiple|several|different|many) franchises /, () => cond({ kind: 'career', f: 'franchises', o: '>=', n: 2, text: 'in more than one franchise' })],
      [/ (?:returned|came back|returnee|returning|competed again|multiple seasons|several seasons) /, () => cond({ kind: 'career', f: 'seasons', o: '>=', n: 2, text: 'competed more than once' })],
      // ---- placements
      [/ (?:1st (?:queen )?(?:out|eliminated|to go|to be eliminated|boot|1 out)|eliminated 1st|went home 1st|sent home 1st|1st boot) /, () => cond({ kind: 'firstout', text: 'went home first' })],
      [/ (?:won (?:the |her |their |his |a |her own )?(?:season|crown|title|competition|show|whole thing|it all|drag race)|winners?|crowned|champions?) /, () => cond({ kind: 'rank', o: '=', n: 1, text: 'won her season' })],
      [/ (?:was |a |the )?runnerup /, () => cond({ kind: 'rank', o: '=', n: 2, text: 'was runner-up' })],
      [/ (?:placed|finished|came|came in|ended|ended up|ranked|got) (?:in )?(\d+)(?:st|nd|rd|th)(?: place)? /, (m) => cond({ kind: 'rank', o: '=', n: +m[1], text: `placed ${m[1]}${sfx(+m[1])}` })],
      [/ (\d+)(?:st|nd|rd|th) place /, (m) => cond({ kind: 'rank', o: '=', n: +m[1], text: `placed ${m[1]}${sfx(+m[1])}` })],
      [/ (?:made (?:it )?(?:to |into )?(?:the )?)?top (\d+) /, (m) => cond({ kind: 'rank', o: '<=', n: +m[1], text: `made the top ${m[1]}` })],
      [/ (?:won |was |named |crowned )?miss (?:congeniality|c) /, () => cond({ kind: 'mc', text: 'was Miss Congeniality' })],
      [/ (?:and |who )?won /, () => cond({ kind: 'rank', o: '=', n: 1, text: 'won her season' })],
      // ---- age and year
      [new RegExp(` (?:aged?|at age|age of|was) (?:${CMP} )?(\\d{2})(?: ${OR})?(?: years? old)? `), (m) => age(m)],
      [new RegExp(` (?:${CMP} )?(\\d{2})(?: ${OR})? years? old `), (m) => age(m)],
      [/ (younger|older) than (\d{2}) /, (m) => cond({ kind: 'age', o: m[1] === 'younger' ? '<' : '>', n: +m[2], text: `${m[1]} than ${m[2]} when she competed` })],
      [/ (?:who (?:were|was|are) )?(over|under|above|below) ([2-6]\d)(?!\d)(?! (?:challenges?|lipsyncs?|times|seasons|wins|highs|lows))/, (m) => cond({ kind: 'age', o: /over|above/.test(m[1]) ? '>' : '<', n: +m[2], text: `${/over|above/.test(m[1]) ? 'older' : 'younger'} than ${m[2]} when she competed` })],
      [/ in (?:her|their|his) ([1-6]0)s /, (m) => cond({ kind: 'agerange', lo: +m[1], hi: +m[1] + 9, text: `in her ${m[1]}s when she competed` })],
      [/ (before|after|since|until) ((?:19|20)\d\d) /, (m) => cond({ kind: 'year', o: m[1] === 'before' || m[1] === 'until' ? '<' : m[1] === 'after' ? '>' : '>=', n: +m[2], text: `competed ${m[1]} ${m[2]}` })],
      [/ (?:in |during )?((?:19|20)\d\d) /, (m) => cond({ kind: 'year', o: '=', n: +m[1], text: `competed in ${m[1]}` })],
    ];

    // each queen named is a condition of its own ("against A and B": both); a shared first
    // name stands for any queen who has it
    function lsQueen(first, more, result, sentHome, o, n, selfOut) {
      const toks = [first, ...((more || '').match(/§\d+/g) || []).map((x) => x.slice(1))];
      if (toks.some((i) => ent(i).type !== 'queen')) return false;
      for (const i of toks) {
        const e = ent(i); used.add(+i);
        const times = n == null ? '' : ` (${OPTXT[o]} ${plural(n, 'time')})`;
        cond({ kind: 'ls', opp: e.key, result, oppOut: !!sentHome, selfOut: !!selfOut, o, n,
          text: (selfOut ? `was sent home by ${e.label} in a lip sync` : sentHome ? `sent ${e.label} home in a lip sync` : result === 'won' ? `beat ${e.label} in a lip sync` : result === 'lost' ? `lost a lip sync to ${e.label}` : `lip synced against ${e.label}`) + times });
      }
    }
    function lsSong(m, result) {
      const e = ent(m[1]); if (e.type !== 'song' && e.type !== 'artist') return false;
      used.add(+m[1]);
      cond({ kind: 'ls', [e.type]: e.key, result, text: `${result === 'won' ? 'won a lip sync' : result === 'lost' ? 'lost a lip sync' : 'lip synced'} to ${e.type === 'song' ? `“${e.label}”` : e.label}` });
    }
    function count(m, f, w, ws) {
      const [, pre, n, post1, post2] = m; const o = op(pre, post1 || post2);
      cond({ kind: 'count', f, o, n: +n, text: countText(o, +n, w, ws) });
    }
    function count0(f, w, ws) { cond({ kind: 'count', f, o: '=', n: 0, text: countText('=', 0, w, ws) }); }
    function count1(f, w, ws) { cond({ kind: 'count', f, o: '>=', n: 1, text: countText('>=', 1, w, ws) }); }
    function career(m, f, w) {
      const [, pre, n, post1, post2] = m; const o = op(pre, post1 || post2);
      cond({ kind: 'career', f, o, n: +n, text: `${f === 'seasons' ? 'competed in' : 'in'} ${OPTXT[o]} ${plural(+n, w)}`.replace(' exactly 1 season', ' exactly 1 season') });
    }
    function age(m) {
      const [, pre, n, post] = m; const o = op(pre, post);
      cond({ kind: 'age', o, n: +n, text: `${o === '=' ? 'was' : OPTXT[o]} ${n} when she competed` });
    }

    for (const [re, fn] of rules) {
      const g = new RegExp(re.source, 'g');
      for (let guard = 0; guard < 8; guard++) {
        g.lastIndex = 0;
        const m = g.exec(t);
        if (!m) break;
        if (fn(m) === false) { // the name in the pattern is the wrong kind: leave it for another rule
          const skip = new RegExp(re.source, 'g'); skip.lastIndex = m.index + 1;
          let m2 = null; while ((m2 = skip.exec(t)) && fn(m2) === false) skip.lastIndex = m2.index + 1;
          if (!m2) break;
          t = `${t.slice(0, m2.index)} ${' '.repeat(m2[0].length - 2)} ${t.slice(m2.index + m2[0].length)}`;
          continue;
        }
        t = `${t.slice(0, m.index)} ${' '.repeat(m[0].length - 2)} ${t.slice(m.index + m[0].length)}`;
      }
    }
    // 2. names no rule used: a season or franchise is where she competed; a song she lip
    // synced to; a queen she competed with
    const scope = [];
    found.forEach((e, i) => {
      if (used.has(i) || !t.includes(` §${i} `)) {
        if (used.has(i) && e.seasons) scope.push(...e.seasons);
        return;
      }
      t = t.replace(` §${i} `, ' ');
      if (e.seasons) {
        scope.push(...e.seasons);
        cond({ kind: 'in', seasons: e.seasons, text: `competed on ${e.label}${e.type === 'franchise' && e.seasons.length > 1 ? ' (any season)' : ''}` });
      } else if (e.type === 'song' || e.type === 'artist') {
        cond({ kind: 'ls', [e.type]: e.key, result: null, text: `lip synced to ${e.type === 'song' ? `“${e.label}”` : e.label}` });
      } else if (e.type === 'queen') {
        cond({ kind: 'with', q: e.key, bare: true, text: `was on a season with ${e.label}` });
      }
    });
    // counts, placements, ages and lip syncs apply to the seasons named, if any
    const sc = scope.length ? [...new Set(scope)] : null;
    for (const c of conds) if (!c.scope && c.kind !== 'in' && c.kind !== 'career' && c.kind !== 'with' && c.kind !== 'year') c.scope = sc;
    // what's left, apart from glue words: not understood
    const unknown = t.replace(/§\d+/g, ' ').split(/\s+/).filter((w) => w && !STOP.has(w) && !GLUE.has(w));
    const out = { conds, unknown: unknown.length ? [unknown.join(' ')] : [], names: [], sort, howMany, about };
    if (about) { out.conds = conds.filter((c) => !c.bare); return out; }
    if (conds.length && !unknown.length && conds.every((c) => c.bare)) {   // only names: find those queens
      out.names = [...new Set(conds.flatMap((c) => c.q))].map((id) => idx.Q.get(id));
      out.conds = [];
      return out;
    }
    if (!conds.length && !sort) {
      const k = norm(text);
      if (k) out.names = [...idx.Q.values()].filter((q) => norm(q.name).includes(k)).sort((a, b) => a.name.localeCompare(b.name));
      if (out.names.length) out.unknown = [];
    }
    return out;
  }

  // ---------- run
  function run(conds, idx, { off = new Set(), sort = null } = {}) {
    const on = conds.filter((c) => !off.has(c.id));
    if (!on.length && !sort) return [];
    const out = [];
    for (const q of idx.Q.values()) {
      if (!q.recs.length) continue;
      const hits = []; let ok = true;
      const recsIn = (c) => (c.scope ? q.recs.filter((r) => c.scope.includes(r.season_id)) : q.recs);
      for (const c of on) {
        const rs = recsIn(c);
        let pass = false;
        if (c.kind === 'in') pass = q.recs.some((r) => c.seasons.includes(r.season_id));
        else if (REC[c.kind]) pass = c.neg ? rs.length > 0 && !rs.some((r) => REC[c.kind](r, c, idx)) : rs.some((r) => REC[c.kind](r, c, idx));
        else if (c.kind === 'count') {
          const v = rs.reduce((a, r) => a + val(r, c.f), 0);
          pass = rs.length > 0 && cmp(v, c.o, c.n);
        } else if (c.kind === 'career') {
          const v = c.f === 'seasons' ? q.recs.length : new Set(q.recs.map((r) => r.franchise_id)).size;
          pass = cmp(v, c.o, c.n);
        }
        else if (c.kind === 'year') pass = q.recs.some((r) => r.year != null && cmp(r.year, c.o, c.n));
        else if (c.kind === 'with') pass = c.q.some((id) => id !== q.id && (idx.Q.get(id)?.recs || []).some((o) => q.recs.some((r) => r.season_id === o.season_id)));
        else if (c.kind === 'ls') {
          const ls = q.ls.filter((l) => (!c.scope || c.scope.includes(l.season_id))
            && (!c.song || l.songKey === c.song) && (!c.artist || l.artistKeys.has(c.artist))
            && (!c.result || l.result === c.result)
            && (!c.opp || l.opp.some((o) => c.opp.includes(o.id) && (!c.oppOut || o.eliminated))) && (!c.selfOut || l.eliminated)
            && (!c.oppRank || l.opp.some((o) => (idx.Q.get(o.id)?.recs || []).some((r) => r.rank === c.oppRank && (!c.oppIn || c.oppIn.includes(r.season_id))))));
          pass = c.n != null ? cmp(ls.length, c.o, c.n) : ls.length > 0;
          if (pass) hits.push(...ls);
        }
        if (!pass) { ok = false; break; }
      }
      if (!ok) continue;
      const scoped = on.find((c) => c.scope);
      const recs = scoped ? q.recs.filter((r) => scoped.scope.includes(r.season_id)) : q.recs;
      // her seasons the question is about: the ones that meet every season-level condition
      // ("the youngest winner": her age the season she won)
      const per = on.filter((c) => REC[c.kind] && !c.neg);
      const match = per.length ? recs.filter((r) => per.every((c) => REC[c.kind](r, c, idx))) : recs;
      const h = { queen: q, recs, match, hits: [...new Map(hits.map((x) => [x.lipsync_id, x])).values()] };
      if (sort) h.value = measure(h, sort);
      if (!sort || h.value != null) out.push(h);
    }
    const best = (x) => Math.min(...x.recs.map((r) => r.rank ?? 99));
    const byName = (a, b) => best(a) - best(b) || a.queen.name.localeCompare(b.queen.name);
    return out.sort(sort ? (a, b) => (a.value - b.value) * sort.dir || byName(a, b) : byName);
  }

  // a season-level condition, true of one of her seasons
  const REC = {
    rank: (r, c) => r.rank != null && cmp(r.rank, c.o, c.n),
    firstout: (r, c, idx) => r.rank != null && r.rank === idx.maxRank.get(r.season_id),
    mc: (r) => r.mc,
    age: (r, c) => r.age != null && cmp(r.age, c.o, c.n),
    agerange: (r, c) => r.age != null && r.age >= c.lo && r.age <= c.hi,
  };
  // a number from one of her seasons: a field, lip syncs in all, titles, times in a place ("rank2")
  const val = (r, f) => (f === 'ls' ? r.ls_won + r.ls_lost : f === 'titles' ? +(r.rank === 1) : f.startsWith('rank') ? +(r.rank === +f.slice(4)) : r[f] || 0);
  // what a superlative ranks by, for one queen found: summed over her seasons in question, or
  // her age or year in them (the lowest: "the youngest winner", "the first winner")
  function measure(h, { f, dir }) {
    if (f === 'seasons') return h.queen.recs.length;
    if (f === 'franchises') return new Set(h.queen.recs.map((r) => r.franchise_id)).size;
    if (f === 'age' || f === 'date') {
      const v = h.match.map((r) => r[f]).filter((x) => x != null);
      return v.length ? (dir < 0 ? Math.max(...v) : Math.min(...v)) : null;
    }
    return h.match.reduce((a, r) => a + val(r, f), 0);
  }

  // ---------- the answer, in a sentence
  // answer(parsed, hits, idx, { off }) -> parts: strings, and { queen } where a queen is named
  // (the page makes those links). "4 queens beat Jinkx Monsoon in a lip sync: Alaska, …",
  // "Trinity the Tuck has the most challenge wins: 11.", "Jinkx Monsoon won 7 challenges: …"
  const tag = (idx, sid) => { const s = idx.S.get(sid); return s ? `${SHORT(s.franchise)}${s.number != null ? ` ${s.number}` : ''}` : sid; };
  const place = (r) => (r.rank == null ? 'still airing or unplaced' : r.rank === 1 ? 'winner' : r.rank === 2 ? 'runner-up' : `${r.rank}${sfx(r.rank)}`);
  const list = (xs) => (xs.length < 2 ? xs.join('') : `${xs.slice(0, -1).join(', ')} and ${xs[xs.length - 1]}`);
  // a list of queens, as parts: A, B and C
  function names(qs) {
    const out = [];
    qs.forEach((q, i) => { if (i) out.push(i === qs.length - 1 ? ' and ' : ', '); out.push({ queen: q }); });
    return out;
  }
  // the conditions as one clause: what they did, then what they did it with ("won their
  // season, with no challenge wins"); the plural reads "queens who … their season"
  function clause(conds, many) {
    const say = (c) => {
      let t = c.text.replace(/ \(any season\)/, '');
      if (c.kind === 'career' && /^in /.test(t)) t = `competed ${t}`;
      if ((c.kind === 'age' || c.kind === 'agerange') && !/^was /.test(t)) t = `was ${t}`;
      if (many) t = t.replace(/^was /, 'were ').replace(/^is /, 'are ').replace(/\bher\b/g, 'their').replace(/\bshe\b/g, 'they').replace(/\bhas\b/g, 'have');
      return t;
    };
    const did = list(conds.filter((c) => c.kind !== 'count').map(say));
    const had = list(conds.filter((c) => c.kind === 'count').map(say));
    return did && had ? `${did}, with ${had}` : did || `with ${had}`;
  }
  function answer(p, hits, idx, { off = new Set() } = {}) {
    if (p.about) return fact(p.about, idx);
    const on = p.conds.filter((c) => !off.has(c.id));
    const n = hits.length;
    if (p.sort && n) {
      const f = p.sort.f; const top = hits.filter((h) => h.value === hits[0].value);
      const shown = (h) => (f === 'date' ? tag(idx, (h.match.find((r) => r.date === h.value) || h.match[0]).season_id)
        : f === 'age' ? `${h.value}, on ${tag(idx, (h.match.find((r) => r.age === h.value) || h.match[0]).season_id)}` : `${h.value}`);
      const out = [];
      if (on.length) out.push(`Of the ${n} ${n === 1 ? 'queen' : 'queens'} who ${clause(on, n !== 1)}, `);
      out.push(...names(top.slice(0, 6).map((h) => h.queen)));
      if (top.length > 6) out.push(` and ${top.length - 6} more`);
      const verb = f === 'age' || f === 'date' ? (top.length > 1 ? ' are ' : ' is ') : (top.length > 1 ? ' share ' : ' has ');
      out.push(`${verb}${p.sort.text}: ${shown(top[0])}.`);
      const next = hits.slice(top.length, top.length + 3);
      if (next.length && top.length < 6) {
        out.push(' Next: ');
        next.forEach((h, i) => { if (i) out.push(', '); out.push({ queen: h.queen }, ` (${shown(h)})`); });
        out.push('.');
      }
      return out;
    }
    if (!on.length) return [];
    if (!n) return [`No queen ${clause(on, false)}.`];
    if (n === 1) return [`Just one queen ${clause(on, false)}: `, { queen: hits[0].queen }, '.'];
    if (p.howMany || n > 6) {
      const out = [`${n} queens ${clause(on, true)}`];
      if (n > 6) out.push(', among them ', ...names(hits.slice(0, 3).map((h) => h.queen)), '.');
      else out.push(': ', ...names(hits.map((h) => h.queen)), '.');
      return out;
    }
    return [`${n} queens ${clause(on, true)}: `, ...names(hits.map((h) => h.queen)), '.'];
  }
  // a question about one queen, answered from her seasons
  function fact({ id, ask }, idx) {
    const q = idx.Q.get(id); if (!q) return [];
    const rs = q.recs; const me = { queen: q };
    const by = (f, w) => rs.filter((r) => val(r, f)).map((r) => `${val(r, f)} on ${tag(idx, r.season_id)}`);
    const sum = (f) => rs.reduce((a, r) => a + val(r, f), 0);
    if (!rs.length) return [me, ' has no seasons in the data shown.'];
    if (ask === 'wins') { const n = sum('wins'); return [me, ` won ${plural(n, 'challenge')}`, rs.length > 1 && n ? `: ${list(by('wins'))}.` : rs.length === 1 ? ` on ${tag(idx, rs[0].season_id)}.` : '.']; }
    if (ask === 'bottoms') { const n = sum('bottoms'); return [me, ` was in the bottom ${plural(n, 'time')}`, rs.length > 1 && n ? `: ${list(by('bottoms'))}.` : '.']; }
    if (ask === 'ls' || ask === 'ls_won' || ask === 'ls_lost') {
      const w = sum('ls_won'); const l = sum('ls_lost');
      if (!w && !l) return [me, ' never had to lip sync.'];
      if (ask === 'ls_won') return [me, ` won ${plural(w, 'lip sync')} and lost ${l}.`];
      if (ask === 'ls_lost') return [me, ` lost ${plural(l, 'lip sync')} and won ${w}.`];
      return [me, ` lip synced ${plural(w + l, 'time')}: won ${w}, lost ${l}.`];
    }
    if (ask === 'age') return [me, ` was ${list(rs.filter((r) => r.age != null).map((r) => `${r.age} on ${tag(idx, r.season_id)}`)) || 'of an age the data does not give'}.`];
    const ps = rs.map((r) => `${tag(idx, r.season_id)} (${place(r)}${r.year ? `, ${r.year}` : ''})`);
    return [me, rs.length === 1 ? ` competed on ${ps[0]}.` : ` competed in ${rs.length} seasons: ${list(ps)}.`];
  }

  const api = { norm, index, parse, run, answer };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.drAsk = api;
})(typeof window !== 'undefined' ? window : globalThis);
