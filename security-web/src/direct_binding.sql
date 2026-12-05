WITH detail(value) AS MATERIALIZED (/*ALERT_DETAIL*/)
SELECT value || jsonb_build_object('direct_candidates', (
  SELECT jsonb_build_object(
    'edge', (SELECT jsonb_agg(n.canonical) FROM (
      SELECT canonical FROM normalized_events WHERE request_id = s.rid AND source='NGINX'
        AND event_type='http_request' LIMIT 2
    ) n),
    'audit', (SELECT jsonb_agg(n.canonical) FROM (
      SELECT canonical FROM normalized_events WHERE request_id = s.rid AND source='STUDENT_AUDIT'
        AND event_type='http_request' LIMIT 2
    ) n),
    'sensor_count', (SELECT count(*) FROM (
      SELECT 1 FROM normalized_events WHERE request_id = s.rid AND source='SURICATA'
        AND event_type='http_request' LIMIT 2
    ) n),
    'hybrid', (SELECT jsonb_build_object(
        'request_id',h.request_id,'policy_action',h.decision->'policy_action',
        'policy_reasons',h.decision->'policy_reason','rule_risk',h.decision->'rule_risk_component',
        'updated_at',h.updated_at)
      FROM hybrid_incidents h WHERE h.request_id=s.rid)
  )
  FROM (SELECT value #>> '{sensor_http_candidates,0,request_id}' AS rid) s
  WHERE value #>> '{sensor_http_candidates,0,observation_leg}'='direct'
    AND jsonb_array_length(value->'sensor_http_candidates')=1
    AND value #>> '{sensor_http_candidates,0,direct_witness_digest}' IS NOT NULL
    AND s.rid ~ '^[a-f0-9]{32}$'
)) FROM detail
