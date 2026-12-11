# Placement: what a track record says about where a queen finishes

Script: `analysis/placement_model.py` · output: `output/analysis/placement.json` · run with
`uv run --group analysis python analysis/placement_model.py` (about two minutes, ~300 MB, no
randomness). All numbers below come from `placement.json`; the "where" column names the key
they come from.

## Questions

- **A.** Given a queen's whole track record, how well can we predict her final placement?
- **B.** Episode by episode, who was the favourite to win, and when did the eventual
  winner become it? Which winners came from furthest behind?
- **C.** Does the HIGH/LOW we recovered from the episode critiques (`results.placement`)
  predict better than the progress-table codes alone (`results.outcome`)?
- **D.** Which main-season queens get cast in All Stars or a versus season later?

## Data and what is left in or out

- **Unit.** A queen-season (`appearances`), with her episode results from `results`.
- **Two families, fitted separately.** *Main* seasons (new queens) and *returning*
  formats (All Stars and versus). Returning formats use points, elimination picks,
  brackets and seasons without eliminations (All Stars 7 and 9), so a "win" or a "bottom"
  there is not the same event. Both families are fitted with the same features, and
  `final_placement.coefficients` are for main seasons (`coefficients_returning` for the other).
- **Left out:** seasons still airing (ca-07, es-06) from all fitting (they get live curves in
  B); Chile (cl-01, cl-02) from all models, because its duel format, returns and lack of
  episode summaries make its record not comparable; queens without a final rank (the
  disqualified, Misua, the mole Raven) from A and D.
- **Result:** 88 seasons fitted (65 main, 23 returning), 1,039 ranked queen-seasons
  (757 main, 250 returning) — `meta`.
- **What counts as the record.** Only competitive placements: win, high, safe, low, bottom
  (a survived bottom). The elimination itself and the finale are *the result*, not the
  record, so they are left out; otherwise the model would just learn that the eliminated
  were in the bottom. `safe` means "safe or unknown" (see SCHEMA.md).

## A. Final placement from the whole record

**Method.** A rank-ordered (exploded, Plackett–Luce) logit: the season's final order is
read as a series of choices — first the winner from everyone, then the runner-up from the
rest, and so on; tied places share a stage. Each queen gets a score from her record, and at
each stage the chance of being picked is her share of the scores. Because every choice is
*within* a season, anything constant for a season (franchise, era, cast size) cancels out;
season context can only enter as interactions. A separate conditional logit for the winner
alone is fitted too.

**Features are rates, not counts.** A count of wins mostly measures how long a queen lasted,
which is the answer itself (ordering by episodes survived gives a Spearman of 0.98 —
`cv.main.baselines.episodes_survived` — but tells us nothing). So the model gets the
*shape* of her record: the share of her competitive episodes she won, placed high, low, or
in the bottom (safe is the reference), shrunk toward her season's rates with 3
pseudo-episodes so a queen out in episode 2 is not credited with a 100 % win rate. Age is
included (standardised; it does nothing).

**Evaluation.** Leave one season out: fit on all other seasons of the family, rank the
held-out season, compare with the true order.

| | main (65 seasons) | returning (23) |
|---|---|---|
| mean Spearman with the true order | 0.470 | 0.410 |
| median Spearman | 0.476 | 0.444 |
| top-scored queen is the winner | 54 % | 43 % |
| winner model: top pick is the winner | 52 % | 43 % |
| winner log loss (uniform guess) | 1.378 (2.444) | 1.699 (2.363) |
| baseline: win rate only, Spearman / top pick | 0.393 / 50 % | 0.419 / 50 % |
| baseline: win rate − bottom rate, Spearman / top pick | 0.344 / 39 % | 0.350 / 41 % |

(`final_placement.cv`; the baselines split credit when queens tie.)

Adding season context as interactions (win rate × premiered 2020 or later, win and bottom
rate × outside the US) did not help: mean Spearman 0.464, winner log loss 1.420
(`cv.main.with_context_interactions`). The main model keeps only the record.

**Coefficients (main seasons).** Log-odds of placing higher per +0.1 in the rate (one more
episode in ten), with 95 % intervals clustered by season:

| feature | estimate | 95 % interval |
|---|---|---|
| win rate | −1.07 | −3.63 to +1.48 | 0.34 |
| high rate | +0.25 | +0.18 to +0.32 |
| low rate | +0.02 | −0.07 to +0.11 |
| bottom rate | −0.19 | −2.65 to +2.26 | 0.82 |
| age (per 6 years) | −0.05 | −0.26 to +0.16 | 0.95 |

