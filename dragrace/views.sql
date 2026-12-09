-- Convenience views, created in output/dragrace.duckdb after the tables.

-- One row per queen per competitive episode, with season context.
CREATE VIEW track_records AS
SELECT r.*, s.franchise_id, s.format, s.country, q.name AS queen_name,
       a.final_rank, e.challenge_type, e.air_date
FROM results r
JOIN seasons s USING (season_id)
JOIN queens q USING (queen_id)
LEFT JOIN appearances a USING (season_id, queen_id)
LEFT JOIN episodes e USING (season_id, episode)
WHERE r.placement IN ('win', 'high', 'safe', 'low', 'bottom', 'eliminated');

-- Head-to-head lip sync outcomes: one row per (winner, loser) pair, for Bradley-Terry/Elo.
CREATE VIEW lipsync_pairs AS
SELECT l.lipsync_id, l.season_id, l.episode, l.song, l.artist,
       w.queen_id AS winner_id, o.queen_id AS loser_id
FROM lipsyncs l
JOIN lipsync_participants w ON w.lipsync_id = l.lipsync_id AND w.result = 'won'
JOIN lipsync_participants o ON o.lipsync_id = l.lipsync_id AND o.result = 'lost'
WHERE w.queen_id IS NOT NULL AND o.queen_id IS NOT NULL;

-- Career summary per queen across every franchise.
CREATE VIEW queen_careers AS
SELECT q.queen_id, q.name, q.wiki_title, q.wikidata_qid,
       count(DISTINCT a.season_id) AS n_seasons,
       count(DISTINCT s.franchise_id) AS n_franchises,
       min(a.final_rank) AS best_rank,
       sum(CASE WHEN a.is_winner THEN 1 ELSE 0 END) AS n_titles,
       (SELECT count(*) FROM results r WHERE r.queen_id = q.queen_id AND r.won_challenge) AS challenge_wins,
       (SELECT count(*) FROM results r WHERE r.queen_id = q.queen_id AND r.in_bottom) AS bottoms
FROM queens q
JOIN appearances a USING (queen_id)
JOIN seasons s USING (season_id)
GROUP BY ALL;
