# Episodes and the rest of the season: who reaches the finale, who goes home next

Script: `analysis/season_sim.py` (after `placement_model.py`, whose win model it uses for
the finale) · output: `output/analysis/season_sim.json` · run with
`uv run --group analysis python analysis/season_sim.py` (about 30 seconds, ~300 MB; random
numbers from a fixed seed, so the same data give the same output). All numbers below come
from `season_sim.json`.

## Question

The win model ([placement.md](placement.md), B) answers one question: given the record so
far, who wins? Readers also ask *who goes home next?* and *who makes the finale?* Those need
a model of each episode, and a way to play the rest of a season out.

## Method

**E. Each episode.** A rank-ordered (Plackett–Luce) logit over an episode's tiers: win >
high > safe > low > bottom, the eliminated queen counted in the bottom. The record enters
as rates: wins, highs, lows and bottoms survived so far, each divided by (competitive
episodes so far + 2). Rates, not counts, because an episode's placement depends on how a
queen usually does, not on how long she has lasted; the +2 keeps early episodes from
swinging on one result. Fitted on every prediction episode (the same episodes as the win
model), standard errors clustered by season.

**F. Who goes home from the bottom.** A conditional logit among the bottom queens of each
episode with an elimination: chosen = the one who went home. Same rates.

**S. Simulation.** From any point of a season, each later episode is drawn from E (Gumbel
noise on the scores gives an exact Plackett–Luce ranking), cut into tiers, and the
eliminated are drawn from F's bottom. Tier sizes (`meta.tier_rule`): one winner; a bottom of
*k* + 1 when *k* go home (two when nobody does); up to two highs and two lows from the rest,
half each. Each queen's record is updated as she would be in the data. **How many go home**
in each episode follows the season's real count of queens left after each episode (so
double eliminations, no-elimination episodes and returns happen when they really did); an
airing season, after its last aired episode, loses one queen an episode until its
franchise's usual number of finalists. **The finale** is the win model's calibrated chance
among the finalists, averaged over runs. 4,000 runs per point give P(reaches the finale),
P(goes home in the next episode) and a simulated P(wins).

Fitted per family (main, returning), leave-one-season-out like the win model: each finished
season is simulated with E and F fitted without it.

Using each season's real elimination schedule is a choice: it means the simulation knows,
say, that the next episode has no elimination (then everyone's chance of going home is 0)
or that a returning queen comes back. Without it, the finale chances would be wrong for
every season with an unusual format; with it, the model knows the format but not the
results.

## Coefficients

Per unit of rate (0 to about 1), with 95% intervals (`coefficients`):

| | E: better placement, main | returning | F: goes home from the bottom, main | returning |
|---|---|---|---|---|
| win rate | +0.89 (+0.64 to +1.14) | +0.06 (−0.50 to +0.61) | −3.78 (−5.68 to −1.88) | −3.73 (−7.21 to −0.24) |
| high rate | +0.61 (+0.31 to +0.90) | +0.48 (−0.07 to +1.03) | −0.73 (−2.03 to +0.58) | −0.56 (−3.02 to +1.91) |
| low rate | −0.75 (−1.08 to −0.42) | −1.16 (−2.54 to +0.23) | +1.75 (+0.10 to +3.40) | +1.01 (−1.74 to +3.76) |
| bottom rate | −1.15 (−1.54 to −0.75) | −1.55 (−2.33 to −0.76) | +2.97 (+1.64 to +4.30) | +2.18 (+0.11 to +4.26) |

Two things a blog post could use. In the bottom, a winning record protects: who survives a
lip sync tracks how the judges have rated her so far. That sits well with the lip sync
model, which finds no queen clearly a better lip syncer than the rest; it doesn't say why
(a stronger queen may also lip sync better, or the judges may lean on the record). And in All Stars and versus seasons, a queen's win rate so far says
almost nothing about whether she wins the next episode (+0.06, interval across zero), while
a bad record still predicts more bad weeks. Returning formats are closer to a fresh contest
each week.

## How good is it?

Held out (main seasons; `cv.main`):

| chance of… | log loss | equal chances | Brier | equal chances | predictions |
|---|---|---|---|---|---|
| going home in the next episode | 0.344 | 0.364 | 0.099 | 0.106 | 4,206 |
| reaching the finale | 0.582 | 0.636 | 0.199 | 0.222 | 4,947 |
| winning (simulated) | 0.303 | 0.373 | 0.091 | 0.109 | 4,239 |

"Equal chances" gives every queen left the same chance (queens going home, or finalists,
divided by queens left). The queen the simulation thought likeliest to go home did go home
in 30% of main-season episodes with an elimination, against 14% for one picked at random
(returning: 28% against 14%).

**Calibration.** The finale chances mean what they say through the range: 20–30% came
true 24% of the time, 40–50% 42%, 60–70% 68%, 70–80% 75%; above 80% they are slightly
cautious (84% → 92%). Going-home chances are right up to 30%; above it (173 predictions)
they are a little low (34% → 41%).

**Against the win model.** For the winner, the simulation (0.303) is a little worse than the
win model (0.298) in main seasons, and level with it in returning ones (0.308 both; the win
model shared across formats since 2026-12-10). The site keeps the win model's chance, which is simpler, exact in the browser and
has a range, and uses the simulation for the two new questions.

## In the browser

`web/js/whatif-engine.js` (`simulate`) plays the same simulation for any scenario in the
What if? tab (2,000 runs). `whatif.json` carries each season's E and F weights (`ep`, `el`)
and its schedule (`targets`: queens left after each prediction episode). The browser uses
its own random numbers, so the two agree within simulation noise: `tests/test_whatif_engine.py`
compares about 2,000 chances (every seventh point, 4,000 runs each): mean absolute
difference 0.006, average signed difference 0.0000, largest 0.034.

## Limits

- The tiers are a rule, not data: the real numbers of highs and lows vary by season and
  franchise, and "safe" includes "unknown" (see SCHEMA.md). Highs and lows only matter
  through the record they build.
- Elimination ignores the lip sync itself (song, opponent); F only sees the records.
- Knowing the real schedule is a choice (see Method).
- Production decisions (returns, twists, double shantays) are only there when they really
  happened, and never as surprises.
