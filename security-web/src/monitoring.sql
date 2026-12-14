-- One snapshot for facets, count and ordered page. Source records and AI receipts
-- have independent identities even when they refer to the same request.
WITH args AS (
 SELECT $3::timestamptz AS since, $4::timestamptz AS until,
   LEAST(COALESCE($5::timestamptz, now()), now()) AS snapshot,
   $6::text AS source, $7::text AS search, $8::text AS endpoint,
   $9::inet AS ip, $10::text AS rid, $11::text AS method,
   $12::integer AS http_status, $13::text AS role, $14::text AS model,
   $15::text AS digest, $16::text AS inference,
   $17::text AS flow, $18::text AS tx, $19::inet AS same_ip,
   $20::text AS omit_source, $21::text AS omit_ref
), candidates AS MATERIALIZED (
 SELECT e.source, e.id::text AS ref, e.occurred_at,
        NULL::jsonb AS analysis, e.id AS event_id
 FROM /*event_stream*/ normalized_events e CROSS JOIN args a
 WHERE a.inference IS NULL
   AND e.occurred_at >= a.since AND (a.until IS NULL OR e.occurred_at < a.until)
   AND e.observed_at <= a.snapshot
   AND (a.search IS NULL OR strpos(lower(concat_ws(' ', e.event_type, e.uri_path, e.request_id)), lower(a.search)) > 0 OR e.id=ANY($22::bigint[]))
   AND (a.endpoint IS NULL OR strpos(e.uri_path, a.endpoint) > 0)
   AND (a.ip IS NULL OR e.client_ip = a.ip OR e.id=ANY($23::bigint[]))
   AND (a.same_ip IS NULL OR e.client_ip = a.same_ip OR e.id=ANY($24::bigint[])
        OR (CASE WHEN e.source='SURICATA'
                     AND NOT (COALESCE(e.canonical#>>'{suricata_origin,post_proxy}','false')='true'
                              AND (a.same_ip <<= inet '127.0.0.0/8' OR a.same_ip <<= inet '::ffff:127.0.0.0/104'
                                   OR a.same_ip = inet '::1'))
                     AND pg_input_is_valid(e.canonical#>>'{suricata_origin,network_src_ip}', 'inet')
                 THEN (e.canonical#>>'{suricata_origin,network_src_ip}')::inet END) = a.same_ip)
   AND (a.omit_source IS NULL OR (e.source, e.id::text) <> (a.omit_source, a.omit_ref))
   AND (a.rid IS NULL OR e.request_id = a.rid)
   AND (a.method IS NULL OR e.http_method = a.method)
   AND (a.http_status IS NULL OR e.status_code = a.http_status)
   AND (a.role IS NULL OR e.canonical->>'role' = a.role)
   AND (a.flow IS NULL OR e.canonical->>'flow_id' = a.flow)
   AND (a.tx IS NULL OR e.canonical#>>'{suricata_origin,tx_id}' = a.tx)
 UNION ALL
 SELECT 'AI', h.request_id, h.received_at, jsonb_build_object(
   'request_id', h.request_id, 'model_version', h.observation->>'version',
   'status', scored.status, 'late', c.result->'late_event',
   'score', CASE WHEN scored.status='SCORED' THEN h.observation->'score' END,
   'threshold', CASE WHEN scored.status='SCORED' THEN h.observation->'threshold' END,
   'anomalous', CASE WHEN scored.status='SCORED' THEN
        (h.observation->>'score')::double precision > (h.observation->>'threshold')::double precision END,
   'correlation_status', c.result->>'status', 'edge', edge.record
 ), NULL::bigint
 FROM /*receipt_stream*/ https_research_observations h CROSS JOIN args a
 LEFT JOIN request_correlations c USING (request_id)
 CROSS JOIN LATERAL (
   SELECT CASE WHEN h.conflicted OR c.result->>'status'='AMBIGUOUS'
         THEN 'CONFLICT' ELSE h.observation->>'status' END AS status
 ) scored
 LEFT JOIN LATERAL (
   -- Keep request metadata only when the edge observation is unique. That
   -- identifies its provenance, and does not confer verified attribution.
   SELECT (array_agg(n.canonical))[1] AS record,
          (array_agg(n.uri_path))[1] AS uri_path, (array_agg(n.client_ip))[1] AS client_ip,
          (array_agg(n.http_method))[1] AS http_method, (array_agg(n.status_code))[1] AS http_status
   FROM (
     SELECT canonical,uri_path,client_ip,http_method,status_code
     FROM normalized_events WHERE request_id=h.request_id AND source='NGINX'
       AND observed_at <= a.snapshot LIMIT 2
   ) n HAVING count(*)=1
 ) edge ON true
 WHERE a.role IS NULL AND a.flow IS NULL AND a.tx IS NULL
   AND h.received_at >= a.since AND (a.until IS NULL OR h.received_at < a.until)
   AND h.received_at <= a.snapshot
   AND h.observation->>'version'=a.model AND h.observation->>'model_sha256'=a.digest
   AND (a.search IS NULL OR strpos(lower(concat_ws(' ', h.request_id, edge.uri_path, scored.status)), lower(a.search)) > 0)
   AND (a.endpoint IS NULL OR strpos(edge.uri_path, a.endpoint) > 0)
   AND (a.ip IS NULL OR edge.client_ip=a.ip)
   AND (a.same_ip IS NULL OR edge.client_ip=a.same_ip)
   AND (a.omit_source IS NULL OR ('AI', h.request_id) <> (a.omit_source, a.omit_ref))
   AND (a.rid IS NULL OR h.request_id=a.rid)
   AND (a.method IS NULL OR edge.http_method=a.method)
   AND (a.http_status IS NULL OR edge.http_status=a.http_status)
   AND (a.inference IS NULL OR scored.status=a.inference
        OR (a.inference='LATE' AND c.result->'late_event'='true'::jsonb))
), ordered AS (
 SELECT c.* FROM candidates c CROSS JOIN args a WHERE a.source IS NULL OR c.source=a.source
 ORDER BY c.occurred_at DESC, c.source, c.ref DESC LIMIT $1 OFFSET $2
), facets AS (
 SELECT source, count(*) AS total FROM candidates GROUP BY source
)
SELECT jsonb_build_object(
 'snapshot', a.snapshot,
 'total', (SELECT COALESCE(sum(total),0) FROM facets WHERE a.source IS NULL OR source=a.source),
 'source_counts', COALESCE((SELECT jsonb_object_agg(source,total) FROM facets),'{}'::jsonb),
 'items', COALESCE((
   SELECT jsonb_agg(jsonb_build_object('source',o.source,'ref',o.ref,'occurred_at',o.occurred_at,
              'analysis',o.analysis,'event',CASE WHEN e.id IS NOT NULL THEN
              jsonb_build_object('id',e.id,'occurred_at',e.occurred_at,'observed_at',e.observed_at,'canonical',e.canonical) END)
              ORDER BY o.occurred_at DESC,o.source,o.ref DESC)
   FROM ordered o LEFT JOIN normalized_events e ON e.id=o.event_id
 ),'[]'::jsonb)
) FROM args a
