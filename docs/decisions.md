# Decision log

Decisions about the data and the models, with the options and the reasons. Newest last.
Each entry: **Decision**, **Options**, **Why**, **Consequences**, and where useful
**For the write-up** (what makes it interesting to readers).

---

## 2026-12-09 · Wikipedia as the single source

**Decision.** Scrape English Wikipedia's season pages (Parsoid HTML via the Wikimedia
REST API) for every franchise, and record each page's revision.

**Options.** Fandom wiki (richer, but inconsistent markup and licence questions); the old
JSON output of this repo; per-franchise national-language Wikipedias.

**Why.** One editorial style across all franchises, stable URLs, revision ids for
reproducibility, CC BY-SA.

**Consequences.** We inherit Wikipedia's editorial choices (next entry). National
Wikipedias may hold details that the English pages lack.

## 2026-12-09 · Recover HIGH and LOW from episode summaries

**Decision.** Keep the progress-table code as `outcome`, and derive `placement` by
refining `safe` with "received positive/negative critiques" sentences in the summaries.

**Options.** Use the codes only (no HIGH/LOW for most seasons); use fan-wiki tables.

**Why.** English Wikipedia's progress tables were simplified to WIN / SAFE / BTM / ELIM.
The summaries still say who was critiqued, which restores the distinction for about 3,300
queen-episodes.

**Consequences.** `safe` means "safe or unknown". 13 critiques contradict the code; all
are format quirks and are listed in `report.json`.

**For the write-up.** A neat example of data loss through editorial "cleanup", and of
recovering structure from prose.

## 2026-12-09 · Cross-franchise identity through Wikipedia articles

**Decision.** `queen_id` comes from the queen's own article after redirects (with
Wikidata ids); otherwise from original-season links for returnees; otherwise from the
name. `aliases.yml` overrides.

**Why.** Queens change names (Trinity Taylor → Trinity the Tuck) and move between
franchises; article redirects encode that knowledge.

**Consequences.** Queens without articles are matched by name only; a check confirms
every original-season reference lands on the same `queen_id`.

## 2026-12-09 · Bracketed names in lip sync cells are not participants

**Decision.** Ignore parentheticals in lip sync participant cells, except in All Stars 1
(next entry).

**Why.** In "Priyanka (Jessica, Jimbo)" the brackets are voters; in "Jimbo (Janey)" the
queen picked for elimination; in "Ginger Minj (with Sasha Belle)" a makeover partner.
Matching them displaced five assassins and created about 30 false losers.

## 2026-12-09 · All Stars 1 team lip syncs credit the performer

**Decision.** In All Stars 1 ("Latrila (Manila)"), give a participant row to the team
mate who performed, with a `team` column and the team's result; the other team mate is
not a lip sync participant (her elimination is in `results`).

**Options.** One row per team member (both "lost"); a team-level row with no queen.

**Why.** Only one queen performed; crediting both would distort lip sync records.

## 2026-12-09 · One-off placement codes

**Decision.** `MOLE` (Raven, Down Under vs. the World: planted by Michelle Visage, left
once revealed) → `withdrew`. `LOT` (Latina Royale: eliminated, then saved by the Lotería
twist) → `bottom`.

**Why.** `withdrew` is the nearest "left without elimination" value; `LOT` queens were up
for elimination and stayed, which is what `bottom` means. The raw code stays in `code`.

## 2026-12-09 · Scope of the registry

