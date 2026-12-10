# Lip sync strength (Bradley–Terry)

Script: `analysis/lipsync_model.py` · output: `output/analysis/lipsync.json` · test:
`tests/test_lipsync_model.py`

```sh
uv run --group analysis python analysis/lipsync_model.py   # ~70 s, ~340 MB peak
```

Every number on this page comes from `lipsync.json` (fit of 2026-12-09 19:31 UTC, after the rebuild that merges split ties in the parser). Re-run the
script and update the page if the data changes.

## The question

Is there such a thing as a strong lip syncer? Do some queens win lip syncs more often
than chance, consistently, across seasons and franchises? And if there is, does it
show up in who wins a season, and can it predict the next lip sync?

## Method

**Bradley–Terry.** Each queen gets a strength θ. When queen *a* lip syncs against
queen *b*, the model says

    logit P(a wins) = θ_a − θ_b + covariates

so a strength difference of 1 means odds of e ≈ 2.7 to 1. Strengths have a Gaussian
prior, θ ~ N(0, σ²): a queen with one lip sync is pulled strongly toward average, a queen
with ten less so. The fit is the posterior mode (MAP, Newton's method with the exact
gradient and Hessian). Uncertainty comes from the Laplace approximation: the inverse
Hessian at the mode is the posterior covariance. No sampling, no random numbers, so
the output is identical on every run.

**How wide is the prior?** σ is not set by hand. It is chosen by empirical Bayes: for a
grid of σ from 0.05 to 1.5 the script computes the Laplace approximation to the marginal
likelihood (how probable the observed results are under that σ, averaged over all
strengths) and keeps the best. This turns out to be the most important result of the
model (see below).

