-- Candidate only. Immutable diagnostic messages share the existing collector transaction.
CREATE TABLE pipeline_journal (
    event_id text PRIMARY KEY, kind text NOT NULL CHECK (kind IN ('batch','request')),
    request_id text, observed_at timestamptz NOT NULL, cohort_at timestamptz,
    source text, stage text, reason text, counts jsonb,
    CHECK ((kind='batch' AND request_id IS NULL AND source IS NOT NULL AND counts IS NOT NULL)
        OR (kind='request' AND request_id IS NOT NULL AND stage IS NOT NULL AND cohort_at IS NOT NULL))
);
CREATE UNIQUE INDEX pipeline_once ON pipeline_journal(request_id,stage) WHERE kind='request';
CREATE INDEX pipeline_time ON pipeline_journal(observed_at);
CREATE INDEX pipeline_cohort ON pipeline_journal(cohort_at) WHERE kind='request';

-- First proof and subsequent conflict both remain inspectable even when the Beta projection changes.
CREATE TABLE correlation_revisions (
    request_id text NOT NULL, fingerprint text NOT NULL, status text NOT NULL,
    observed_at timestamptz NOT NULL, result jsonb NOT NULL,
    PRIMARY KEY(request_id,fingerprint,status)
);
CREATE INDEX correlation_revision_time ON correlation_revisions(observed_at);

-- Typed, allowlisted projections. IDs are namespaced by record kind. Original evidence
-- is a separate access/retention boundary. These views never claim to contain raw bytes.
CREATE FUNCTION foundation_numeric_fields(data jsonb, allowed text[]) RETURNS jsonb
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT CASE WHEN jsonb_typeof(data)='object' THEN coalesce((
        SELECT jsonb_object_agg(key,value) FROM jsonb_each(data)
        WHERE key=ANY(allowed) AND jsonb_typeof(value) IN ('number','null')
    ),'{}'::jsonb) END
$$;

CREATE VIEW foundation_records_v2 AS
SELECT kind, kind||':'||local_id AS record_id, '2.0'::text AS schema_version,
       observed_at, source, provenance, processing_status,
       CASE WHEN kind IN ('observed_event','ai_observation') THEN 'OBSERVED'
            WHEN kind='correlation_result' AND processing_status='MATCHED' THEN 'VERIFIED_BINDING'
            WHEN kind IN ('execution_result','correlation_result') THEN 'PROCESSING'
            ELSE 'DERIVED' END AS assertion_class, payload
FROM (
    SELECT 'observed_event' AS kind,id::text AS local_id,occurred_at AS observed_at,source,
           'normalized_events/source projection' AS provenance,'OBSERVED' AS processing_status,
           jsonb_build_object('source_schema',schema_version,'raw_ref',NULL,'event_type',event_type) AS payload
    FROM normalized_events
    UNION ALL
    SELECT 'normalized_event',id::text,observed_at,source,'normalized_events/canonical','NORMALIZED',
           jsonb_build_object('source_schema',schema_version,'status_code',status_code,
                 'flow_id',canonical->'flow_id','flow',foundation_numeric_fields(canonical->'flow',
                    ARRAY['duration_seconds','bytes_to_server','bytes_to_client','packets_to_client','packets_to_server']),
                 'query_features',foundation_numeric_fields(canonical->'query_features',
                    ARRAY['length','parameter_count','percent_count','quote_count','operator_count']),
                 'request_bytes',canonical->'request_bytes','response_bytes',canonical->'response_bytes')
    FROM normalized_events
    UNION ALL
    SELECT 'detection_evidence',id::text,occurred_at,source,'security_alerts','RECORDED',
           jsonb_build_object('rule_code',rule_code,'severity',severity,'event_type',event_type)
    FROM security_alerts
    UNION ALL
    SELECT 'correlation_result',request_id,observed_at,'CORRELATOR','request_correlations/current',result->>'status',
           jsonb_build_object('sources',result->'sources','sensor_instance',result->'sensor_instance',
                              'flow_id',result->'flow_id','tx_id',result->'tx_id','late_event',result->'late_event')
    FROM request_correlations
    UNION ALL
    SELECT 'ai_observation',request_id,received_at,'AI','https_research_observations',
           CASE WHEN conflicted THEN 'CONFLICT' ELSE coalesce(observation->>'status','UNKNOWN') END,
           jsonb_build_object('version',observation->'version','score',observation->'score','threshold',observation->'threshold')
    FROM https_research_observations
    UNION ALL
    SELECT 'incident',request_id,observed_at,'HYBRID','hybrid_incidents/current','DERIVED',
           jsonb_build_object('policy_version',policy_version,'correlation_confidence',decision->'correlation_confidence')
    FROM hybrid_incidents
    UNION ALL
    SELECT 'policy_decision',id::text,created_at,'HYBRID','hybrid_decision_audit','RECORDED',
           jsonb_build_object('action',decision->'policy_action','evidence_ids',decision->'evidence_ids')
    FROM hybrid_decision_audit
    UNION ALL
    SELECT 'execution_result',id::text,created_at,'ACTUATOR','firewall_actions',status,
           jsonb_build_object('action',action,'status',status,'alert_id',event_id)
    FROM firewall_actions
) AS typed;
