# Fame and a second chance: Wikipedia and All Stars casting

Script: `analysis/fame_model.py` (after `placement_model.py`) · output:
`output/analysis/fame.json` · cache: `cache/pageviews.json` (refreshed after 30 days) · run
with `uv run --group analysis python analysis/fame_model.py` (network on first run, about a
minute; then seconds). All numbers below come from `fame.json`.

## Question

The casting model ([placement.md](placement.md), D) sees only how a queen did on her
season. Who gets invited back to All Stars or a versus season is also about her career and
her fans. Is there a measure of that, taken before any casting?

## Data and measure

- **Queens:** main-season queens in D (seasons that premiered at least three years before
  the data date, so every queen had time to be cast), with a finale in August 2015 or later
  (pageviews start in July 2015): 434 queens in 39 seasons, 126 later cast.
- **Fame:** views of her English Wikipedia article (`queens.wiki_title`, redirects followed)
  in the 12 full months after her season's finale month, from Wikimedia's pageviews API
  (monthly, `user` agents: no bots). 0 if she had no article then (or has none now).
- **Left out:** 15 queens cast in a returning season that premiered within 15 months of
  their finale: their views in the window would already include the casting news.
- **Not used:** social media followers (Wikidata P8687) are recorded at one recent date,
  after any casting, so they would measure the result as much as the cause. Sitelinks to
  other Wikipedias: the same problem.

## Method

D's logistic regression (placement, won her season, win and bottom rates, Miss
Congeniality, age, franchise, years since), with and without fame, compared leave-one-
season-out on the same queens (AUC and log loss). Fame enters as log10(1 + views), and, to
separate *having* an article from *how much it was read*, as "had an article" plus
log10(views) among those with one (centred).

## Results

| model | held-out AUC | log loss |
|---|---|---|
| record (D's features) | 0.70 | 0.555 |
| record + log views | 0.75 | 0.528 |
| record + had an article | **0.79** | **0.490** |
| record + had an article + views | 0.79 | 0.490 |
| views and years only | 0.69 | 0.552 |

The whole effect is having an article: 122 queens had none in the year after their finale,
and 3% of them were cast again; of those with one, 39%, 40% and 37% by thirds of views
(medians 162, 6,741 and 50,492 views). With the record held equal, an article multiplies
the odds of being cast by 18 (95% interval 6 to 55); among queens with one, a tenfold rise
in views by 0.80 (0.58 to 1.10), i.e. nothing (`article_and_views`).

## For the write-up

What predicts a second chance is not how many people read about a queen but whether, within
a year of her finale, someone thought her notable enough to write a Wikipedia article:
press, a career off the show, a following. A paragraph on what an article stands for, and
on why followers can't be used (measured after the fact), would be good.

## Limits

- Articles that existed in the window and were later deleted or merged are invisible: their
  queens count as "no article then". If deleted articles belonged to queens who were not
  cast (likely: notability is the reason for deletion), the contrast is overstated.
- An article is a proxy, written by Wikipedia editors with their own interests (the
  English-language franchises are better covered).
- 434 queens, 39 seasons: the odds ratio's interval is wide (6 to 55); the direction is
  clear, the size is not.
- Pageviews before July 2015 don't exist, so older seasons are out.
