WITH edges AS (
 SELECT request_id, min(observed_at) AS first_observed_at, count(*) AS edge_events,
        bool_or(canonical @> '{"ai_projection":true}') AS signed,
        bool_or(canonical @> '{"observation_leg":"signed"}') AS signed_leg,
        bool_or(canonical @> '{"observation_leg":"direct"}') AS direct,
        bool_or(canonical @> '{"observation_leg":"edge_non_api"}') AS non_api
 FROM normalized_events WHERE source='NGINX' AND observed_at >= $1 AND observed_at < $2
 AND ($5::timestamptz IS NULL OR occurred_at >= $5)
 AND request_id IS NOT NULL GROUP BY request_id
), cohorts AS (
 SELECT *,
        ((signed AND NOT direct) OR ($5::timestamptz IS NOT NULL AND direct AND NOT signed AND NOT signed_leg))
       AND NOT non_api AS eligible,
        ((signed OR signed_leg) AND (direct OR non_api)) OR (direct AND non_api) AS scope_conflict
 FROM edges
), data AS (
 SELECT e.*, i.request_id IS NOT NULL AS input_marker, r.request_id IS NOT NULL AS persisted,
        r.observation->>'reason' AS receipt_reason,
 CASE WHEN scope_conflict THEN 'CONFLICT'
      WHEN NOT eligible THEN CASE WHEN direct THEN 'OUTSIDE_SCOPE_DIRECT'
                                  WHEN non_api THEN 'OUTSIDE_SCOPE_NON_API'
                                  ELSE 'UNKNOWN_SCOPE' END
      WHEN r.request_id IS NULL THEN CASE
           WHEN first_observed_at > statement_timestamp() - interval '2 seconds' THEN 'PENDING'
           ELSE 'MISSING' END
      WHEN r.conflicted OR r.observation->>'status'='CONFLICT' THEN 'CONFLICT'
      WHEN r.observation->>'status'='INFERENCE_ERROR' THEN 'ERROR'
      WHEN r.observation->>'status'='ABSTAIN' AND (r.observation->>'available_ns')::numeric >
           (r.observation->>'cutoff_ns')::numeric - (r.observation->>'guard_ns')::numeric THEN 'LATE'
      WHEN r.observation->>'status'='ABSTAIN' THEN 'ABSTAIN'
      WHEN r.observation->>'status'='SCORED' THEN CASE WHEN (r.observation->>'score')::numeric >
           (r.observation->>'threshold')::numeric THEN 'SCORED_ABOVE' ELSE 'SCORED_BELOW_OR_EQUAL' END
      ELSE 'ERROR' END AS outcome
 FROM cohorts e LEFT JOIN model_inputs i ON i.request_id=e.request_id AND i.version=$3 AND i.model_sha256=$4
 LEFT JOIN model_receipts r ON e.request_id=r.request_id AND r.version=$3 AND r.model_sha256=$4
), dispositions AS (
 SELECT outcome,
 CASE WHEN scope_conflict THEN 'CONFLICTING_EDGE_SCOPE'
      WHEN outcome = 'PENDING' THEN 'WITHIN_INGESTION_GRACE'
      WHEN outcome = 'MISSING' THEN CASE WHEN input_marker THEN 'INPUT_RECEIPT_WITHOUT_RESULT' ELSE 'NO_INPUT_OR_RESULT_RECEIPT' END
      WHEN outcome = 'LATE' THEN 'RECEIPT_MISSED_CUTOFF'
      WHEN outcome = 'CONFLICT' THEN 'CONFLICTING_MODEL_RECEIPTS'
      WHEN outcome IN ('ABSTAIN','ERROR') THEN CASE WHEN receipt_reason IN (
         'FRAME_BOUND','INVALID_ENVELOPE','UNSUPPORTED_REQUEST_ENVELOPE','UNVALIDATED_DECODED_UNICODE',
         'FEATURE_CONTRACT_INCOMPLETE','INVALID_PROJECTED_VECTOR','SCORER_ABSTAIN_UNSPECIFIED',
         'SCORER_INFERENCE_ERROR','CLOCK_INVALID','LATE'
      ) THEN receipt_reason ELSE 'LEGACY_REASON_UNAVAILABLE' END
      ELSE NULL END AS reason
 FROM data
)
SELECT jsonb_build_object('from',$1::timestamptz,'until',$2::timestamptz,'as_of',statement_timestamp(),
 'model_version',$3::text,'model_sha256',$4::text,'activation_start',$5::timestamptz,'scope','retained NGINX request IDs by collector receipt time',
 'observed',count(*),'total_requests',count(*),'edge_events',coalesce(sum(edge_events),0),
 'eligible',count(*) FILTER(WHERE eligible),
 'out_of_scope',count(*) FILTER(WHERE outcome IN ('OUTSIDE_SCOPE_DIRECT','OUTSIDE_SCOPE_NON_API')),
 'outside_scope_direct',count(*) FILTER(WHERE outcome='OUTSIDE_SCOPE_DIRECT'),
 'outside_scope_non_api',count(*) FILTER(WHERE outcome='OUTSIDE_SCOPE_NON_API'),
 'unknown_scope',count(*) FILTER(WHERE outcome='UNKNOWN_SCOPE'),
 'scope_conflict',count(*) FILTER(WHERE scope_conflict),
 'pending',count(*) FILTER(WHERE outcome='PENDING'),
 'input_received',count(*) FILTER(WHERE eligible AND (input_marker OR persisted)),
 'explicit_input',count(*) FILTER(WHERE eligible AND input_marker),
 'input_without_result',count(*) FILTER(WHERE eligible AND input_marker AND NOT persisted),
 'no_input_evidence',count(*) FILTER(WHERE eligible AND NOT input_marker AND NOT persisted),
 'unobserved_input_reason','No independent pre-inference receipt on Beta',
 'scored',count(*) FILTER(WHERE outcome IN ('SCORED_ABOVE','SCORED_BELOW_OR_EQUAL')),
 'above_threshold',count(*) FILTER(WHERE outcome='SCORED_ABOVE'),
 'below_or_equal',count(*) FILTER(WHERE outcome='SCORED_BELOW_OR_EQUAL'),
 'abstain',count(*) FILTER(WHERE outcome='ABSTAIN'),
 'conflict',count(*) FILTER(WHERE outcome='CONFLICT'),
 'error',count(*) FILTER(WHERE outcome='ERROR'),'missing',count(*) FILTER(WHERE outcome='MISSING'),
 'missing_reason','No persisted receipt for this model after the ingestion grace window',
 'late',count(*) FILTER(WHERE outcome='LATE'),
 'persisted',count(*) FILTER(WHERE eligible AND persisted),'available_through_api',count(*) FILTER(WHERE eligible AND persisted),
 'reasons',coalesce((SELECT jsonb_agg(to_jsonb(r) ORDER BY r.outcome,r.reason) FROM
    (SELECT outcome,reason,count(*) AS requests FROM dispositions WHERE reason IS NOT NULL GROUP BY outcome,reason) r),'[]'::jsonb))
FROM data
