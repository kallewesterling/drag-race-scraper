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
