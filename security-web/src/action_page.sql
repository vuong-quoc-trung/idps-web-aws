SELECT to_jsonb(a) FROM (
    SELECT id,host(ip) ip,action,actor,source,reason,status,details,
           created_at,completed_at,expires_at,event_id
    FROM firewall_actions
    WHERE ($1::bigint IS NULL OR event_id=$1)
      AND ($4::bigint IS NULL OR id<$4)
      AND ($2::timestamptz IS NULL OR (
          action='BLOCK' AND status='SUCCESS'
          AND source IN ('AUTO_PUBLIC','AUTO_POLICY','AUTO')
          AND completed_at >= $2 AND completed_at < $3::timestamptz))
    ORDER BY id DESC LIMIT 100
) a
