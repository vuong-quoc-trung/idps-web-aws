SELECT jsonb_build_object('id',a.id,'evidence',a.evidence,'request_id',l.request_id,
                          'receipt',r.observation,'edge',e.canonical)
FROM security_alerts a
JOIN detector_alert_links l ON l.alert_id=a.id
  AND l.link_basis='REQUEST_ID' AND l.source_instance='HTTPS_RESEARCH'
JOIN model_receipts r ON r.request_id=l.request_id AND r.model_sha256=split_part(a.event_key,':',2)
  AND r.version=r.observation->>'version' AND NOT r.conflicted
  AND r.observation @> '{"status":"SCORED","enforcement":false}'
JOIN model_inputs i ON (i.request_id,i.version,i.model_sha256)=(r.request_id,r.version,r.model_sha256)
JOIN LATERAL (
  SELECT ne.*, count(*) OVER () AS edge_count
  FROM normalized_events ne
  WHERE ne.source='NGINX' AND ne.request_id=l.request_id
) e ON e.edge_count=1 AND e.source_event_id='r51-main-'||l.request_id
  AND e.event_type='http_request' AND e.occurred_at=a.occurred_at
  AND e.canonical->>'observation_leg' IN ('signed','direct')
WHERE a.id=ANY($1::bigint[]) AND a.source='AI' AND a.action='ALERT'
  AND a.event_key='https-advisory:'||r.model_sha256||':'||l.request_id
