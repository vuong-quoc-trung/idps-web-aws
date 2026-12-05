WITH fresh AS MATERIALIZED (
    SELECT l.*
    FROM security_alerts a
    JOIN unnest($3::text[], $4::text[]) r(source, code) ON a.source=r.source AND a.rule_code=r.code
    JOIN detector_alert_links l ON l.alert_id=a.id
    WHERE a.occurred_at BETWEEN greatest($1, statement_timestamp()-make_interval(secs=>$2)) AND statement_timestamp()
      AND a.action='ALERT' AND a.severity=1 AND a.triage_status IN ('NEW','INVESTIGATING')
), requests AS (
    SELECT request_id FROM fresh WHERE link_basis='REQUEST_ID'
    UNION SELECT s.request_id FROM fresh l
        JOIN suricata_lua_shadow s ON l.source_instance='suricata-'||s.generation
         AND l.flow_id=s.flow_id AND l.tx_id=s.tx_id AND s.proof_present AND s.receipt_present AND NOT s.mismatched
        WHERE l.link_basis='SENSOR_TRANSACTION'
    UNION SELECT h.request_id FROM normalized_events h
        JOIN fresh l ON l.source_instance=h.source_instance AND l.flow_id=h.canonical->>'flow_id'
          AND l.tx_id::text=h.canonical#>>'{suricata_origin,tx_id}'
        WHERE l.link_basis='SENSOR_TRANSACTION' AND h.source='SURICATA' AND h.event_type='http_request'
          AND h.occurred_at BETWEEN greatest($1, statement_timestamp()-make_interval(secs=>$2)) AND statement_timestamp()
          AND h.canonical->>'observation_leg'='direct'
)
SELECT r.request_id FROM requests r
WHERE r.request_id IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM firewall_actions a WHERE a.source='AUTO_PUBLIC' AND a.reason=r.request_id)
ORDER BY r.request_id