So: one more win in ten episodes roughly doubles the odds of finishing above a given rival;
a high is worth about a third of a win. Once *how long she lasted* is taken out, lows and
bottoms barely separate queens — a queen eliminated early with a "clean" safe record does
no better than a late one with several bottoms. For **winning**, though, bottoms do count:
in the winner model, per +0.1 in the rate, wins +1.63 and bottoms −0.53 (lows −0.68 with an
interval just touching zero) — `winner_model_coefficients`, which are per unit of rate.

In returning formats the record matters less (win rate +0.40 per 0.1) and highs add
nothing distinguishable, which fits formats where points and picks, not judges' rankings
alone, decide who goes.

**Where it fails.** Lowest held-out Spearman: it-01 (−0.04), uk-04 (0.02), fr-03 (0.05),
se-01 (0.10), th-02 (0.11) — short seasons or seasons with few recovered critiques
(`per_season`).

## B. Unfolding: who was the favourite when

**Method.** After each episode, a conditional logit over the queens still in the
competition: P(queen *i* wins the season) = exp(score*ᵢ*) / Σ exp(score*ⱼ*), with the score
built from her counts so far of wins, highs, lows and bottoms. Here counts are right: every
remaining queen has had about the same number of episodes. All (season, episode) choice
sets are pooled; standard errors are clustered by season. Each completed season's curve
comes from a model fitted *without* that season; airing seasons use a model fitted on all
completed seasons.

**One model for every format (since 2026-12-10).** Until then B was fitted separately for
main seasons and returning formats, like A and D. `analysis/pooling_check.py` compared,
held out (`output/analysis/pooling.json`): one shared fit beats separate ones for both
(winner log loss per prediction point, uncalibrated: main 1.478 → 1.472, returning
1.664 → 1.592). Returning formats are few (23) and borrow strength from the 65 main
seasons; letting them deviate from the shared weights, however strongly shrunk, only made
them worse (best 1.599). Franchise-specific deviations within a family, shrunk by a normal
prior of spread 0.1 to 1, don't help either (best: main 1.474, returning 1.661). As far as a
track record can show, the franchises and formats judge alike. A and D are still fitted
per family: their features (end-of-run rates, casting) mean different things in returning
formats.

Prediction points are episodes in which a queen still in the competition got a competitive
result and no finale result was given — so reunions and lip-sync smackdowns among
eliminated queens are skipped. A queen who has left gets `null` (and a non-null value again
if she returns).

**Coefficients** (log-odds of winning per extra one, the shared fit;
`unfolding.coefficients.all`):

| | estimate (95% interval) |
|---|---|
| wins | +1.00 (+0.73 to +1.27) |
| highs | +0.16 (−0.13 to +0.44) |
| lows | −0.94 (−1.46 to −0.42) |
| bottoms | −0.82 (−1.16 to −0.47) |

**Calibration (added 2026-12-10).** Held out, the raw model was well calibrated up to
about 70% and overconfident above it: in main seasons, chances of 80–90% (mean 85%) came
true 71% of the time, and 90%+ (mean 94%) 88% of the time (`unfolding.calibration.raw`).
Split by queens left, all of the overconfidence is late in a season (seven or fewer left):
counts grow over a season, so the gaps between queens look bigger than they are.

The published chance multiplies the score by a temperature
τ = exp(*a* + *b* · log(queens left / 8)), the same for every queen at a point, so the
order never changes, only how sure it is. (*a*, *b*) are fitted per season on the *other*
seasons' held-out scores (main seasons), maximising the winners' likelihood. On all main
seasons *a* = 0.14, *b* = 0.70: τ is 1.70 with 14 queens left (sharper: early chances were
slightly too flat), 1.15 with 8, 0.71 with 4 and 0.58 with 3. Held out, main seasons' log
loss falls from 1.472 to 1.464 (per winner row; Brier 0.0919 either way), and the top is
now right: chances of 70–80% came true 83% of the time, 80–90% 80% (`unfolding.calibration`).
For returning seasons no form helped held out, with separate fits (one factor per stage, a
smooth one, a single factor, or main's) or with the shared one (its own temperature, or one
fitted on all seasons: 1.652 → 1.669 and 1.695), so they are left uncalibrated (τ = 1).
The Models tab shows the calibration chart.

