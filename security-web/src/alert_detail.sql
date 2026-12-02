SELECT jsonb_build_object(
 'alert', to_jsonb(a) || jsonb_build_object('src_ip',CASE WHEN a.rule_code IS DISTINCT FROM 'APP-1012' THEN host(a.src_ip) END,'dest_ip',host(a.dest_ip),'client_ip',host(a.client_ip),'network_src_ip',host(a.network_src_ip)),
 'link', (SELECT jsonb_build_object('basis',link_basis,'request_id',request_id,'flow_id',flow_id,'tx_id',tx_id)
          FROM detector_alert_links WHERE alert_id=a.id),
 'linked_normalized', (SELECT CASE WHEN count(*)=1 THEN jsonb_agg(n.canonical)->0 END
    FROM detector_alert_links l JOIN normalized_events n
      ON n.request_id=l.request_id AND n.source=a.source AND n.source_instance=l.source_instance
    WHERE l.alert_id=a.id AND l.link_basis='REQUEST_ID'),
 'request_binding', (
    SELECT jsonb_build_object('request_id',l.request_id,'flow_id',s.flow_id,'tx_id',s.tx_id::text,
      'sensor_instance',s.generation,'proof_digest',c.result->'proof_sha256',
      'edge',e.rows->0,'audit',u.rows->0,
      'sensor_count',v.observations,'sensor',CASE WHEN v.observations=1 THEN v.rows->0 END)
    FROM detector_alert_links l
    JOIN request_correlations c ON c.request_id=l.request_id
      AND c.result @> '{"status":"MATCHED","late_event":false,"basis":"EDGE_RESPONSE_ID_AND_HTTP_CONSISTENCY"}'
    JOIN suricata_lua_shadow s ON s.generation=c.result->>'sensor_instance'
      AND s.flow_id=c.result->>'flow_id' AND s.tx_id::text=c.result->>'tx_id'
      AND s.request_id=l.request_id AND s.proof_present AND s.receipt_present AND NOT s.mismatched
    JOIN LATERAL (SELECT jsonb_agg(n.canonical) AS rows FROM
      (SELECT canonical FROM normalized_events WHERE request_id=l.request_id AND source='NGINX' LIMIT 2) n
    ) e ON jsonb_array_length(e.rows)=1
    JOIN LATERAL (SELECT jsonb_agg(n.canonical) AS rows FROM
      (SELECT canonical FROM normalized_events WHERE request_id=l.request_id AND source='STUDENT_AUDIT' LIMIT 2) n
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
    WHERE l.alert_id=a.id AND l.link_basis='REQUEST_ID' AND a.source IN ('NGINX','STUDENT_AUDIT')
      AND e.rows->0->>'event_id'='r51-main-'||l.request_id AND e.rows->0 @> '{"ai_projection":true}'
      AND u.rows->0->>'source_instance'='aws-r47'
      AND (CASE WHEN a.source='NGINX' THEN e.rows ELSE u.rows END)->0->>'source_instance'=l.source_instance
 ),
 'rule_id', COALESCE(substring(a.rule_name FROM 'SID ([1-9][0-9]*):'),
   CASE WHEN a.source <> 'SURICATA' THEN a.rule_code END),
 'lua_shadow', (SELECT to_jsonb(s)-'alert_id' FROM suricata_lua_alert_status s WHERE s.alert_id=a.id),
 'suricata_http', COALESCE((
   SELECT jsonb_agg(to_jsonb(h) ORDER BY h.tx_id)
   FROM (
     SELECT l.link_basis AS basis, s.request_id, s.flow_id, s.tx_id,
            host(n.client_ip) AS client_ip, n.http_method, n.uri_path, n.status_code, n.latency_ms,
            c.result->>'status' AS correlation_status, c.result->'sources' AS sources,
            jsonb_pretty(c.result) AS correlation_json, jsonb_pretty(to_jsonb(s)) AS sensor_proof_json
     FROM detector_alert_links l
     JOIN suricata_lua_shadow s ON s.generation = substring(l.source_instance FROM 10)
       AND s.flow_id = l.flow_id
       AND (l.link_basis = 'FLOW_CONTEXT' OR (l.link_basis = 'SENSOR_TRANSACTION' AND l.tx_id = s.tx_id))
       AND (l.request_id IS NULL OR l.request_id = s.request_id)
     JOIN request_correlations c ON c.request_id = s.request_id
       AND c.result->>'status' = 'MATCHED'
       AND c.result->'late_event'='false'::jsonb
       AND c.result->>'sensor_instance' = s.generation
       AND c.result->>'flow_id' = s.flow_id
       AND c.result->>'tx_id' = s.tx_id::text
     JOIN LATERAL (
       SELECT client_ip, http_method, uri_path, status_code, canonical AS edge_event, canonical->'latency_ms' AS latency_ms,
              count(*) OVER () AS observations
       FROM normalized_events
       WHERE request_id = s.request_id AND source = 'NGINX'
     ) n ON n.observations = 1 AND n.edge_event @> '{"ai_projection":true}' AND n.client_ip IS NOT NULL
     WHERE a.source = 'SURICATA' AND l.alert_id = a.id
       AND l.source_instance ~ '^suricata-[a-f0-9]{32}$'
       AND s.proof_present AND s.receipt_present AND NOT s.mismatched
     ORDER BY s.tx_id LIMIT 5
   ) h
 ), '[]'::jsonb),
 'request_analysis', (SELECT jsonb_build_object('request_id',bound.rid,'correlation',c.result,
     'model_version',m.version,'model_status',CASE WHEN m.conflicted THEN 'CONFLICT' ELSE m.observation->>'status' END,
     'score',CASE WHEN NOT m.conflicted THEN m.observation->'score' END,'threshold',m.observation->'threshold',
     'policy_version',h.policy_version,'policy_action',h.decision->'policy_action','policy_reasons',h.decision->'policy_reason',
     'disposition',j.stage,'reason',j.reason)
   FROM (SELECT min(rid) rid FROM (SELECT l.request_id rid FROM detector_alert_links l WHERE l.alert_id=a.id AND l.link_basis='REQUEST_ID' AND a.source<>'SURICATA'
     UNION SELECT c.request_id FROM detector_alert_links l JOIN request_correlations c
       ON c.result->>'sensor_instance'=substring(l.source_instance FROM 10) AND c.result->>'flow_id'=l.flow_id
       AND c.result->>'tx_id'=l.tx_id::text AND c.result->>'status'='MATCHED' AND c.result->'late_event'='false'::jsonb
       AND (l.request_id IS NULL OR l.request_id=c.request_id)
       JOIN suricata_lua_shadow s ON s.generation=c.result->>'sensor_instance'
         AND s.flow_id=l.flow_id AND s.tx_id=l.tx_id AND s.request_id=c.request_id
         AND s.proof_present AND s.receipt_present AND NOT s.mismatched
       WHERE l.alert_id=a.id AND l.link_basis='SENSOR_TRANSACTION' AND l.source_instance ~ '^suricata-[a-f0-9]{32}$') ids HAVING count(DISTINCT rid)=1) bound
   LEFT JOIN request_correlations c ON c.request_id=bound.rid
   LEFT JOIN model_receipts m ON m.request_id=bound.rid AND m.version=$3 AND m.model_sha256=$4
   LEFT JOIN hybrid_incidents h ON h.request_id=bound.rid
   LEFT JOIN LATERAL (SELECT stage,reason FROM pipeline_journal WHERE request_id=bound.rid
      AND stage NOT IN ('RECEIVED','COMPLETE_INPUT') ORDER BY observed_at DESC LIMIT 1) j ON true
   ),
 'triage_history', COALESCE((SELECT jsonb_agg(to_jsonb(h)) FROM (
   SELECT version,previous_status,status,actor,note,created_at FROM alert_triage_history
   WHERE alert_id=a.id ORDER BY version DESC LIMIT 50
 ) h), '[]'::jsonb),
 'related', COALESCE((SELECT jsonb_agg(to_jsonb(r)) FROM (
   SELECT id,occurred_at,rule_name,severity,source FROM security_alerts
   WHERE a.rule_code IS DISTINCT FROM 'APP-1012' AND rule_code IS DISTINCT FROM 'APP-1012'
     AND src_ip = a.src_ip AND id <> a.id AND (NOT $2::boolean OR source <> 'AI_SHADOW') ORDER BY occurred_at DESC,id DESC LIMIT 10
 ) r), '[]'::jsonb),
 'firewall', COALESCE((SELECT jsonb_agg(to_jsonb(f)) FROM (
   SELECT id,host(ip) AS ip,action,status,actor,source,reason,details,created_at,completed_at,expires_at
   FROM firewall_actions WHERE event_id = a.id ORDER BY created_at DESC,id DESC
 ) f), '[]'::jsonb)
) FROM security_alerts a WHERE a.id = $1 AND (NOT $2::boolean OR a.source <> 'AI_SHADOW')
