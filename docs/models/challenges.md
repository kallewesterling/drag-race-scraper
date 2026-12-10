# Strength by kind of challenge: are there specialists?

Script: `analysis/challenge_model.py` · output: `output/analysis/challenges.json` · run with
`uv run --group analysis python analysis/challenge_model.py` (about 10 seconds, ~300 MB, no
randomness). All numbers below come from `challenges.json`.

## Questions

- Is anyone especially good at Snatch Game, or sewing, or acting, beyond being a strong
  queen? Or is "the Snatch Game queen" just the strong queen?
- Does winning a particular kind of challenge predict the crown, beyond the record?

## Data

Every competitive placement in a finished season (main and returning formats; Chile left
out, as in every model): 6,212 placements of 757 queens, 2,332 choice sets. Each episode's
kind is `episodes.challenge_type`, a keyword heuristic (`dragrace/challenges.py`); kinds
with fewer than ~20 episodes (branding, photo shoots, lip sync challenges) and the
unclassified go into "everything else". Seasons still airing are left out, so the career
strengths never include half a season (and never spoil one).

## Method

**G. Career strength plus a strength per kind.** Each episode is a rank-ordered
(Plackett–Luce) logit over its tiers, win > high > safe > low > bottom, as in the episode
model ([simulation.md](simulation.md)). A queen's score in an episode is

    general[queen] + specific[queen, kind of challenge]

with one `general` for her whole career, across seasons and franchises, so her All Stars
Snatch Game counts with her first. Both parts get normal priors centred on 0 (a ridge), and
their spreads are chosen on held-out data: one episode in five (a fixed hash of season and
episode) is held out, and the spreads giving the best held-out log likelihood win
(`selection.grid`: general 0.25 to 1, specific 0 to 0.5). A specific spread of 0 is the
test: if it wins, or nearly, kinds of challenge add nothing beyond general strength.
Approximate 90% intervals come from the diagonal of the penalised information.

**H. Kinds of win and the crown.** For main seasons, the winner model of placement model A
(a conditional logit for the season's winner on smoothed win, high, low and bottom rates
and age) plus one indicator, "won a challenge of this kind", one kind at a time. Its
coefficient is the extra log-odds of winning the season for that kind of win, beyond an
average win.

## Results

**No specialists, as far as the data can tell.** Held out (825 choices): all queens equal,
log likelihood −1546.7; one career strength each, −1532.8; plus a strength per kind,
−1532.7 (`selection`). Career strength is worth 14 log-likelihood units; the kinds of
challenge, 0.1. The chosen specific spread is 0.25, but the fitted specifics are tiny (their
spread across queens is about 0.04 for every kind, `specific_spread`): who does well in one
kind of challenge does about as well in the others.

**The strongest competitors across every franchise** (`general_top`, the site's table): led
by Sharonne (España 2), Cristian Peralta (México 1), Drag Couenne (Belgique 1), Kyran Thrax
(UK 6) and Jane Don't (US 18). Strength is relative to the queens a queen competed against:
it is fairest between queens who met, or met the same queens (All Stars and versus seasons
link the franchises' scales, but only through the queens who came back).

**Kinds of win and the crown** (`crown_by_kind`, main seasons):

| won a… | queens | won the season | beyond the record (95%) |
|---|---|---|---|
| ball | 37 | 32 % | +0.62 (−0.48 to +1.73) |
| Snatch Game | 67 | 27 % | +0.49 (−0.28 to +1.26) |
| makeover | 56 | 29 % | +0.47 (−0.34 to +1.28) |
| roast | 23 | 30 % | +0.26 (−0.88 to +1.40) |
| acting | 61 | 26 % | +0.15 (−0.82 to +1.12) |
| comedy | 39 | 31 % | +0.07 (−0.71 to +0.84) |
| music | 82 | 24 % | +0.02 (−0.85 to +0.90) |
| design | 63 | 19 % | −0.33 (−1.23 to +0.58) |
| Rusical | 40 | 15 % | −0.73 (−1.72 to +0.27) |
| talent show | 27 | 15 % | −1.48 (−2.69 to −0.27) |

A Snatch Game win is not distinguishable from any other win. Only talent shows stand out
(negative: talent show winners won the crown less often than their records suggest), and
with ten tests one such result is about as likely as not by chance.

## For the write-up

The "Snatch Game queen", the "seamstress", the "comedy queen" are stories the edit tells;
the placements say the strong queen is strong across the board. A good paragraph: 14 units
of held-out evidence for a general strength, 0.1 for specialisms.

## Limits

- `challenge_type` is a keyword heuristic: a mislabelled episode blurs the kinds, which
  makes specialisms harder to find. A hand-checked labelling might find some.
- Placements are relative: a queen's strength is measured against her cast, and casts
  differ between franchises and seasons.
- Each queen does few challenges of a kind (often one or two), so a specialism would have
  to be large to show; the test says there is no large one, not that there is none.
- `safe` includes "unknown" (seasons with few recovered critiques look flatter).
