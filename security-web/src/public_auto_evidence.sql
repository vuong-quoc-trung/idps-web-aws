WITH edge AS MATERIALIZED (
    SELECT * FROM normalized_events
    WHERE source='NGINX' AND request_id=$1
    LIMIT 2
), audit AS MATERIALIZED (
    SELECT client_ip FROM normalized_events
    WHERE source='STUDENT_AUDIT' AND request_id=$1 AND event_type='http_request'
    LIMIT 2
)
SELECT a.id, a.source, a.rule_code, host(e.client_ip) AS ip
FROM edge e
JOIN request_correlations c ON c.request_id=$1
JOIN suricata_lua_shadow s ON s.request_id=$1
    AND s.generation=c.result->>'sensor_instance' AND s.flow_id=c.result->>'flow_id'
    AND s.tx_id::text=c.result->>'tx_id' AND s.proof_present AND s.receipt_present AND NOT s.mismatched
JOIN detector_alert_links l ON (
    (l.link_basis='REQUEST_ID' AND l.request_id=$1 AND l.source_instance=e.source_instance)
    OR (l.link_basis='SENSOR_TRANSACTION' AND (l.request_id IS NULL OR l.request_id=$1)
        AND l.source_instance='suricata-'||s.generation AND l.flow_id=s.flow_id AND l.tx_id=s.tx_id)
)
JOIN security_alerts a ON a.id=l.alert_id AND (
    (a.source='NGINX' AND l.link_basis='REQUEST_ID' AND a.src_ip=e.client_ip
        AND a.event_key=e.event_key||':'||a.rule_code AND a.occurred_at=e.occurred_at)
    OR (a.source='SURICATA' AND l.link_basis='SENSOR_TRANSACTION' AND a.suricata_post_proxy IS TRUE)
)
WHERE (SELECT count(*) FROM edge)=1
    AND (SELECT count(*)=1 AND bool_and(client_ip=e.client_ip) FROM audit)
    AND $1 ~ '^[0-9a-f]{32}$' AND e.source_event_id='r51-main-'||$1 AND e.event_type='http_request'
    AND e.canonical @> '{"observation_leg":"signed","ai_projection":true}'
    AND e.canonical->>'peer_ip'=host(e.client_ip)
    AND c.result @> '{"status":"MATCHED","late_event":false,"basis":"EDGE_RESPONSE_ID_AND_HTTP_CONSISTENCY"}'
    AND a.action='ALERT' AND a.severity=1 AND a.triage_status IN ('NEW','INVESTIGATING')
    AND a.rule_code IS NOT NULL AND ($2::bigint IS NULL OR a.id=$2)
    AND a.occurred_at BETWEEN greatest($3, statement_timestamp()-make_interval(secs=>$4)) AND statement_timestamp()
    AND e.occurred_at BETWEEN greatest($3, statement_timestamp()-make_interval(secs=>$4)) AND statement_timestamp()
ORDER BY a.id
