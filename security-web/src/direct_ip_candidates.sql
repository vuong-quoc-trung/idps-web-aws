-- Filter the indexed edge client-IP column, then join normalized request IDs
-- and detector transactions. Final attribution is validated in Rust.
WITH http AS MATERIALIZED (
 SELECT DISTINCT h.id, h.source_instance, h.canonical->>'flow_id' AS flow_id,
        CASE WHEN pg_input_is_valid(h.canonical#>>'{suricata_origin,tx_id}','bigint')
             THEN (h.canonical#>>'{suricata_origin,tx_id}')::bigint END AS tx_id,
        h.occurred_at
 FROM normalized_events e JOIN normalized_events h ON h.request_id=e.request_id
 WHERE e.client_ip=ANY($1::text[]::inet[])
   AND e.source='NGINX' AND e.event_type='http_request' AND e.canonical->>'observation_leg'='direct'
   AND h.source='SURICATA' AND h.event_type='http_request' AND h.canonical->>'observation_leg'='direct'
   AND h.canonical->>'direct_witness_digest' IS NOT NULL
   AND ($2::timestamptz IS NULL OR h.occurred_at >= $2 - interval '5 minutes')
   AND ($3::timestamptz IS NULL OR h.occurred_at < $3 + interval '5 minutes')
), alerts AS MATERIALIZED (
 SELECT DISTINCT a.id, a.event_key
 FROM http h JOIN detector_alert_links l USING (source_instance,flow_id,tx_id)
 JOIN security_alerts a ON a.id=l.alert_id
 WHERE l.link_basis='SENSOR_TRANSACTION' AND a.source='SURICATA'
   AND a.occurred_at BETWEEN h.occurred_at - interval '5 minutes' AND h.occurred_at + interval '5 minutes'
   AND ($2::timestamptz IS NULL OR a.occurred_at >= $2)
   AND ($3::timestamptz IS NULL OR a.occurred_at < $3)
)
SELECT id FROM alerts WHERE NOT $4::boolean
UNION
SELECT id FROM http WHERE $4::boolean
UNION
SELECT n.id FROM alerts a JOIN normalized_events n ON n.event_key=split_part(a.event_key,':',1)
WHERE $4::boolean AND a.event_key=n.event_key||':SURICATA' AND n.source='SURICATA' AND n.event_type='alert'