**Uncertainty (added 2026-12-10).** Each chance comes with an 80% range from the
coefficients' own uncertainty: 200 draws of the four weights from a normal with the
season-clustered covariance of the model the season's chances came from, pushed through the
same softmax (and temperature); the range is the 10th to 90th percentile
(`p_lo`, `p_hi` in `unfolding.seasons[].queens[]`). The draws come from a small seeded
generator (mulberry32, seed 20261210, Box–Muller), which the browser repeats exactly. Median
width: 3 points over all chances, 10 points where the chance is above 20%
(`unfolding.ranges`). This is the uncertainty of the model's weights, not of the show: a
queen at 30% (22–38%) still loses seven times in ten. It leaves out the temperature's own
uncertainty.

**How good is it?** Held out, the winner's log loss per prediction point is 1.464 in main
seasons (calibrated) against 1.927 for a uniform guess over the remaining queens (returning:
1.592 vs 2.006). How often the favourite is the eventual winner, by quarter of the season
(`unfolding.cv`):

| quarter of the season | 1st | 2nd | 3rd | 4th |
|---|---|---|---|---|
| main | 30 % | 48 % | 52 % | 58 % |
| returning | 34 % | 42 % | 49 % | 64 % |

**When was the winner already the favourite?** `winner_favourite_from` gives, per season,
the first episode from which the eventual winner was the favourite at every later prediction
point up to the finale (`null` if she was not the favourite going into the finale), and
`share_of_season` = that point's position among the season's prediction episodes. In main
seasons the winner was the favourite going into the finale in 40 of 65; for those, she
became the lasting favourite at a median 65 % of the way through, and in 14 seasons by
halfway. Early lockdowns, the favourite from episode 1 on: ca-04, du-04, it-02, th-02,
uk-06. Returning: 15 of 23, median 71 %.

**Biggest comebacks.** Winners with the lowest win probability in the second half of their
season (`unfolding.upsets`):

| winner | season | lowest P(win) | after episode | queens left |
|---|---|---|---|---|
| Trixie Mattel | us-as-03 | 0.7 % | 4 | 6 |
| Nymphia Wind | us-16 | 1.7 % | 12 | 5 |
| Myki Meeks | us-18 | 1.7 % | 10 | 7 |
| Lana Cotta | fr-04 | 2.2 % | 6 | 5 |
| Ginger Minj | us-as-10 | 2.4 % | 6 | 18 |
| Vanessa Van Cartier | nl-02 | 2.4 % | 4 | 6 |
| Violet Chachki | us-07 | 2.7 % | 9 | 6 |
| Priyanka | ca-01 | 3.1 % | 7 | 5 |

(Since 2026-12-10: calibrated, and from the shared fit. Late-season chances are less
extreme than before, so most comebacks look a little less unlikely.)

Trixie Mattel's All Stars 3 is a returning-format case: after episode 4 she had two bottoms
and no win (`results`); she then won twice, and the finalists were picked by a jury of
eliminated queens, something no track record can see.

### Played in the browser: the What if? tab

Model B is small enough to run in a web page. For each season `placement.json` keeps, in
`unfolding.seasons[]`, the coefficients its probabilities came from (`coef`: fitted
without that season, or on all finished seasons for an airing one), its temperature
(`temp`: *a*, *b*), the Cholesky factor of the coefficients' covariance (`chol`, for the
ranges) and every episode's
results coded one character per row (`events`: W/H/S/L/B placements, E out, R returned,
1/2 finale), in the order `season_records` reads them. `web/js/whatif-engine.js` replays
them; `tests/test_whatif_engine.py` checks that, replayed as it happened, it gives the
model's own probabilities for every queen after every episode (6,055 numbers, largest
difference 0.00005, which is rounding), and the same 80% ranges (2,357 compared, every
third point). The tab can also show each queen's chance of reaching the finale or going
home next, from the season simulation ([simulation.md](simulation.md)), played in the
browser for any scenario.

A changed result is the same replay with that row replaced. A queen sent home by a change
stops counting from then on; a queen saved by one stays in, with no further record unless
the reader gives her one. In a branch ("if she goes home next"), everyone else still in
counts as safe. These are statements about the model, not about the show: it knows the
four counts and nothing else.

## C. Does the recovered HIGH/LOW matter?

