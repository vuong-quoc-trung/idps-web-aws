SELECT jsonb_agg(n.canonical)
FROM (
 -- The indexed time window bounds the lookup. Generation, flow and transaction establish identity.
 SELECT canonical FROM normalized_events
 WHERE source='SURICATA' AND event_type='http_request'
   AND occurred_at BETWEEN a.occurred_at - interval '5 minutes' AND a.occurred_at + interval '5 minutes'
   AND source_instance=l.source_instance AND canonical->>'flow_id'=l.flow_id
   AND canonical#>>'{suricata_origin,tx_id}'=l.tx_id::text
 LIMIT 2
) n
WHERE l.link_basis='SENSOR_TRANSACTION' AND l.source_instance ~ '^suricata-[a-f0-9]{32}$'
