-- Counts use only the time range and the active model. Source filtering is
-- applied after counting, so the other three source badges remain visible.
SELECT source, count(*) AS total FROM normalized_events
 WHERE occurred_at >= $3 AND ($4 IS NULL OR occurred_at < $4)
   AND observed_at <= (SELECT snapshot FROM args) GROUP BY source
UNION ALL
SELECT 'AI', count(*) FROM https_research_observations
 WHERE received_at >= $3 AND ($4 IS NULL OR received_at < $4)
   AND received_at <= (SELECT snapshot FROM args)
   AND observation->>'version'=$14 AND observation->>'model_sha256'=$15
 HAVING count(*)>0