Both A and B were refitted with `outcome` (the progress-table codes, where HIGH and LOW
survive in only about 100 queen-episodes) instead of `placement` (codes refined with the
episode critiques). Main seasons, held out (`high_low_value`):

| | codes only | with critiques |
|---|---|---|
| A: mean Spearman | 0.394 | 0.470 |
| A: median Spearman | 0.418 | 0.476 |
| A: top pick is the winner | 48 % | 54 % |
| A: winner log loss | 1.624 | 1.378 |
| B: winner log loss per point | 1.569 | 1.478 |
| B: favourite is the winner, 4th quarter | 51 % | 56 % |

The critiques improve the held-out order in 47 of 65 seasons and worsen it in 17 (one tie);
mean gain +0.076 in Spearman, Wilcoxon signed-rank p = 4×10⁻⁶. In the 57 seasons where at
least 10 queen-episodes were turned into high/low by critiques, the gain is +0.083
(p = 8×10⁻⁶).

**For the write-up:** Wikipedia's editors removed HIGH and LOW from the progress tables;
the prose summaries kept them. Recovering them from the prose is worth about a fifth more
rank correlation and a sixth less winner log loss. The data loss was real, and it was
reversible.

## D. All Stars casting

**Unit.** A ranked queen in a completed main season (no Chile). **Target:** she appears in
an All Stars or versus season that premiered after that main season.

**Censoring.** Only main seasons that premiered at least 3 years before the data date
(2026-12-09), so every queen had at least three years in which she could be cast; years of
exposure enter as log(years since premiere). This is rough: recent seasons are still
under-counted, and casts announced but not aired are not in the data.

**Method.** Logistic regression with standard errors clustered by season; evaluated by
leave-one-season-out AUC. 537 queens from 46 seasons, 191 cast (36 %).

| feature | log-odds | 95 % interval | odds ratio |
|---|---|---|---|
| relative placement (0 = winner … 1 = first out) | −2.14 | −2.89 to −1.38 | 0.12 |
| won her season | −2.22 | −3.14 to −1.29 | 0.11 |
| win rate | −1.08 | −3.61 to +1.44 | 0.34 |
| bottom rate | −0.14 | −2.61 to +2.32 | 0.87 |
| Miss Congeniality | +0.62 | −0.05 to +1.29 | 1.86 |
| age (per 6 years) | −0.05 | −0.27 to +0.16 | 0.95 |
| UK (vs. US) | −0.80 | −1.84 to +0.25 | 0.45 |
| Canada (vs. US) | −0.74 | −1.54 to +0.07 | 0.48 |
| other franchise (vs. US) | −1.21 | −2.11 to −0.32 | 0.30 |
| log years since premiere | +0.43 | −0.33 to +1.19 | 1.54 |

Share cast, by placement (`all_stars_casting.cv.cast_share_by_placement`):

| placement | share cast | n |
|---|---|---|
| winner | 15 % | 46 |
| top quarter (not winner) | 56 % | 118 |
| second quarter | 42 % | 114 |
| bottom half | 27 % | 259 |

Held-out AUC 0.72 (placement alone in a linear model: 0.56, because the relation is not
monotone — winners are rarely invited back, near-winners most often). Brier score 0.200 vs
0.229 for the base rate. Miss Congeniality winners were cast 51 % of the time.

**For the write-up:** the best route to All Stars is to *nearly* win. Winners are mostly
done (outside the all-winners seasons and versus formats), and being Miss Congeniality
helps about as much as finishing a quarter of the field higher.

## Limits

- `safe` is "safe or unknown". Seasons with few recovered critiques (br-02, ph-04, fr-as-01,
  us-as-01, us-as-11) look flatter than they were.
- Judges' decisions are not independent draws: storylines, edits and production choices
  (returns, jury votes, public votes) shape outcomes in ways a record cannot see.
- B pools all episodes of a season, so the episode-level fits are a pseudo-likelihood; the
  clustered intervals account for that, the point estimates assume one set of weights fits
  episode 2 and episode 12 alike.
- Returning formats are few (23) and varied; their numbers are rough. B shares its weights
  with main seasons, which helps them held out, but means B can't see what is special about
  a format (points, jury votes, brackets).
- D is right-censored, ignores that queens can turn invitations down, and its franchise
  effects mix "how many returning seasons this franchise has" with casting preference.
- Ties in the final order (shared places, co-winners in All Stars 4) are handled the
  Breslow way: the tied queens are chosen from the same set.
