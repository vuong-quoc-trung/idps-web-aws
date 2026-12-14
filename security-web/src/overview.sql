WITH bounds AS (
    SELECT now() AS until, now() - make_interval(secs => $1::double precision) AS since,
           make_interval(secs => ($1 / $2)::double precision) AS step
), visible AS NOT MATERIALIZED (
    SELECT * FROM security_alerts
    WHERE (NOT $4::boolean OR source <> 'AI_SHADOW') AND (source <> 'AI' OR action = 'ALERT')
), events AS MATERIALIZED (
    SELECT a.*, CASE WHEN a.rule_code IS DISTINCT FROM 'APP-1012' THEN a.src_ip END AS subject_ip
    FROM visible a, bounds b
    WHERE a.occurred_at >= b.since AND a.occurred_at < b.until
), buckets AS (
    SELECT h FROM bounds b, LATERAL generate_series(b.since, b.until - b.step, b.step) h
), trend AS (
    SELECT h AS hour, count(e.id) AS count,
        jsonb_build_object(
          'SURICATA', count(e.id) FILTER (WHERE e.source = 'SURICATA'),
          'NGINX', count(e.id) FILTER (WHERE e.source = 'NGINX'),
          'STUDENT_AUDIT', count(e.id) FILTER (WHERE e.source IN ('STUDENT_AUDIT', 'APPLICATION')),
          'OTHER', count(e.id) FILTER (WHERE e.source NOT IN ('SURICATA', 'NGINX', 'STUDENT_AUDIT', 'APPLICATION'))
        ) AS sources FROM buckets CROSS JOIN bounds b
    LEFT JOIN events e ON e.occurred_at >= h AND e.occurred_at < h + b.step
    GROUP BY h ORDER BY h
), types AS (
    SELECT rule_name AS name, count(*) AS count FROM events
    GROUP BY rule_name ORDER BY count DESC, name LIMIT 8
), sources AS (
    SELECT CASE WHEN source='APPLICATION' THEN 'STUDENT_AUDIT' ELSE source END AS name,
           count(*) AS count FROM events GROUP BY name ORDER BY count DESC, name
), observation_counts AS (
    SELECT source, count(*) AS count FROM normalized_events, bounds b
    WHERE occurred_at >= b.since AND occurred_at < b.until GROUP BY source
), severities AS (
    SELECT severity, count(*) AS count FROM events GROUP BY severity ORDER BY severity
), source_ips AS (
    SELECT host(subject_ip) AS ip,
        CASE WHEN source='SURICATA' AND client_ip_verified IS DISTINCT FROM TRUE THEN 'network' ELSE 'client' END AS ip_kind, count(*) AS count, min(severity) AS severity, max(occurred_at) AS last_seen
    FROM events WHERE subject_ip IS NOT NULL GROUP BY subject_ip, ip_kind ORDER BY count DESC, ip, ip_kind LIMIT 5
), destination_ips AS (
    SELECT host(dest_ip) AS ip, count(*) AS count, min(severity) AS severity, max(occurred_at) AS last_seen
    FROM events WHERE dest_ip IS NOT NULL GROUP BY dest_ip ORDER BY count DESC, ip LIMIT 5
), recent AS (
    SELECT id, occurred_at, source, host(subject_ip) AS src_ip, host(dest_ip) AS dest_ip,
           host(client_ip) AS client_ip, host(network_src_ip) AS network_src_ip, client_ip_verified, suricata_post_proxy,
           rule_name, severity, action, evidence FROM events ORDER BY occurred_at DESC, id DESC LIMIT 10
), jobs AS (
    SELECT status, count(*) AS count FROM firewall_actions, bounds b
    WHERE action = 'BLOCK' AND created_at >= b.since AND created_at < b.until GROUP BY status
)
SELECT jsonb_build_object(
    'alert_updates', jsonb_build_object(
      'watermark', (SELECT COALESCE(max(id), 0) FROM visible),
      'count', (SELECT count(*) FROM visible WHERE id > $3::bigint),
      'severity', (SELECT min(severity) FROM visible WHERE id > $3::bigint),
      'items', COALESCE((SELECT jsonb_agg(to_jsonb(n)) FROM (
        SELECT id, severity FROM visible WHERE id > $3::bigint ORDER BY id DESC LIMIT 100
      ) n), '[]'::jsonb)
    ),
    'from', (SELECT since FROM bounds), 'to', (SELECT until FROM bounds),
    'total_alerts', (SELECT count(*) FROM events),
    'critical_alerts', (SELECT count(*) FROM events WHERE severity = 1),
    'blocked_attacks', (SELECT count(*) FROM firewall_actions f, bounds b
        WHERE f.action='BLOCK' AND f.status='SUCCESS'
          AND f.source IN ('AUTO_PUBLIC','AUTO_POLICY','AUTO')
          AND f.completed_at >= b.since AND f.completed_at < b.until),
    'unique_sources', (SELECT count(DISTINCT (subject_ip, CASE WHEN source='SURICATA' AND client_ip_verified IS DISTINCT FROM TRUE THEN 'network' ELSE 'client' END)) FROM events WHERE subject_ip IS NOT NULL),
    'unknown_destinations', (SELECT count(*) FROM events WHERE dest_ip IS NULL),
    'trend', COALESCE((SELECT jsonb_agg(to_jsonb(t)) FROM trend t), '[]'::jsonb),
    'types', COALESCE((SELECT jsonb_agg(to_jsonb(t)) FROM types t), '[]'::jsonb),
    'sources', COALESCE((SELECT jsonb_agg(to_jsonb(t)) FROM sources t), '[]'::jsonb),
    'observation_counts', COALESCE((SELECT jsonb_object_agg(source,count) FROM observation_counts), '{}'::jsonb),
    'severities', COALESCE((SELECT jsonb_agg(to_jsonb(t)) FROM severities t), '[]'::jsonb),
    'source_ips', COALESCE((SELECT jsonb_agg(to_jsonb(t)) FROM source_ips t), '[]'::jsonb),
    'destination_ips', COALESCE((SELECT jsonb_agg(to_jsonb(t)) FROM destination_ips t), '[]'::jsonb),
    'recent', COALESCE((SELECT jsonb_agg(to_jsonb(t)) FROM recent t), '[]'::jsonb),
    'jobs', COALESCE((SELECT jsonb_agg(to_jsonb(t)) FROM jobs t), '[]'::jsonb)
)
