WITH edges AS (
 SELECT request_id, bool_or(canonical @> '{"ai_projection":true}') AS eligible,
        bool_or(canonical->>'observation_leg'='direct') AS direct
 FROM normalized_events WHERE source='NGINX' AND observed_at >= $1 AND observed_at < $2
 AND request_id IS NOT NULL GROUP BY request_id
), data AS (
 SELECT e.*, i.request_id IS NOT NULL AS input_marker, r.request_id IS NOT NULL AS persisted,
 CASE WHEN NOT eligible THEN CASE WHEN direct THEN 'OUT_OF_SCOPE' ELSE 'UNKNOWN_SCOPE' END
      WHEN r.request_id IS NULL THEN 'MISSING'
      WHEN r.conflicted OR r.observation->>'status'='CONFLICT' THEN 'CONFLICT'
      WHEN r.observation->>'status'='INFERENCE_ERROR' THEN 'ERROR'
      WHEN r.observation->>'status'='ABSTAIN' AND (r.observation->>'available_ns')::numeric >
           (r.observation->>'cutoff_ns')::numeric - (r.observation->>'guard_ns')::numeric THEN 'LATE'
      WHEN r.observation->>'status'='ABSTAIN' THEN 'ABSTAIN'
      WHEN r.observation->>'status'='SCORED' THEN CASE WHEN (r.observation->>'score')::numeric >
           (r.observation->>'threshold')::numeric THEN 'ABOVE' ELSE 'BELOW_OR_EQUAL' END
      ELSE 'ERROR' END AS outcome
 FROM edges e LEFT JOIN model_inputs i ON i.request_id=e.request_id AND i.version=$3 AND i.model_sha256=$4
 LEFT JOIN model_receipts r ON e.request_id=r.request_id AND r.version=$3 AND r.model_sha256=$4
)
SELECT jsonb_build_object('from',$1::timestamptz,'until',$2::timestamptz,'as_of',statement_timestamp(),
 'model_version',$3::text,'model_sha256',$4::text,'scope','retained NGINX request IDs by collector receipt time',
 'total_requests',count(*),'eligible',count(*) FILTER(WHERE eligible),'out_of_scope',count(*) FILTER(WHERE outcome='OUT_OF_SCOPE'),
 'unknown_scope',count(*) FILTER(WHERE outcome='UNKNOWN_SCOPE'),
 'input_received',count(*) FILTER(WHERE eligible AND (input_marker OR persisted)),
 'explicit_input',count(*) FILTER(WHERE eligible AND input_marker),'input_without_result',count(*) FILTER(WHERE eligible AND input_marker AND NOT persisted),
 'no_input_evidence',count(*) FILTER(WHERE eligible AND NOT input_marker AND NOT persisted),
 'unobserved_input_reason','No independent pre-inference receipt on Beta',
 'scored',count(*) FILTER(WHERE outcome IN ('ABOVE','BELOW_OR_EQUAL')),
 'above_threshold',count(*) FILTER(WHERE outcome='ABOVE'),'below_or_equal',count(*) FILTER(WHERE outcome='BELOW_OR_EQUAL'),
 'abstain',count(*) FILTER(WHERE outcome='ABSTAIN'),'conflict',count(*) FILTER(WHERE outcome='CONFLICT'),
 'error',count(*) FILTER(WHERE outcome='ERROR'),'missing',count(*) FILTER(WHERE outcome='MISSING'),
 'missing_reason','No persisted receipt for this model at query time','late',count(*) FILTER(WHERE outcome='LATE'),
 'persisted',count(*) FILTER(WHERE eligible AND persisted),'available_through_api',count(*) FILTER(WHERE eligible AND persisted))
FROM data
