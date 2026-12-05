-- The caller binds scope.rid. Return one current signed transaction or no row.
    SELECT jsonb_build_object('request_id',c.request_id,'flow_id',s.flow_id,'tx_id',s.tx_id::text,
      'sensor_instance',s.generation,'proof_digest',c.result->'proof_sha256',
      'edge',e.rows->0,'audit',u.rows->0,
      'rules',r.items,'history',x.items,'sensor_count',v.observations,'sensor',CASE WHEN v.observations=1 THEN v.rows->0 END)
    FROM request_correlations c
    JOIN suricata_lua_shadow s ON c.result @> '{"status":"MATCHED","late_event":false,"basis":"EDGE_RESPONSE_ID_AND_HTTP_CONSISTENCY"}'
      AND s.generation=c.result->>'sensor_instance'
      AND s.flow_id=c.result->>'flow_id' AND s.tx_id::text=c.result->>'tx_id'
      AND s.request_id=c.request_id AND s.proof_present AND s.receipt_present AND NOT s.mismatched
    JOIN LATERAL (SELECT jsonb_agg(n.canonical) AS rows FROM
      (SELECT canonical FROM normalized_events WHERE request_id=c.request_id AND source='NGINX' LIMIT 2) n
    ) e ON jsonb_array_length(e.rows)=1
    JOIN LATERAL (SELECT jsonb_agg(n.canonical) AS rows FROM
      (SELECT canonical FROM normalized_events WHERE request_id=c.request_id AND source='STUDENT_AUDIT' LIMIT 2) n
    ) u ON jsonb_array_length(u.rows)=1
    -- Indexed envelope of the correlator's 65 s maximum age and 1 ms clock guard.
    -- Generation and both transaction identifiers are required within that envelope.
    CROSS JOIN LATERAL (
      SELECT count(*) observations,jsonb_agg(n.canonical) AS rows FROM (
        SELECT canonical FROM normalized_events WHERE source='SURICATA' AND event_type='http_request'
          AND occurred_at BETWEEN c.observed_at - interval '66 seconds' AND c.observed_at + interval '1 millisecond'
          AND source_instance='suricata-'||s.generation AND canonical->>'flow_id'=s.flow_id
          AND canonical#>>'{suricata_origin,tx_id}'=s.tx_id::text LIMIT 2
      ) n
    ) v
    CROSS JOIN LATERAL (
      SELECT COALESCE(jsonb_agg(to_jsonb(t) ORDER BY t.id),'[]') items FROM (
        SELECT a.id,a.occurred_at,a.source,a.rule_code,a.severity,l.link_basis AS basis
        FROM detector_alert_links l JOIN security_alerts a ON a.id=l.alert_id
        WHERE (l.request_id=c.request_id AND l.link_basis='REQUEST_ID' AND
           ((a.source='NGINX' AND l.source_instance=e.rows->0->>'source_instance') OR
            (a.source='STUDENT_AUDIT' AND l.source_instance=u.rows->0->>'source_instance')))
          OR (a.source='SURICATA' AND l.link_basis='SENSOR_TRANSACTION' AND
             l.source_instance='suricata-'||s.generation AND l.flow_id=s.flow_id AND l.tx_id=s.tx_id
             AND (l.request_id IS NULL OR l.request_id=c.request_id))
        ORDER BY a.id DESC LIMIT 50
      ) t
    ) r
    CROSS JOIN LATERAL (
      SELECT COALESCE(jsonb_agg(to_jsonb(j) ORDER BY j.id),'[]') items FROM (
        SELECT f.id,f.action,f.status,f.created_at,f.completed_at,f.expires_at
        FROM firewall_actions f WHERE f.id IN (
          SELECT action_id FROM hybrid_proposals WHERE request_id=c.request_id
        ) OR f.event_id IN (SELECT (elem->>'id')::bigint FROM jsonb_array_elements(r.items) elem)
        ORDER BY f.id DESC LIMIT 50
      ) j
    ) x
    WHERE c.request_id=scope.rid AND e.rows->0->>'event_id'='r51-main-'||c.request_id
      AND e.rows->0 @> '{"ai_projection":true}' AND u.rows->0->>'source_instance'='aws-r47'
