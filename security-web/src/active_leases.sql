SELECT host(b.ip) AS ip,b.reason,b.blocked_at,b.unblocked_at,b.active,b.expires_at,ctx.context
FROM blocked_ips b
LEFT JOIN LATERAL (
    SELECT * FROM firewall_actions x
    WHERE x.ip=b.ip AND x.action='BLOCK' AND x.status='SUCCESS'
      AND x.expires_at=b.expires_at AND x.source <> 'RESTORE'
    ORDER BY x.completed_at DESC,x.id DESC LIMIT 1
) f ON true
/*context*/
WHERE b.active AND (b.expires_at IS NULL OR b.expires_at>now())
ORDER BY b.blocked_at DESC