**Decision.** 92 seasons in 26 franchises as of 2026-12-09. Left out: *RuPaul's Secret
Celebrity Drag Race* (celebrities, not drag queens; Kalle's call). Not yet aired: US
season 19 (2027-01-08), Drag Race South Africa.

**Why.** The research is about drag performers and the competition format.

## 2026-12-09 · Original seasons hold only seasons

**Decision.** `appearances.original_seasons` keeps only `season_id`s; other references
(Pangina Heals' "Drag Race Thailand", which she hosted) go to `report.json`.

## 2026-12-09 · Completeness: audit against the infobox, correct with errata

**Decision.** Before any modelling, audit every season against what its own infobox
claims (episodes, contestants, winner) and for internal consistency: every lip sync
elimination appears in the progress table, and every main-season elimination before a
finale has a lip sync. Correct Wikipedia's typos in `errata.yml` (`fix`), and record
flags that are real in the same file (`confirm`), each with its evidence.

**Options.** Patch the parser for each oddity; edit Wikipedia first and re-scrape; ignore
the residue.

**Why.** Errata are explicit, reviewable and reversible, and they double as a list of
fixes to send to Wikipedia. Special cases in the parser hide what was changed.

**Consequences.** Two fixes (Down Under 3 lip sync labelled with the wrong episode;
Mexico 2 reunion numbered 9 instead of 11). Ten confirmations, for example Chile's duel
format, and three judges' cuts at the final three in US seasons 1–3. After the audit, the
only open items are in seasons still airing.

**For the write-up.** No lip sync contradicts the progress table anywhere in 92 seasons;
the two Wikipedia tables were edited independently, so that agreement is evidence of
quality. The early US seasons' judges' cuts are a format change worth a sentence.

## 2026-12-09 · Unranked queens and no-result lip syncs stay explicit

**Decision.** Co-winners (All Stars 4) both get rank 1. Queens Wikipedia does not rank
(disqualified; Misua, who died during filming of Philippines 4; the mole Raven) keep a
null rank. Showcase and remote-finale lip syncs (US 12, US 13, Canada 6 episode 1) get
`result = no_result` rather than null.

**Why.** Null used to mean both "parse failed" and "nothing to record"; now null rank has
a documented meaning and `no_result` is a value.

**Consequences.** Models must decide how to treat unranked queens (see `docs/models.md`).

## 2026-12-09 · Placement models use the shape of a record, not its length

**Decision.** Model A (final placement) uses each queen's *rates* of win/high/low/bottom
over her competitive episodes, shrunk toward her season's rates with 3 pseudo-episodes.
The elimination and the finale are not part of the record. Model B (episode by episode)
uses *counts* so far, since all remaining queens have had about the same number of
episodes.

**Options.** Counts (wins, bottoms) to the end; counts plus episodes survived; rates
without shrinkage.

**Why.** Counts at the end of a run mostly measure how long a queen lasted, which is the
answer itself: ordering by episodes survived gives Spearman 0.98 and says nothing.
Shrinkage stops a queen out in episode 2 from getting a 100 % win rate; shrinking toward
the season's rate absorbs differences between seasons in how many critiques were
recovered.

**Consequences.** A's accuracy is modest (held-out mean Spearman 0.47 in main seasons) but
honest. Lows and bottoms barely move the full order once survival is removed, but they
matter for the crown (winner model).

**For the write-up.** "Wins and highs sort the field; bottoms only cost you the crown."

## 2026-12-09 · Fit main seasons and returning formats separately; leave out Chile and airing seasons

**Decision.** Fit main seasons (65) and All Stars + versus (23) as separate families with
the same features. Leave out Chile (cl-01, cl-02) from all placement models, and the
airing seasons ca-07 and es-06 from fitting (they get live curves). Queens without a rank
(disqualified, Misua, Raven) are out of models A and D.

**Options.** One pooled model with a format indicator; include Chile with its duel codes.

**Why.** Rank-ordered and conditional logits compare queens within a season, so a format
indicator cancels out and cannot fix the different meaning of a win or a bottom under
points, picks or brackets. Chile's duels and missing summaries make its record not
comparable. Season context as interactions (era, non-US) did not improve held-out accuracy
(Spearman 0.464 vs 0.470), so the main model has none.

**Consequences.** Returning-format results rest on 23 varied seasons and are rough.

## 2026-12-09 · Recovered HIGH/LOW measurably improves prediction

**Decision.** Use `placement` (codes refined with critiques) as the record in all placement
models, and report a codes-only (`outcome`) refit as model C.

**Why.** Held out over 65 main seasons, critiques raise mean Spearman from 0.394 to 0.470
(better in 47 seasons, worse in 17; Wilcoxon p = 4e-6), cut winner log loss from 1.62 to
1.38, and make the late-season favourite right more often (51 % → 56 %).

**Consequences.** Seasons with few recovered critiques (br-02, ph-04, es-05, fr-as-01,
us-as-01, us-as-11) are modelled with a flatter record than they had.

**For the write-up.** Wikipedia's tables dropped HIGH/LOW; the prose kept it, and
recovering it is worth about a fifth more rank correlation. Data loss through cleanup,
reversed — and measured.

## 2026-12-09 · All Stars casting: 3-year window plus exposure covariate

**Decision.** Model D uses only main seasons that premiered at least 3 years before the
data date (2026-12-09), adds log(years since premiere) as a covariate, and fixes the
reference date in code so re-runs agree.

**Options.** All seasons uncorrected; a discrete-time survival model.

**Why.** Recent queens haven't had time to be cast. A window plus an exposure term is rough
but transparent; a hazard model is overkill for 537 queens.

**Consequences.** Still right-censored; casts announced but not aired are invisible;
franchise effects mix casting preference with how many returning seasons a franchise has.

**For the write-up.** The best route to All Stars is to nearly win: winners are cast 15 %
of the time, top-quarter non-winners 56 %, the bottom half 27 %.

## 2026-12-09 · Lip sync model: pairs, weights and ties

**Decision.** Expand each lip sync into winner×loser pairs; each lip sync carries total
weight 1, split evenly over its pairs. Ties (double shantay/sashay) are pairs with outcome
½. Winners are not compared with each other.

**Options.** Every pair weight 1; a Plackett–Luce multi-queen likelihood; drop ties; a
Davidson tie parameter.

**Why.** One judged performance is one observation; counting a 1-vs-3 smackdown as three
wins lets smackdown winners dominate. A half-win says exactly what a tie says (neither was
better) and needs no extra parameter.

**Consequences.** 1,024 lip syncs give 1,114 pairs. Sensitivity: every pair weighted 1
correlates 0.97 with the main ratings; dropping ties 0.998.

**For the write-up.** Smackdowns are where "lip sync strength" looks largest, which is why
the weighting matters.

## 2026-12-09 · Lip sync model: prior width by empirical Bayes — and what it says

**Decision.** Choose the prior sd on queen strengths by the Laplace-approximate marginal
likelihood instead of fixing it; publish those ratings, with a fixed-sd-0.5 version only
for display in the model page.

**Options.** A fixed sd (0.5, 1); cross-validation; empirical Bayes.

**Why.** The width of the prior is the question itself — how much do queens differ? Fixing
it would assume the answer.

**Consequences.** Empirical Bayes picks 0.05, the smallest on the grid; none of the 179
ranked queens has an interval that excludes 0. The dashboard says so rather than ranking
queens as if the differences were real.

**For the write-up.** The headline: on what Wikipedia records, lip syncs look close to coin
flips between queens. There is little evidence of a lasting lip sync talent, except among
returning veterans (the better past record wins 69 % of veteran-vs-veteran pairs).

## 2026-12-09 · Lip sync model: "earlier lip syncs this season" covariate; no stake multipliers

**Decision.** Add a covariate for the difference in earlier lip syncs this season,
separately for elimination lip syncs and the rest. Drop the planned multipliers for stake
and format.

**Why.** The multiplier model was not identified (multipliers ran to 10–140; out-of-sample
log-loss 1.09–2.1, worse than a coin). The covariate is interpretable.

**Consequences.** −0.43 log-odds per earlier lip sync in elimination lip syncs (95 % −0.59
to −0.27); about 0 elsewhere. It is the only part of the model that beats a coin flip out
of sample.

**For the write-up.** "The bottom wears you down": each earlier trip to the bottom cuts the
odds of surviving the next by about a third (e^−0.43 ≈ 0.65), after the queen's own
strength. The judges judge the whole run.

## 2026-12-09 · Split ties and solo performances fixed in the parser, not the model

**Decision.** The lip sync model found 23 ties written as two rows (participant and song
cells spanning both, the result split). First worked around in the model, then fixed in
the parser: rows sharing those spanning cells are one lip sync, with their results merged.
Single-queen performances get `result = no_result`.

**Options.** Merge in the model only; errata entries for each; fix the parser.

**Why.** It is one consistent table layout, not 23 typos, and every consumer of the data
(the `lipsync_pairs` view, the dashboard) was counting each tie as two opposite wins.

**Consequences.** 1,076 → 1,047 lip syncs: the 23 ties, plus 6 three-way double
eliminations that were split the same way (e.g. Jorgeous and DeJa Skye vs. Daya Betty, US
14). Eight solo performances (Spain 4's semifinal and others) are no longer read as ties.
The model's own merge step stays as a guard and finds nothing. Model results moved very
little.

**For the write-up.** A modelling agent catching a parsing bug through a statistical
oddity (impossible "win and loss" pairs) is a nice example of why the models and the data
pipeline should be built side by side.

## 2026-12-09 · `results` rows carry a stage

**Decision.** Add `results.stage` (1, 2, 3 within an episode) instead of collapsing
multi-column episodes.

**Why.** Multi-round finales (US All Stars 10 and 11, Belgium 2, All Stars 9) and award
columns take several columns of one episode; collapsing them would lose the rounds. Rows
are now unique on (season, episode, queen, stage), which the audit checks.

## 2026-12-09 · The dashboard is a static website, not a claude.ai artifact

**Decision.** Rebuild the dashboard as plain files in `web/` (HTML, CSS, JS, vendored d3,
JSON data), published to GitHub Pages from `main`. The page's code carried over almost
unchanged: a 90-line runtime (`web/js/runtime.js`) gives it the same `dash.draw`/`data`/
`calc`/`params` interface it was written against.

**Options.** Keep the artifact (private to claude.ai accounts, can't be put on the open
web); a framework app (React/Vite, Observable Framework); a static site.

**Why.** It has to be publishable to the internet. A static site has no build step, no
server and nothing to keep patched; any host can serve it. The data are small (2 MB).

**Consequences.**
- `web/data/` is committed, because the site is published from the repository and
  `output/` is not; `dashboard/export.py` writes there.
- The data are derived from Wikipedia, so they are published under CC BY-SA 4.0 with
  attribution: in the page footer, in each file's `meta.license` and in the README.
- d3 is vendored rather than loaded from a CDN (no third-party requests, works offline).
- The type is the system sans; the chart colours are the validated categorical palette,
  with a dark scheme that follows the reader's system setting.
- The chosen season lives in the URL (`?season=us-16`), so a season can be linked.
- The claude.ai artifact stayed as it was, no longer updated, and was deleted on 2026-12-10.

## 2026-12-10 · Dashboard tabs: whole show, franchise, season, queen, models

**Decision.** Split the one long page into five tabs, each a different scale: the whole
show, one franchise across its seasons, one season, one queen, and the models. Every view
is in the URL. Tables sort by any column; names and seasons link across tabs.

**Why.** The page only looked inside one season. Cross-season questions (has the show
changed? how do franchises differ? who comes back?) need their own views, and one long
page was hard to use on a phone.

**Consequences.**
- Two new datasets: `season_records` (one row per queen per season: wins, highs, lows,
  bottoms, lip syncs, Miss Congeniality, age) and `lipsyncs` (every lip sync with its
  queens and results). `seasons` gains runner-up, Miss Congeniality and tie counts.
- Miss Congeniality is the "Miss C" award code only. The unexplained `MC` code (US 16,
  Philippines: Slaysian Royale) is left out until its meaning is known. Many seasons don't
  mark Miss Congeniality in their progress table at all (UK 1–5), so blanks mean "not
  recorded", not "not awarded".
- *The Switch* (Chile) is left out of the show-wide records: its duel format gives far
  more "wins" than any other show. It keeps its own records on its franchise tab.

**For the write-up.** Show-wide records are where format differences bite: a record list
across franchises is only fair if the formats count the same things.

## 2026-12-10 · Downloads on the site

**Decision.** A Data tab offers the full tables (CSV and Parquet, per table and zipped),
the DuckDB database, the model outputs and the dashboard's own JSON. The files are made by
`dashboard/export.py` into `web/downloads/` and committed with the site (about 9 MB).

**Options.** Link to GitHub (people would have to know git); GitHub Releases (a separate
step to keep in sync); files next to the site.

**Why.** One export makes the charts and the downloads from the same build, so they
can't drift apart, and anyone can get the data in one click.

**Consequences.** Each re-export rewrites binary files in git (the DuckDB file is 3.7 MB).
That's acceptable at this size; if it grows, move the bundles to Releases. Every zip has a
README with the CC BY-SA 4.0 notice and a link to SCHEMA.md. The tables include what
Wikipedia publishes about each queen (age at filming, hometown), nothing more.

## 2026-12-10 · What if? tab: play any season, change any result

**Decision.** A tab where each season can be played one episode at a time, every result
can be changed, and each next step branches ("if she goes home", "if she wins"), with
every queen's chance of winning updated. It runs the placement model's win-probability
model (model B) in the browser, from each season's own coefficients and coded results
saved by `analysis/placement_model.py`.

**Options.** Replay only (show the real curves step by step); simulate the rest of the
season (needs an episode-by-episode model we don't have: who wins a challenge, who lands
in the bottom); evaluate model B on the changed record.

**Why.** Model B answers "chance of winning, given the record so far" directly, so a
changed record needs no simulation: just new counts. Using the season's own
leave-one-season-out coefficients means that, played as it happened, the page shows
exactly the probabilities in the frontrunner chart (tested: 6,055 of 6,055 match).

**Consequences.**
- In a branch, everyone but the chosen queen counts as safe: the simplest assumption, and
  it is stated on the page.
- Airing seasons can be played past the last aired episode, until three queens are left.
- Changes live in the URL (`alt=3-0-E` = episode 3, queen 0, out), so a scenario can be
  shared.
- Chile is not playable (not modelled).

**For the write-up.** The model's weights make for good stories: a win is worth about
three times the odds (e^1.11), a bottom divides them by about 2.3. Sending a favourite
home early often leaves no clear successor, which says something about how flat the
field is after episode 3 or 4.

## 2026-12-10 · Spoilers: hide seasons airing or just ended, by default

**Decision.** Results of seasons still airing, or whose finale aired in the last 14 days,
are left out of the whole site by default: counts, records, careers, charts, model curves,
the what-if tab. A banner names them; a reader can show all, or one season at a time, and
the choice is stored in their browser, not in the URL. Pages about a hidden season, or a
queen known only from one, show a spoiler gate instead.

**Options.** A label only ("(airing)"); hide airing seasons on their own pages only; hide
them everywhere (chosen); keep the choice in the URL.

**Why.** Results leak through aggregates (a queen's career wins, the records table, a
model's favourite), not only through the season's page, so the filter sits under every
dataset. A choice in the URL would let a shared link spoil its reader; in the browser it
can't. Two weeks after the finale covers people who watch a few days late.

**Consequences.**
- Careers and headline counts are now summed in the page from a new per-season dataset
  (`career_seasons`), which includes lip syncs in seasons a queen wasn't cast in (lip
  sync assassins), as `careers` always did. Tested equal to the exported totals.
- Lip sync ratings were fitted on all aired lip syncs; hidden seasons drop out of the
  table but still shaped the ratings a little.
- Downloads are not filtered; the Data tab says so.
- Found on the way: `seasons.airing` was "no single winner", so All Stars 4 (co-winners)
  counted as airing. Now "nobody has won yet".

## 2026-12-10 · Scheduled refresh opens a pull request, never publishes

**Decision.** A daily systemd timer on the build machine re-downloads airing seasons,
rebuilds, runs tests, audit and models, re-exports, and opens or updates a PR from
`auto/refresh` when data rows changed. Merging stays a person's decision.

**Options.** Cron vs. systemd timer (timer: logs in the journal, catches up after
downtime); GitHub Actions (would need the whole pipeline in CI, and Wikipedia's API from
CI); push straight to main (publishes unreviewed data); PR (chosen).

**Why.** Parsing surprises happen most on airing seasons, whose pages change shape week
to week; a PR shows the diff before it goes public.

**Consequences.** Exports must be deterministic, or every run would open a PR: tie-breakers
added to every `ORDER BY` (rows with the same premiere date and episode, and a
Miss Congeniality list, came out in varying order).

## 2026-12-10 · Renamed to "The Werkroom: Drag Race in data"; an open invitation to use the data

**Decision.** The repository is now `the-werkroom` (was `drag-race-scraper`), the site
https://westerling.nu/the-werkroom/. The Data tab opens with an invitation: researchers,
students and journalists may use the datasets without asking, and are asked to cite the
project with its build date. `CITATION.cff` gives the citation to GitHub's "Cite this
repository"; the downloads' README carries it too.

**Why.** The project outgrew "scraper": it is a dataset, models and a site. A clear
invitation and a ready citation make reuse more likely and keep the provenance visible.
The build date matters because the data follow Wikipedia.

**Consequences.** GitHub redirects the old repo URL, but the old Pages address
(`/drag-race-scraper/`) now 404s. The local checkout, the Python package `dragrace` and the
CLI `drag-race-scrape` keep their names (renaming them would break nothing for readers and
gain nothing).

## 2026-12-10 · Linked data, the light way: Wikidata IDs, CSVW, schema.org, Zenodo

**Decision.** Four steps, no RDF store: (1) Zenodo archives each GitHub release with a
DOI; (2) franchises and seasons get Wikidata IDs like queens (from the same Wikipedia
`pageprops` lookup); (3) a schema.org `Dataset` description in the site's `<head>`;
(4) W3C CSVW metadata beside the CSVs, with types, keys and URIs: each queen, season and
franchise is identified by her page on the site and `owl:sameAs` her Wikidata item.

**Options.** A Turtle/RDF export and a SPARQL endpoint (Wikidata already is the endpoint;
a parallel graph would need upkeep few would use); contributing results to Wikidata
(community rules, later and by hand).

**Why.** These are what people who reuse data actually use: a citable DOI, IDs that join to
Wikidata, discoverability, and a machine-readable schema. CSVW makes the RDF view derivable
by standard tools without us maintaining one.

**Consequences.**
- A single-season franchise has one Wikipedia article, so its season and franchise share a
  Wikidata item (9 seasons).
- Queens without a Wikipedia article (275 of 802) have no Wikidata ID. Matching them by name
  on Wikidata would risk wrong links; left for a reviewed pass.
- Found on the way: list cells in the CSVs were Python reprs (`['us-04']`); now JSON arrays.
- Keys and references are checked before they are declared, and `tests/test_csvw.py`
  checks every value against its declared type.

## 2026-12-10 · Link everything we can to Wikidata, and check each link's kind

**Decision.** Wikidata IDs for judges, lip sync songs and artists, hometowns, networks and
franchise countries, from the Wikipedia links we already parse, plus more queens through
Wikidata itself. Every link from a Wikipedia title is checked for kind (person or group,
musical work, place, broadcaster or streaming service); a mismatch gives null.

**Why the kind check.** Wikipedia redirects things without an article: a song to its
album or singer (*Lieben wir* to Shirin David), a judge to a family or a show (Rajo
Laurel, Evan Biddell). Following the redirect would link the song to the singer. An
item with no kind recorded is trusted only when the link went straight to its article.

**Queens without an article.** Wikidata lists participants (P1344) for 85 of our 92
seasons. Matching names within a season, never across, links 107 more queens. Tested
first on queens we already link: it agreed 609 times out of 611. Ten more name-only
matches were checked by hand (right country, described as a drag performer) and listed in
`wikidata.yml`. That makes 644 of 802; the other 158 have no item.

**Consequences.**
- The two disagreements are probably duplicate items on Wikidata: Robin Fierce
  (Q121603053 from her article, Q117217293 as a US 15 participant) and Katana (Q142352799,
  Q142311981). Worth merging there, by hand.
- Six of the hand-checked queens have English articles that their season pages don't link.
- Things without any Wikipedia link (some guest judges, songs, artists) are not matched by
  name: too risky without a review.
- The build now asks Wikidata (cached; re-asked weekly), so the scheduled refresh does too.

## 2026-12-10 · A review app for what only a person can decide

**Decision.** A small app on herdr (`tools/review/`, port 8795, tailnet only), made for a
phone: one question at a time, candidates as large buttons with links to Wikidata and
Wikipedia, skip, back and a note. Answers go to `review/answers.jsonl` in the repo.

**Why.** Kalle reviews on the phone, like the swedish-theatre-history review apps. A file
of answers in the repo keeps every decision with its date, and lets the build use Wikidata
answers directly.

**What's in the queue first (130).** Guest judges (49), songs (15) and artists (4) with
no Wikipedia link but an exact-name Wikidata candidate of the right kind (songs: by the
same artist); the 10 hand-linked queens and 2 Wikidata duplicates; 13 code-vs-critique
contradictions; 3 unexplained "MC" codes; 34 seasons with no Miss Congeniality in the data.

**Also.** Before queueing, the build reuses a link made for the same judge, song or artist
elsewhere (Wikipedia links a name only at its first mention on a page): 106 more judge
rows and 15 songs linked without asking anyone.

## 2026-12-10 · Calibrating the chance of winning, and showing its range

**Decision.** The win model's score is multiplied by a temperature that depends on the
number of queens left, τ = exp(a + b · log(left / 8)), fitted on other seasons' held-out
predictions; main seasons only. Every chance gets an 80% range from 200 seeded draws of the
coefficients.

**Why.** A check of the held-out chances showed the model was overconfident at the top
(85% came true 70% of the time), all of it late in a season: counts grow, so gaps look
bigger than they are. A temperature keeps the order and the What if? engine simple (one
multiplication) and fixes the top (above 70%: 79% predicted, 79% happened). Options
compared, held out: one factor per stage (≤4, 5–7, 8+ left), a smooth factor (chosen: as
good, two parameters), none. For All Stars and versus seasons every option made held-out
log loss worse, so they stay as they were. Interactions of the features with the stage were
not tried: more parameters for the same effect.

**Ranges.** From the weights' uncertainty only: honest about what the model doesn't know
about its own weights, silent about what it can't see. The draws use a tiny seeded
generator (mulberry32) so that Python and the browser produce the same ranges, and the
test checks they do.

## 2026-12-10 · A model of each episode, and the season played out

**Decision.** A second model ranks each episode's queens (win > high > safe > low >
bottom) and picks who goes home from the bottom, both from the record as rates; the rest of
a season is simulated 4,000 times from any point, following the season's real number of
queens left after each episode, with the win model for the finale. New on the site: the
chance to reach the finale and to go home next (season chart, What if?); the chance of
winning stays the win model's.

**Why the real schedule.** Without it, every season with a double elimination, a
no-elimination week or a return would get wrong finale chances. The cost: before a
no-elimination episode, everyone's chance of going home is 0, which tells the reader the
format. The page says so in that case.

**Why keep the win model for winning.** The simulation is no better at it held out (log
loss 0.303 against 0.298 with the shared win model), and the win model is exact in the browser and has a range.

**Worth a paragraph.** In All Stars and versus seasons, the win rate so far barely predicts
the next episode's placement (+0.06, interval across zero), against +0.89 in main seasons:
returning formats are closer to a fresh contest every week.

## 2026-12-10 · One win model for every format; no franchise-specific weights

**Decision.** The win model (placement B) is fitted once on all finished seasons, main and
returning alike. Until now it was fitted per family, like the other placement models.

**Why.** `analysis/pooling_check.py`, held out: shared beats separate for both families
(main 1.478 → 1.472, returning 1.664 → 1.592 winner log loss per point). Returning formats
are 23 seasons and borrow strength from 65 main ones. Options tried and rejected: a
returning-format deviation from the shared weights, shrunk with spreads 0.1 to 1 (always
worse, best 1.599), and franchise deviations within each family (no gain: best main 1.474,
returning 1.661). The temperature was re-tested on the shared model: still main seasons
only.

**Consequences.** One set of weights in `unfolding.coefficients.all`; the What if? engine
is unchanged (it uses per-season weights). Comebacks and favourites shift a little. Model
A, D and the episode model are still per family.

**Worth a paragraph.** Franchises and formats judge alike, as far as a record of wins,
highs, lows and bottoms can show: a win in Thailand is worth what a win in the US is.

## 2026-12-10 · No specialists: strength by kind of challenge

**Decision.** Publish the test, not a ranking per kind: one career strength per queen
across all her seasons, plus a strength per kind of challenge, spreads chosen on held-out
episodes. The per-kind part adds 0.1 log-likelihood units held out (career strength: 14).
The site shows the finding, which kinds of win predict the crown (with a multiple-testing
warning), and the strongest careers.

**Why not a "best at Snatch Game" list.** With per-kind strengths that small, the list is
the career ranking in disguise; presenting it as specialist talent would be false.

**Spoilers.** Fitted on finished seasons only, and each row of the strongest-queens table
lists its seasons, so the spoiler filter can hide it.

## 2026-12-10 · Fame for casting: a Wikipedia article in the year after the finale

**Decision.** Measure fame as English Wikipedia pageviews in the 12 months after a queen's
finale; leave out queens cast back within 15 months; don't use follower counts or
sitelinks (recorded now, after any casting).

**Result.** The signal is having an article at all (odds × 19, held-out AUC 0.71 → 0.79),
not how much it was read (× 0.78 per tenfold). Not added to the published casting model
(D), which covers seasons back to 2009: pageviews start in 2015. Reported beside it.

**Caveat accepted.** Articles deleted since are invisible and probably belonged to queens
who weren't cast, which may overstate the contrast.

## 2026-12-10 · The record decides lip syncs; the song can't be tested well

**Decision.** Add the track-record gap to the lip sync model as an analysis
(`lipsync_extras.py`), not to the published strength ratings: the ratings answer "who is a
better lip syncer", and mixing in the record would change that question.

**Result.** Held out since 2023, the record lifts the prediction from a coin (54% right) to
60%; the old "repeat lip syncers go home" effect was mostly the record. Song: only 13 songs
repeat at least three times between queens with different records, so the test (p = 0.37)
can only rule out a large effect.

## 2026-12-11 · Review answers applied: "MC" is Miss Congeniality; reviewed critique conflicts

**Decision.** An `MC` code in a progress table's award position means Miss Congeniality,
like `Miss C`: the build maps it (Kalle, in the review app; the pages agree: US 16's tied
Miss Congeniality, Sapphira Cristál with Xunami Muse; Suki Doll in Slaysian Royale; The
Switch's "Mejor Compañera (MC)", Jessica Parker). This replaces the 2026-12-08 rule that
left `MC` out.

Critique conflicts answered in the review app are listed in the build report as
`critique_conflicts_reviewed` instead of `critique_conflicts`. "Both" (the code stands and
the critique is true too) keeps the code: All Stars 5 episode 5 (from then on everyone not
top is "bottom"), the All Stars 10 and 11 "MVQ" queens who were praised but missed the top
two. An answer of "critique" would set the placement from the critique.

**Not changed.** Placements in All Stars 5 from episode 5 on still count "not top" as
bottom, as the table says. That makes those queens look worse to the models than a normal
bottom would; a format-aware fix is possible but would be a modelling choice of its own.

**Skipped, no change.** Seasons answered "skip" for Miss Congeniality stay blank (not
recorded), and the two Wikidata duplicates noted as "the same person" keep their current
item.

## 2026-12-11 · Open review questions answered by research; local Miss Congeniality names

**Decision.** Claude answered the open review questions it could settle from sources, as
answers in `review/answers.jsonl` marked `"by": "claude"`, each with its evidence. Kalle
can override any of them in the app (the latest answer counts). Sources: the season pages'
own descriptions of guest judges, other-language Wikipedias (es, fr, it, pt, sv, nl, de,
th), and each Wikidata candidate's description, occupation, dates and identifiers.

- **Miss Congeniality under local names** counts as Miss Congeniality (voted by the other
  queens; Italian and French Wikipedia list them as such): Germany's Miss Darling, Italy's
  Miss Drag Simpatia, Global All Stars' Miss Global Peacemaker, with `MC`. The `code`
  column keeps the original.
- A Miss Congeniality named in an answer is set on her last row in the season (Down Under
  vs the World 1: Nicole Paige Brooks, voted but not broadcast, per English Wikipedia).
- US All Stars seasons: none awarded. Holland 1 (Ma'Ma Queen, named unofficially on a
  podcast after the season) left to Kalle. Fifteen other seasons: no source names one; left
  blank ("not recorded").
- Name splitting keeps acts with "and"/"&" in their names whole (`names.ONE_ACT`: Tegan
  and Sara, New & Jiew), found because "Sara" was queued as a judge.

**Why research answers in the same file.** One place for every answer, with who gave it
and why, keeps the build simple and the provenance visible.

## 2026-12-11 · Guest-judge candidates must be alive and of a plausible age

**Decision.** The review queue drops a Wikidata candidate for a guest judge if, by its
birth and death dates, the person would have been under 16 or over 100 when the episodes
aired, or had died before they aired (`MIN_AGE`, `MAX_AGE`, `implausible()` in
`tools/review/make_queue.py`). Dates less precise than a year are ignored.

**Why these bounds.** Kalle suggested nobody born before about 1929 (80 before the first
season, 2009). Wikidata's dates for the 783 judges already linked say otherwise: the oldest
were 89 at broadcast (Sandra Milo, Ruta Lee), with Georgia Holt 88 and Cloris Leachman 83 or
84; the youngest 17. So the limits leave margin on both sides. Checked against all 783
linked judges: none would be ruled out. The rule catches the 1870-born nun offered for Marie
Guérin and a basketball player born in 2008 offered for Rokia Bamba.

**Found on the way.** Traci Melchor and Victoria Shakespears are "born 1901" on Wikidata: a
century-precision date ("20th century"), which is why precision is checked.

**Not done.** Rules by occupation (a nun can't judge) would be ad hoc; the age rule covers
the cases seen so far.

## 2026-12-11 · The fan wiki as a source; Miss Congeniality voted after the season counts

**Decision.** The RuPaul's Drag Race fan wiki (rupaulsdragrace.fandom.com, read through its
API with a generic user agent) is a source for review research, cited by URL in each
answer's note. A Miss Congeniality voted by the season's own queens counts even when it was
announced after the season (Holland 1, Ma'Ma Queen: Kalle's answer; Canada 1, Tynomi Banks:
not acknowledged by the show's accounts, counted the same way). A title given by anyone
else does not (UK 3: Anubis, a PopBuzz poll). UK 1 and 2: none, as the fan wiki says.

**Consequence.** Both seasons are in the casting model; its numbers shift a little (docs
updated). Eleven seasons are still unknown after Wikipedia in eight languages and the fan
wiki: blank, "not recorded".

## 2026-12-11 · Spelling variants as review candidates

**Decision.** For guest judges and lip sync artists without a Wikidata item, the review
queue also runs Wikidata's fuzzy full-text search ("Name~") and offers a person whose
label is a near spelling of the name: same number of words, at least 90 % alike
(`close()` in `tools/review/make_queue.py`). They are marked "≈ spelled …", come after exact
matches, pass the same age rule, and are never linked without an answer. Items described as
researchers or scientists (bulk imports) are never offered for a judge.

**Why.** English Wikipedia spells Luca Tommassini "Tomassini"; the prefix search only found
a businessman. At 85 % the fuzzy search offered three wrong people (Nicholas Hubbard for
Nicholas Huchard and the like); at 90 % none of those, while Tomassini/Tommassini is 97 %.

## 2026-12-11 · Kalle's Miss Congeniality answers from the app

Down Under 1: Anita Wigl'it, voted by her fellow queens on *Drag Race Yearbook* (June 2021),
counted under the "voted by the season's own queens" rule. The Switch 2, Down Under 2–4,
UK 4 and 5, Sweden 1 and Brazil 2: none (unofficial fan or magazine titles not counted).
Canada 7 (still airing) skipped. UK vs the World 1: a three-way tie, Cheryl Hole, Janey Jacké
and Jujubee, voted by their castmates on *Drag Race Yearbook*, not on the show; recorded as a
tie at Kalle's request, the answer's note saying it was a Yearbook vote (a Miss
Congeniality answer may name several queens: "id1,id2,id3"). Kalle's notes cite Google AI summaries; they are kept as given.

## 2026-12-11 · A footnote for Miss Congeniality given off the show

**Decision.** Seasons whose Miss Congeniality was voted off the show (after the season, on
*Drag Race Yearbook*, or never broadcast: Holland 1, Canada 1, Down Under 1, UK vs the World
1, Down Under vs the World 1) carry `seasons.miss_congeniality_note`, from a new `notes`
section of `errata.yml`. The site shows a "†" after the name (season tiles, the queens
table's badge, the franchise table) and the note in words below, not only on hover, so it
works on phones. The build warns if an answer sets a Miss Congeniality and no note exists.

## 2026-12-11 · "The show over time": filters and trend lines

**Decision.** The chart can show or hide each format, narrow to one franchise (those with
at least two seasons), and draw straight-line trends per format (least squares on the
premiere date, with the 95% band of the fitted line) and/or the yearly average. Trend lines
are on by default; the yearly average, formerly always shown, is now a toggle. Below the
chart, each trend in words: its value at the first and last season. A trend whose slope is
not clearly different from zero (|slope| under t × its standard error) is dashed and
called "a flat line fits about as well". No trend for under four seasons or under about
two years of spread. All in the browser (`web/js/overview.js`); parameters `tf`, `tfr`, `tl`.

**Why straight lines.** A trend line here is a description, not a model; a straight line
with its band is easy to read and honest about how little twelve years of a few seasons a
year can say. Smoothers (LOESS) would chase single seasons.

## 2026-12-11 · Charts on touchscreens

**Decision.** Tooltips work by tap: in `drTip` (shared by every chart), a touch on a mark
shows its tip, which stays until a tap elsewhere; marks that open a page (`tip.go`) do so on
the second tap, and the tip says "Tap again to …". With a mouse nothing changes. Charts
don't select text or show the long-press menu (`user-select: none`, `-webkit-touch-callout:
none`). The trend chart's dots get invisible 22 px hit areas.

**How it was checked.** Playwright with an emulated phone (touch) and a desktop (mouse):
first tap shows the tip, a tap on empty space closes it, a second tap opens the season, the
track grid's cells show tips; mouse hover and click as before.

## 2026-12-11 · On phones, table links open a summary sheet first

**Decision.** On touchscreens (`(hover: none) and (pointer: coarse)`), a season, queen or
franchise link in a table or a records list opens a sheet at the bottom of the screen: a
short summary (season: dates, winner, runner-up, Miss Congeniality with its footnote,
size; queen: seasons, best placing, wins, lip syncs; franchise: seasons, queens, latest
winner) and a large "Open …" button, plus Close (or a tap outside). With a mouse, links go
straight to the page. Summaries come from the loaded, spoiler-filtered data; with nothing
to summarise the link is followed. Tested with Playwright (phone and desktop emulation).

**Why.** In a dense table a tap meant to scroll or read often lands on a link; the sheet
makes that harmless and shows the essentials without leaving the page.

## 2026-12-11 · Networks: degrees of separation, the franchise web, a queen's lip sync web

**Decision.** Three network views, all computed in the page from the spoiler-filtered
`career_seasons` (cast rows only) and `lipsyncs`, so no new export:

1. *Degrees of separation* (Overview): two queens are one step apart if they were cast in
   the same season; a breadth-first search gives the shortest chain. It opens on the two
   queens furthest apart, and a footnote gives the network's shape: how many queens are
   linked, the average separation, and which seasons no returning queen links to the rest.
2. *How the franchises connect* (Overview): one dot per franchise (sized by its queens,
   coloured by format), a line where franchises share queens (width by count). A seeded
   force layout (`d3.randomLcg(7)`), so it looks the same on every visit; labels that collide
   try other sides and are hidden if none is free (the tooltip still names every dot).
3. *Her lip sync web* (Queens tab): her opponents around her, an arrow from winner to loser
   (thicker for more lip syncs; grey if they split or tied), and in a faint outer ring the
   queens those opponents faced.

**Options considered.** One force graph of every queen or every lip sync: a hairball, mostly
separate per-season clusters, and unreadable on a phone. Shared guest judges or songs as
networks: too few are shared across franchises to be more than a list.

**Choices worth a paragraph.** A lip sync link is drawn only between a winner and a loser, or
between two queens who tied; the two winners (or two losers) of a three-way lip sync didn't
beat each other, so they get no link. Separation counts any shared season, All Stars and
versus seasons included: those are what connect the franchises at all.

## 2026-12-11 · Lip sync web: a deeper red when the loss sent her home

**Decision.** In a queen's lip sync web, an opponent she never beat is drawn in a deeper red
(`--dr-sent-home`: #8e1416 on light, #b81f22 on dark) with an outline ring when one of
those losses eliminated her (`eliminated` in `lipsyncs`); other losses stay the usual red.
The tooltip says "she lost and was sent home". Lip syncs for your legacy on All Stars, and
other losses that don't eliminate, stay plain red.

**Why.** Kalle's suggestion: being sent home is a worse loss than losing a lip sync that
doesn't eliminate. The ring is there because a deep red is hard to see on the dark
background, and so the difference doesn't rest on colour alone.

## 2026-12-11 · A festive look, and the title "The Werkroom: Drag Race in Data"

**Decision.** Kalle asked for more festive colours ("it is a page about drag after all"):
hot pink and royal violet as accents with gold, a soft blush page in light mode and a deep
plum night in dark mode, a pride gradient under the top bar and above the footer, gradient
accents on tiles, the selected tab and buttons, a sparkle in the brand and favicon, and
Abril Fatface (a fashion-magazine Didone, SIL Open Font License, self-hosted in
`web/vendor/fonts/` with its licence) for headings and tile values.

The chart palette changed with it, but stayed validated (dataviz validator: lightness
band, chroma, adjacent colour-blind separation, normal-vision separation, contrast; light
against #ffffff, dark against #1b1320): violet, pink, gold, teal, orange, blue, plum, green.
Series 1, the "good" colour (a challenge win, a won lip sync), is violet rather than pink, so
it stays far from the red used for eliminations. The returns chart now colours All Stars
and versus as the format chart does (pink, gold), with blue for "both" (checked as a
triple). Buttons with white text use a deeper pink (#d4246f, 4.9:1), not the chart pink
(4.4:1).

The title is now "The Werkroom: Drag Race in Data" everywhere (page, citation, Zenodo, CSVW,
downloads), and the Overview heading shows it in full.

**Addendum (same day): shimmering metals.** Kalle asked for a shimmer on gold and other
metals. Gold, silver and bronze are metallic gradients (`--dr-metal-*`) with a light band
that sweeps across and then rests (`dr-sheen`), on decoration only: the brand's sparkle,
the heading underlines, and medal tiles, which `drTiles` dresses through an optional third
item: the season's winner (gold) and runner-up (silver), a queen's titles (gold) and her best
placement (gold, silver or bronze for 1st–3rd). With "reduce motion" set, nothing moves.
Data marks don't shimmer: a moving fill would pull the eye from the values.

## 2026-12-11 · Queens' faces, from Wikimedia Commons, with their credits

**Decision.** Kalle asked for queens' faces in little circles. Each queen's Wikidata item
may name a picture (P18) on Wikimedia Commons; the build looks these up (`wikidata.images()`,
cached weekly) with a 250 px thumbnail, the author and the licence, into a new table
`queen_images` (390 queens; all freely licensed, mostly CC BY 2.0 and CC BY-SA 4.0: see
`report.json` `queen_image_licenses`). The site shows them in circles: large on her page,
with a credit line (author, licence, file page), and small in the lip sync web, the
degrees-of-separation chain and the phone popup, each with the credit in its tooltip.
Winners get a shimmering gold ring; queens without a picture get their initials.

**Options considered.** Hosting copies of the images in the repo (no: they're not ours to
relicense, and the dataset is CC BY-SA while many photos are CC BY or other licences); face
crops from a face detector (no: heavy, and cropping is a modification some licences ask to be
noted); the fan wiki's images (no: mostly screenshots of copyrighted TV, not freely licensed).

**Why this way.** The thumbnails are served by Wikimedia itself (hotlinking thumbnails is
allowed and expected), so the repo holds only links and credits. Attribution: CC licences
ask for credit "reasonable to the medium"; the full credit is on the queen's page and in
every picture's tooltip, and the footer says where photos come from. A Commons author given
only as a web address (often a Flickr profile) is shown as its user name, linked. Tracking
parameters Commons adds to thumbnail URLs are dropped. The circle crops to the upper part of
the picture (`object-position: 50% 18%`), where faces usually are in full-length runway photos.

## 2026-12-11 · A theme button: Auto, Light, Dark

**Decision.** A button in the top bar cycles Auto (follow the device) → Light → Dark; the
choice is kept in this browser (`localStorage` "dr-theme"; Auto is the default and is stored
as nothing). A small script in `<head>` sets `data-theme` on `<html>` before the page is
drawn, so there's no flash of the wrong theme, and follows the device while on Auto. The dark
tokens moved from a `prefers-color-scheme` media query to `:root[data-theme="dark"]`, so
there is one copy of them; runtime.js re-reads the chart colours and redraws on
`dr-themechange`. On phones the button shows only its icon.

**Why.** Kalle asked for a switcher. Without JavaScript the page stays light, but the
dashboard needs JavaScript for everything else anyway.

## 2026-12-11 · "Every winner" gallery; joint winners named in the seasons export

**Decision.** The Overview gets a gallery of every crowned queen (faces in gold rings, newest
first, the newest 18 with a button for all), read from `season_records` so All Stars 4's two
winners both appear. Building it showed that `web/data/seasons.json` had no winner for All
Stars 4 (its `winner_queen_id` is null because two queens won), so its season page said
"Still airing". The export now names joint winners ("Monét X Change, Trinity the Tuck");
`winner_id` stays null for them, as in the `seasons` table. Short season tags ("US 6", "UK vs
the World 1") now come from one shared helper (`drFranchiseShort`, `drSeasonTag`).
## 2026-12-11 · A share card (og:image)

**Decision.** Links to the site now show a 1200×630 preview card (`web/og.png`, with Open
Graph and Twitter tags): the title in Abril Fatface, the pride stripe, a gold sparkle and a
one-line description. It has no numbers (so it never goes stale) and no photos (which would
need credits a preview can't carry). Its source is `tools/share-card/card.html`; re-render
with `tools/share-card/render.py`.
## 2026-12-11 · Accessibility check: axe, plus contrast computed by hand

**What was checked.** axe-core (4.14) on every tab in light and dark mode: no violations. axe
can't measure contrast over the page's background glow (a gradient), so contrast was computed
for every text colour on every background (page, glow at its strongest, panel, popover).
Body text, muted text and links pass 4.5:1 everywhere (muted on the light glow is the
lowest, 4.52). The gradient text did not: in dark mode the brand (pink 3.95, violet 3.52) and
the end of the page titles (violet 2.98 on the glow) fell short.

**Decision.** Text gradients get their own tokens, `--dr-ink-accent` and `--dr-ink-accent-2`
(light #b81d5f / #6d33d9, dark #ff5fa8 / #b48cff), all at least 5:1 on the glow; the button
accent stays as it was (white text on it is 4.9:1).

**Left as is.** Chart marks respond to pointer and touch, not the keyboard; every chart has
a text description (aria-label) and most have a table or text list beside them.
## 2026-12-11 · Photos for queens Wikidata has none for: picked by hand from Commons

**Decision.** 412 queens have no picture on Wikidata. For those with their own category on
Wikimedia Commons (a subcategory of a franchise's "contestants" category, or a category of
her exact name filed under drag queens or Drag Race; photos also one level down, as they're
often filed by event), the review app shows up to 8 photos (kind `queen_photo`, 38 queens
now), and Kalle picks one or "none". The build looks up the chosen file's thumbnail, author
and licence (`wikidata.files()`, cached weekly) and adds it to `queen_images` with
`source = "reviewed"`; Wikidata's picture always wins when there is one.

**Options considered.** Picking automatically (the first file, or the largest): no, a
category holds crowd shots, out-of-drag photos and other people, and a wrong face on a
queen's page is worse than none. Adding the picks to Wikidata (P18): that's an edit to a
shared database, for Kalle to choose to do, not something the build should do. Matching
categories by name alone: half the hits were other things (Category:Milan, Category:Gravy).

## 2026-12-11 · The selected tab is a pill, not an underline

**Decision.** The selected tab's gradient underline sat 3 px above the pride stripe under the
top bar, so two lines showed. The selected tab is now a soft pink pill (15% accent with a thin
ring; hover a fainter one); the bar keeps its height and the pride stripe is the only line.
## 2026-12-11 · Search queens by description, with rules and not AI

**Decision.** The Queens tab's search box also takes a description: "won 4 challenges and lip
synced to Britney", "runner-up on All Stars", "sent Vanjie home". `web/js/ask-engine.js` reads
it with fixed rules: the text is normalised (number words to digits, "lip-synced" to one
word), the names the data knows are found in it (queens, songs, artists, seasons,
franchises, with aliases such as "UK 2", "AS7", "Down Under"), and phrase patterns around them
become conditions, shown as chips that can be switched off. Words no rule recognises are
reported ("Not understood, so left out: …"), never guessed. A plain name still finds the queen.
The question lives in the URL (`?tab=queens&find=…`), so a search can be shared.

**Options considered.** A language model: no; it would need a server or a key, cost money
per question, and could answer wrongly and confidently. A form of dropdowns: exact, but slow
to use for the way people actually ask. Rules with visible chips keep the typing of a chat and
the honesty of a form: you see exactly what was understood.

**Choices inside it.** A plain number means exactly that many ("won 4 challenges" = 4;
"at least 4" and "4 or more" say otherwise). Counts are summed over the seasons the sentence
names, or over every season. Short or everyday names (the songs "Hot", "Try", "If"; "us" as in
"tell us") count only where the sentence makes them a name ("lip synced to Hot", "on US").
Hidden (spoiler) seasons are left out, as everywhere. `tests/test_ask_engine.py` checks a
dozen questions against the rows directly.

## 2026-12-12 · The search reads "won a lip sync against …" in more forms

**Decision.** "Won a lip sync against X" now also works when X is a first name two to four
queens share ("against Alyssa": Alyssa Edwards or Alyssa Hunter, said so on the chip; such a
name counts only after a word like "against" or "beat", so a bare "Alyssa" is still a name
search), with a count ("won 2 lip syncs against Jujubee"), with several queens ("against A
and B": each one), and with a kind of opponent ("against a winner", "lost to a runner-up":
a queen with that placing in any season). A trailing "in a lip sync" is part of the phrase.

## 2026-12-12 · Short queen names need a queen's context; deploys name scripts by commit

**Decision.** A short one-word name (under six letters, like "Jinkx") is read as a queen after a
word that makes it one ("against", "beat", "to", "by", …) or when it is the whole search; a
short song or artist name still needs a lip sync context ("lip synced to Toxic"). Before, a
short queen name needed the song context too, so "against jinkx" was not understood. "The
winner of UK 1" / "a runner-up of US 5" as an opponent counts that placing in those seasons
only. The deploy adds `?v=<commit>` to every script and stylesheet URL in index.html.

**Why.** Testing the new questions on the live site turned these up. GitHub Pages lets browsers
keep each file for 10 minutes under the same name, so right after a deploy a browser could run
the new page with an old search script; a name per commit keeps page and scripts in step.

## 2026-12-12 · The search answers in a sentence, and ranks, counts and corrects names

**Decision.** The search box takes questions, not only descriptions, and answers first in a
sentence with the queens named as links ("<queen> has the most challenge wins: <n>.
Next: …"; "<n> queens won their season, with no challenge wins: …"). New kinds of question:
superlatives (most/fewest of challenge wins, lip syncs won, lost or in all, times in the
bottom, highs, lows, seasons, franchises, titles; the youngest/oldest; the first/most recent,
by finale date), summed over the seasons the question is about, so "the youngest winner" is
her age the season she won; "how many …"; a fact about one queen ("how many challenges did
Jinkx win?", "where did Bob place?", "how old was Jinkx?"), answered from her seasons with her
card; negation ("never won her season", "didn't make the top 3", "wasn't Miss Congeniality");
titles and repeated places ("won twice", "placed 2nd twice"); the other way round ("who did
Bob send home?", "who did Alyssa lip sync against?"). Ties share a place (#2, #2, #5).

A name nothing else understood is matched against queens' names: one letter off (two for
nine letters or more), or the start of just one queen's full name ("bianca del ri"), and only
when one queen is the closest. The page says what it read ("Read “jinx monsoon” as Jinkx
Monsoon"). A queen's first name of three or four letters ("Bob") is hers when no other queen
has it, after a word that makes it a queen.

**Why.** To feel like asking rather than filtering, while staying fixed rules: the same
question always gets the same answer, the chips still show how it was read and can be
switched off, and the note says it is not AI. The answer sentence is built from the chips'
own wording, so it can't claim more than the rules found.

## 2026-12-12 · The search reads episodes and hometowns

**Decision.** The site gets `data/episodes.json` (title, air date, main challenge, its kind and
the guest judges of each episode), and `season_records` gets the queen's hometown as billed
that season. The search uses them with the per-episode placements it already had
(`track_records`): a kind of challenge ("won Snatch Game", "in the bottom in a Rusical"), an
episode ("went home in episode 3 of UK 2", the premiere, the finale, her first episode), a
guest judge ("won a challenge judged by Lady Gaga"), runs ("won 3 challenges in a row", "back
to back bottoms"; main-challenge wins only, not the crown), lip syncs in an episode, double
shantays and sashays, quitting, disqualification and coming back in the same season, and
"main season" (a country's own show, not All Stars or a versus season). Superlatives can be
counted per season ("the most challenge wins in a single season") and by kind ("won the most
Snatch Games"). A hometown is matched on any of its parts ("from Texas", "from Seattle").
Questions about one queen gain her episodes ("how did Jinkx do in Snatch Game?", "which
challenges did Jinkx win?", "when did Alyssa Edwards go home?"), her hometown, episodes lasted
and times safe.

**Why.** Episode questions are most of what fans ask. The kind of challenge is the build's
keyword heuristic (`dragrace/challenges.py`), so the page says so whenever a question uses
one, and each card names the episodes that were counted, so a misfiled challenge is visible.
Words for kinds of challenge ("snatch") are never read as a queen's nickname.

## 2026-12-12 · The search box suggests questions as you type

**Decision.** The Queens search box drops the browser's datalist of names for its own list
(an ARIA combobox: arrow keys, Enter, Escape, click). As you type it offers queens whose name
starts with it (picking one opens her page) and questions: about a name in the text (a queen,
season, franchise, song, artist, hometown, guest judge or kind of challenge, from fixed
templates), ways to narrow what is typed when it already reads as a question ("… and won the
season", "… on All Stars", "how many queens …"), and general questions containing the words
typed. Each shows how many queens it finds, or "answer"/"ranked". `drAsk.suggest` makes the
list in the engine.

**Why.** A question box only helps if people know what it can answer. Every suggestion is put
through the parser before it is shown, and dropped if any word is not understood or (for a
plain search) it finds no queen, so picking one always gives an answer; the test checks that
for a range of inputs and that the counts match the search.

## 2026-12-12 · Questions to start from in the empty search box

**Decision.** Focusing the empty Queens search box opens the suggestion list under "Try
asking": three fixed questions (the most challenge wins, the youngest winner, Snatch Game and
the crown) and four that change with each visit, picked with a seed the page draws once per
load: one about a winner, one about one of the six most recently finished seasons, one about
a kind of challenge and one general question. They go through the same check as every
suggestion (read in full, with an answer; a queen's episode question only if she had such an
episode).

**Why.** The empty box is where people don't yet know what to ask. A few varied, real
questions show the range better than a fixed list, and the fixed three keep the best ones
always there. The engine takes the seed, so tests can check fixed seeds.

## 2026-12-12 · Random questions, answered, on the Overview

**Decision.** The Overview gets a section "Ask about the queens" before "Every winner": six
questions drawn at random (the same starters as the empty search box, but none fixed: one of
the three standing questions, two about winners, one about a recent season, one about a kind
of challenge, general ones), each shown as a card with the search's written answer, linking to
the full result on the Queens tab; "Other questions" draws new ones, and a box sends your own
question to the Queens tab.

**Why.** The Overview is where most visitors land, and the search sits two tabs away. Showing
answers, not just questions, makes the point at a glance that the data can answer things, and
a fresh draw each visit makes the page worth a second look. The cards reuse the engine
unchanged, so whatever a card says is exactly what the search says.