**Covariates** (signed from queen *a*'s side, so they cancel when both queens are alike):

| name | what | why |
|---|---|---|
| `assassin` | +1 if *a* is the lip sync assassin, −1 if *b* is | assassins are picked for being good; do they win more than their rating says? |
| `prev_lipsyncs_elimination` | (earlier lip syncs of *a* this season − those of *b*), in elimination lip syncs | a queen in the bottom for the third time may be judged on her record, not her performance |
| `prev_lipsyncs_other` | the same in every other lip sync (for the win, finale, return, smackdown) | as a control: here repeat appearances mean repeat wins |

**Stakes.** Each lip sync is classed from its column heading (`participant_header`) and
the lip syncers' results that episode: elimination 645, for the win 181, finale 124,
return 49, other 25 (smackdowns and showcase rounds where everyone was safe). I first tried
letting the stakes and the format (main / All Stars / versus) scale how much strength
matters (a multiplier on θ_a − θ_b). That model was not identified: with a tight prior,
the multipliers ran off to 10–140 and the out-of-sample log-loss was worse than a coin
flip. Stakes therefore enter only through the "earlier lip syncs" covariate and the
validation breakdown; format through the validation breakdown.

## Choices and why

**Pairs from multi-queen lip syncs.** Every winner is paired with every loser of the same
lip sync. Winners are not compared with each other (a 2-winner, 1-loser lip sync says
nothing about which winner was better).

**Weights.** Each lip sync carries a total weight of 1, split evenly over its pairs: a
1-vs-3 smackdown gives three pairs of weight 1/3. One performance judged once is one
observation; counting it three times would let smackdown winners run away with the
rankings. 61 lip syncs yield more than one pair. Sensitivity: with every pair weighted 1,
empirical Bayes picks σ = 0.15 instead of 0.05 and ratings correlate 0.97 with the main fit.

**Ties.** A double shantay or double sashay (78 lip syncs) is a pair with outcome ½: the
likelihood term is ½ log p + ½ log(1−p), which is largest when the two queens are equal.
That is what a tie says: neither was better. Dropping ties instead changes ratings very
little (correlation 0.998).

**Ties written as two rows.** An earlier build wrote some ties as two lip syncs with the
same song and queens, once with each queen as winner (for example Honey Mahogany and
Vivienne Pinay's double sashay in US 5, the Monét X Change / Trinity the Tuck co-win in
All Stars 4). The parser now merges rows that share spanning participant and song cells
into one lip sync, so these arrive as proper ties. The model keeps its own merge step as a
guard (a double sashay when both rows name an eliminated queen, else a double shantay);
on the current data it finds none (`meta.merged_split_ties` is empty).

**Left out.** 1,024 of 1,047 lip syncs are used. The rest: 22 `no_result` performances
with nobody to beat (the US 12 and 13 remote finales, Canada 6 episode 1, and solo
performances such as Spain 4's semifinal, where each finalist performed alone) and one
lip sync not yet aired (`ca-07-e04-04`).

**Who is ranked.** All 760 queens who lip synced are in the model; 179 with at least 4
decided lip syncs are ranked (`ranked: true`). With 1–3 lip syncs a queen's rating is
almost all prior; 4 is the smallest number at which a record (for example 4–0) differs
clearly from what a coin would give often, and it keeps the list long enough to include
queens from every large franchise.

**Rating scale.** `rating` is on the log-odds scale of a lip sync where nothing else
differs, centred so that the average of the 760 queens is 0. Its standard error is for
the contrast with that average.

## Results

### 1. Lip sync strength is barely a lasting trait

Empirical Bayes picks the smallest σ on the grid, **0.05**. The marginal likelihood falls
slowly up to σ ≈ 0.3 (−700.9 at 0.05, −702.5 at 0.3) and quickly after (−707.5 at 0.5,
−732.9 at 1.0). In words: the results are best explained if queens differ very little
in a persistent lip sync ability. A queen two prior sds above average would beat an
average queen 52.5% of the time.

So the ratings are tiny and the intervals overlap: **none of the 179 ranked queens has a
95% interval that excludes 0.** The ranking still orders queens by how much better their
results were than expected, so it is worth showing, with that caveat.

| # | queen | rating | 95% interval | lip syncs | W–L–T | seasons |
|---|---|---|---|---|---|---|
| 1 | Ginger Minj | +0.010 | −0.088 to +0.107 | 12 | 10–2–0 | US 7, AS 6, AS 10 |
| 2 | Nearah Nuff | +0.008 | −0.090 to +0.106 | 9 | 7–1–1 | Canada 4, Canada AS 1 |
| 3 | Roxxxy Andrews | +0.008 | −0.090 to +0.106 | 11 | 7–1–3 | US 5, AS 2, AS 5, AS 9 |
| 4 | Soa de Muse | +0.007 | −0.091 to +0.105 | 9 | 7–2–0 | France 1, Global AS 1 |
| 5 | Vanity Vain | +0.007 | −0.091 to +0.104 | 8 | 6–2–0 | Sverige 1, Global AS 1 |
| 6 | Icesis Couture | +0.006 | −0.091 to +0.104 | 5 | 5–0–0 | Canada 2, Canada vs. the World 1 |
| 7 | Juicy Love Dion | +0.006 | −0.092 to +0.103 | 7 | 5–1–1 | US 18 |
| 8 | Mami Watta | +0.006 | −0.092 to +0.104 | 5 | 5–0–0 | France AS 1 |
| 9 | Morphine Love Dion | +0.006 | −0.092 to +0.104 | 8 | 6–2–0 | US 16 |
| 10 | Symone | +0.006 | −0.092 to +0.104 | 7 | 5–0–2 | US 13 |

At the bottom of the ranked list: Plastique Tiara (1–6), Pythia (1–6), Yara Sofia
(0–4–1), Nina West (0–4) and Jimbo (2–6).

For display, the JSON also has `rating_prior_sd_0_5`: the same model with σ fixed at 0.5.
It spreads the ratings (Ginger Minj +0.586, Plastique Tiara −0.451) and keeps the same top
three. Use `rating` for any claim; the wider version only makes the order easier to see.

### 2. Repeat lip syncers go home

The clearest effect in the model is not about any one queen:

| effect | estimate (log-odds) | 95% interval |
|---|---|---|
| each earlier lip sync this season, elimination lip syncs | −0.43 | −0.59 to −0.27 |
| each earlier lip sync this season, other lip syncs | +0.00 | −0.16 to +0.16 |
| lip sync assassin | +0.14 | −0.61 to +0.89 |

In an elimination lip sync, a queen who has already been in the bottom has lower odds of
surviving than her opponent, after allowing for her strength. Raw numbers say the same:
when one queen has lip synced more often that season, she wins only 35% of 327 decided
elimination pairs (41% of 565 pairs over all stakes). In lip syncs for the win, where
repeat appearances mean repeat wins, there is no such effect. The judges look at the
whole track record when they decide who goes home, and a queen who keeps surviving the
bottom eventually runs out of goodwill.

### 3. Assassins win about as often as expected

Lip sync assassins (US All Stars 5, 6 and 8) won 13, lost 11 and tied 3 of 27 decided lip
syncs: 54%, counting ties as halves. Ratings fitted without those lip syncs predicted 50%.
The assassin effect is +0.14 log-odds with a 95% interval of −0.61 to +0.89: 27 lip syncs
cannot tell an assassin bonus from none.

### 4. Strength and placement

Among 754 main-season queens who lip synced, rating and final placement go together
(Spearman 0.46). In a regression of placement (0 = first out, 1 = winner) on challenge wins,
highs and bottoms per episode, adding the rating raises R² from 0.64 to 0.74, and one sd of
rating is worth +0.108 on the placement scale (95% +0.091 to +0.124, standard errors
clustered by season). Season winners average +1.00 sd of rating. In a logistic regression
for winning the season, one sd of rating multiplies the odds by e^1.33 ≈ 3.8 (95% for the
coefficient 0.91 to 1.75).

This is partly mechanical: a queen who loses a lip sync is usually out, so winning lip
syncs is how she reaches a high placement, and the rating is built from the same lip
syncs. Read it as "the lip sync record adds to the challenge record in describing a run",
not as "lip sync skill causes wins". The placement model handles track records properly.

### 5. Validation: time split

Train on the 454 lip syncs from seasons that premiered before 2023 (σ chosen again on those
only: 0.05), test on the 570 lip syncs from seasons that premiered from 2023 on. Log-loss
is weighted so each lip sync counts once; ties count in log-loss as y = ½ but not in accuracy.

| predictor | log-loss | accuracy |
|---|---|---|
| coin flip | 0.6931 | 50.0% |
| better win record before 2023 | 0.6880 | 53.6% |
| better win record so far (updated each air date) | 0.7111 | 47.7% |
| model fitted before 2023 | 0.6922 | 55.8% |
| model fitted before 2023, strengths only | 0.6931 | 52.3% |
| model refitted each air date | 0.6906 | 54.0% |

Everything is within a few points of a coin flip. Most test lip syncs involve a queen in
her first season, about whom nothing is known before she starts. The useful part of the
model is the repeat-lip-sync covariate: with strengths alone, the pre-2023 model is no
better than a coin in log-loss. The "record so far" baseline is *worse* than a coin, for
the reason in section 2: within a season, a good lip sync record mostly means a queen has
been in the bottom a lot. By stake, the updating model does best on elimination lip syncs
(56.7% of 345 pairs); in finales the record so far picks the winner only 39.5% of the time.

Only 14% of test pairs had two queens who had both lip synced before 2023 (mostly All
Stars and versus seasons). On those pairs the pre-2023 record picks the winner 68.9% of
the time (log-loss 0.663) and the pre-2023 model 64.8%. Among veterans there is a lasting
strength signal; it is too small and too rare to move the overall σ.

### 6. The record decides the lip sync (added 2026-12-10)

`analysis/lipsync_extras.py` (output `output/analysis/lipsync_extras.json`) adds one
covariate to this model: the gap between the two queens' track-record scores before that
episode (the win model's score: wins, highs, lows and bottoms so far, weighted; separately
for elimination and other lip syncs). 1,087 pairs have a record for both queens (27, mostly
assassins, don't).

- Raw: in 506 elimination lip syncs between queens with different records, the better
  record won 65% of the time (lip syncs for the win: 52% of 93; finals: 70% of 149).
- In the model, with lip sync strengths allowed for: +0.37 per point of score in
  elimination lip syncs (95% interval +0.25 to +0.49), +0.25 (+0.13 to +0.38) in others.
  One more challenge win than her opponent: about 59% to survive; one bottom fewer: 57%.
- "Repeat lip syncers go home" (section 2) shrinks from −0.43 to −0.15 (−0.33 to +0.04):
  it was mostly the record.
- Held out, on the time split (since 2023, 592 pairs): log loss 0.692 → 0.658, right
  54% → 60% of the time; strength alone is about a coin (0.693).
- The song: only 13 songs were used in at least three decided two-queen lip syncs between
  queens with different records (41 lip syncs). The share won by the better record varies
  between them no more than chance would make it (permutation test, 5,000 shuffles,
  p = 0.37); with so few repeats a song effect would have to be large to show.

So the lip sync is less a test of a lasting lip sync skill than the last step of the
judges' assessment: the queen they have rated higher usually stays.

## For the write-up

- **Lip syncs are close to coin flips, given what the data can see.** The best-supported
  spread of lasting lip sync ability is tiny, and no queen's rating is clearly above
  average. Ginger Minj (10–2 over three seasons) tops the list, but the interval is wide.
- **The bottom wears you down.** Each earlier lip sync in a season cuts the odds of
  surviving the next elimination lip sync by about a third (e^−0.43 ≈ 0.65).
- **Double shantays are going out of fashion.** Ties were 11% of lip syncs in seasons
  from 2009–14 (of 72) and 15% in 2015–18 (of 86), but 7% in 2019–22 (of 296) and 6% in
  2023–26 (of 570). Thailand (21%), Mexico (14%) and Brazil (13%) tie most.
- **RuPaul's own songs dominate.** RuPaul is the most lip-synced artist (72), ahead of Lady
  Gaga (21), Ariana Grande (16), Kylie Minogue (15) and Dua Lipa (14). The most-used
  songs: "Call Me Mother" (8), "Sissy That Walk" (5), then "The Beginning", Deborah Cox's
  "Nobody's Supposed to Be Here" (Hex Hector Dance Mix) and "Born This Way" (4 each).
  84 songs have been used more than once.

## Limits

- **Selection.** Queens enter lip syncs because they did badly (or, in All Stars, well) in
  the challenge. Strength is measured only within that selected group, and the
  repeat-lip-sync effect partly stands in for "the judges' overall view of her", which the
  model does not observe.
- **The result is a judgement, not a measurement.** RuPaul decides lip syncs with the
  season's story in mind. The model measures who *was judged* the winner.
- **Strength is constant over a career.** A queen's rating covers her original season and
  every return. A time-varying model would need far more lip syncs per queen.
- **Pseudo-likelihood.** Fractional weights and half-wins make the likelihood a
  pseudo-likelihood, so the marginal likelihood used to pick σ is approximate. The
  unweighted sensitivity fit picks σ = 0.15; the conclusion (small σ) holds.
- **Stake classes are heuristic**, built from column headings and the episode's results.
  "other" (25 lip syncs) is a mixed bag.
- **Data.** Solo performances (`be-02-e04-04`, `es-01-e03-03`, `es-04-e11-10` to `-13`,
  `fr-02-e06-06`, `us-as-06-e10-14`) were once parsed as ties; they are now `no_result` and
  `meta.dropped_no_pair` is empty. `us-10-e14-14` (Aquaria and
  Eureka, "If") is a genuine tie: both advanced to the final three, as the page's
  "Winner(s)" column confirms.
