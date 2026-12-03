SELECT jsonb_build_object(
 'row_id',a.id,'alert',jsonb_build_object('source',a.source,'evidence',COALESCE(link.evidence,a.canonical::text)),
 'link',jsonb_build_object('basis',l.link_basis,'flow_id',l.flow_id,'tx_id',l.tx_id,'transaction_id_text',l.tx_id::text),
 'sensor_source_instance',l.source_instance,'sensor_http_candidates',(/*SENSOR_HTTP_CANDIDATES*/)
)
FROM normalized_events a
LEFT JOIN LATERAL (
 -- Native alert snapshots identify their normalized row by the original ingest key.
 SELECT h.evidence,d.source_instance,d.flow_id,d.tx_id,d.link_basis
 FROM security_alerts h JOIN detector_alert_links d ON d.alert_id=h.id
 WHERE h.event_key=a.event_key||':SURICATA' AND h.source='SURICATA' AND a.event_type='alert'
) link ON true
CROSS JOIN LATERAL (
 SELECT link.source_instance,link.flow_id,link.tx_id,link.link_basis WHERE link.link_basis='SENSOR_TRANSACTION'
 UNION ALL
 SELECT a.source_instance,a.canonical->>'flow_id',
        CASE WHEN pg_input_is_valid(a.canonical#>>'{suricata_origin,tx_id}','bigint')
             THEN (a.canonical#>>'{suricata_origin,tx_id}')::bigint END,'SENSOR_TRANSACTION'
 WHERE a.event_type='http_request' AND a.canonical->>'observation_leg'='direct'
) l
WHERE a.id=ANY($1::bigint[]) AND a.source='SURICATA'
