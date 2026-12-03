SELECT jsonb_build_object(
 'row_id',a.id,'alert',jsonb_build_object('source',a.source,'evidence',a.evidence),
 'link',jsonb_build_object('basis',l.link_basis,'flow_id',l.flow_id,'tx_id',l.tx_id,'transaction_id_text',l.tx_id::text),
 'sensor_source_instance',l.source_instance,'sensor_http_candidates',(/*SENSOR_HTTP_CANDIDATES*/)
)
FROM security_alerts a JOIN detector_alert_links l ON l.alert_id=a.id
WHERE a.id=ANY($1::bigint[]) AND a.source='SURICATA' AND l.link_basis='SENSOR_TRANSACTION'
