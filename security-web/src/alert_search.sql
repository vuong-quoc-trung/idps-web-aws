WITH clock AS (SELECT LEAST(COALESCE($14::timestamptz, now()), now()) snapshot),
scoped AS NOT MATERIALIZED (
 SELECT a.*, CASE WHEN rule_code IS DISTINCT FROM 'APP-1012' THEN src_ip END AS subject_ip,
        CASE WHEN source='SURICATA' AND suricata_post_proxy AND (
             network_src_ip <<= inet '127.0.0.0/8' OR network_src_ip <<= inet '::ffff:127.0.0.0/104'
             OR network_src_ip = inet '::1') THEN NULL ELSE network_src_ip END AS searchable_network_ip
 FROM security_alerts a
), filtered AS MATERIALIZED (
 SELECT id, id::text AS id_text, occurred_at, source, event_type, host(subject_ip) AS src_ip, host(dest_ip) AS dest_ip,
        host(client_ip) AS client_ip, host(network_src_ip) AS network_src_ip, client_ip_verified, suricata_post_proxy,
        proto, rule_code, rule_name, signature, category, severity, action, evidence, triage_status, triage_version, triage_actor, triage_updated_at
 FROM scoped
 WHERE (NOT $11::boolean OR source <> 'AI_SHADOW')
 AND (source <> 'AI' OR action = 'ALERT')
 AND ($3::text IS NULL OR lower(rule_code) = lower($3) OR rule_name ILIKE '%' || $3 || '%' OR host(subject_ip) ILIKE '%' || $3 || '%' OR host(searchable_network_ip) ILIKE '%' || $3 || '%' OR id=ANY($19::bigint[]))
 AND ($4::smallint IS NULL OR severity = $4)
 AND ($5::timestamptz IS NULL OR occurred_at >= $5)
 AND ($6::timestamptz IS NULL OR occurred_at < $6)
 AND ($12::text IS NULL OR lower(rule_code) = lower($12))
 AND ($13::inet IS NULL OR subject_ip = $13::inet OR searchable_network_ip = $13::inet OR client_ip = $13::inet OR id=ANY($20::bigint[]))
 AND ($14::timestamptz IS NULL OR created_at <= (SELECT snapshot FROM clock))
 AND ($16::inet IS NULL
   OR id=ANY($21::bigint[])
   OR searchable_network_ip = $16::inet
   OR (rule_code IS DISTINCT FROM 'APP-1012' AND client_ip = $16::inet)
   OR (source <> 'SURICATA' AND subject_ip = $16::inet))
 AND ($17::text IS NULL OR source <> $17 OR id <> $18::text::bigint)
 AND ($15::boolean OR $7::text IS NULL OR source = $7
    OR ($7 = 'STUDENT_AUDIT' AND source = 'APPLICATION') OR ($7 = 'AI' AND source = 'AI_SHADOW'))
 AND ($8::text IS NULL OR action = $8)
 AND ($9::text IS NULL OR dest_ip = $9::inet)
 AND ($10::text IS NULL OR triage_status = $10)
), selected AS (
 SELECT * FROM filtered WHERE $7::text IS NULL OR source = $7
   OR ($7='STUDENT_AUDIT' AND source='APPLICATION') OR ($7='AI' AND source='AI_SHADOW')
), page AS (SELECT * FROM selected ORDER BY occurred_at DESC, id DESC LIMIT $1 OFFSET $2),
facets AS (
 SELECT CASE source WHEN 'APPLICATION' THEN 'STUDENT_AUDIT' WHEN 'AI_SHADOW' THEN 'AI' ELSE source END AS source, count(*) AS total
 FROM filtered WHERE $15::boolean GROUP BY 1
)
SELECT jsonb_build_object('total', (SELECT count(*) FROM selected), 'snapshot',(SELECT snapshot FROM clock),
 'source_counts',COALESCE((SELECT jsonb_object_agg(source,total) FROM facets),'{}'::jsonb),
 'items', COALESCE((SELECT jsonb_agg(to_jsonb(p) ORDER BY p.occurred_at DESC,p.id DESC) FROM page p), '[]'::jsonb))
