WITH messages AS (
    SELECT source, counts, observed_at FROM pipeline_journal
    WHERE kind='batch' AND observed_at >= $1 AND observed_at < $2
), by_counter AS (
    SELECT source, key, sum(value::bigint)::bigint AS n
    FROM messages CROSS JOIN LATERAL jsonb_each_text(counts) GROUP BY source,key
), totals AS (
    SELECT coalesce(sum(n) FILTER (WHERE key IN ('accepted','duplicate','conflict','invalid','oversized','late','outside','unknown_leg','withheld')),0) AS received,
           coalesce(sum(n) FILTER (WHERE key IN ('accepted','duplicate','conflict','withheld')),0) AS normalized
    FROM by_counter
), by_source AS (
    SELECT source,jsonb_object_agg(key,n) counts FROM by_counter GROUP BY source
), cohort AS (
    SELECT request_id,
           bool_or(stage='RECEIVED') AS received,
           bool_or(stage='COMPLETE_INPUT') AS complete,
           bool_or(stage='REVOKED') AS revoked,
           max(stage) FILTER (WHERE stage IN ('MATCHED','AMBIGUOUS','MISSING','LATE','ERROR','PRIOR_RESULT')) AS terminal,
           max(reason) FILTER (WHERE stage IN ('MATCHED','AMBIGUOUS','MISSING','LATE','ERROR','PRIOR_RESULT')) AS reason
    FROM pipeline_journal WHERE kind='request' AND cohort_at >= $1 AND cohort_at < $2 AND observed_at < $3
    GROUP BY request_id
), projected_edge AS (
    SELECT DISTINCT request_id FROM normalized_events
    WHERE source='NGINX' AND observed_at >= $1 AND observed_at < $2
      AND canonical->'ai_projection'='true'::jsonb AND request_id IS NOT NULL
), dispositions AS (
    SELECT coalesce(terminal,'PENDING') status,count(*) n FROM cohort WHERE received GROUP BY 1
), reasons AS (
    SELECT reason,count(*) n FROM cohort WHERE received AND reason IS NOT NULL GROUP BY 1
), missing_lua AS (
    SELECT request_id FROM cohort WHERE received AND terminal='MISSING' AND reason='MISSING_LUA'
), shadow_parts AS (
    SELECT m.request_id, count(s.request_id) AS candidates,
           bool_or(s.mismatched OR s.duplicate_count>0 OR s.last_seen>=$3) AS uncertain,
           bool_and(s.proof_present) AS proof, bool_and(s.receipt_present) AS receipt,
           count(n.id) AS http_records
    FROM missing_lua m LEFT JOIN suricata_lua_shadow s
      ON s.request_id=m.request_id AND s.first_seen<$3
    LEFT JOIN normalized_events n ON n.source='SURICATA' AND n.event_type='http_request'
      AND n.source_instance='suricata-'||s.generation AND n.canonical->>'flow_id'=s.flow_id
      AND n.canonical->'suricata_origin'->>'tx_id'=s.tx_id::text AND n.observed_at<$3
    GROUP BY m.request_id
), lua_detail AS (
    SELECT CASE WHEN candidates=0 THEN 'NO_RETAINED_LUA_RECORD'
                WHEN candidates<>1 OR uncertain THEN 'AMBIGUOUS_EVIDENCE'
                WHEN NOT proof AND NOT receipt THEN 'MISSING_PROOF_AND_RECEIPT'
                WHEN NOT proof THEN 'MISSING_REQUEST_PROOF'
                WHEN http_records=1 AND NOT receipt THEN 'HTTP_OBSERVED_RESPONSE_RECEIPT_MISSING'
                WHEN NOT receipt THEN 'MISSING_RESPONSE_RECEIPT_HTTP_UNVERIFIED'
                ELSE 'UNVERIFIED' END AS detail, count(*) AS n
    FROM shadow_parts GROUP BY 1
)
SELECT jsonb_build_object('schema_version','pipeline-window-1','from',$1::timestamptz,'until',$2::timestamptz,
    'as_of',$3::timestamptz,'input_by_source',(SELECT jsonb_object_agg(source,counts) FROM by_source),
    'physical_inputs',(SELECT received FROM totals),'normalized_inputs',(SELECT normalized FROM totals),
    'latest_input_at',(SELECT max(observed_at) FROM messages WHERE counts ?| ARRAY['accepted','duplicate','conflict','invalid','oversized','late','outside','unknown_leg','withheld']),
    'latest_batch_at',(SELECT max(observed_at) FROM messages),
    'edge_receipt_clock', 'normalized_events.observed_at',
    'projected_edge_ids',(SELECT count(*) FROM projected_edge),
    'projected_edge_without_roster',(SELECT count(*) FROM projected_edge e WHERE NOT EXISTS
      (SELECT 1 FROM pipeline_journal j WHERE j.request_id=e.request_id AND j.stage='RECEIVED' AND j.observed_at<$3)),
    'requests',(SELECT count(*) FROM cohort WHERE received),'complete_input',(SELECT count(*) FROM cohort WHERE received AND complete),
    'terminal',(SELECT count(*) FROM cohort WHERE received AND terminal IS NOT NULL),
    'pending',(SELECT count(*) FROM cohort WHERE received AND terminal IS NULL),
    'revocations',(SELECT count(*) FROM cohort WHERE revoked AND received),
    'orphan_stages',(SELECT count(*) FROM cohort WHERE NOT received),
    'dispositions',(SELECT jsonb_object_agg(status,n) FROM dispositions),
    'missing_lua_evidence',coalesce((SELECT jsonb_object_agg(detail,n) FROM lua_detail),'{}'::jsonb),
    'reasons',(SELECT jsonb_object_agg(reason,n) FROM reasons))
