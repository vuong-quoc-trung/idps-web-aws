-- f is the precise action, never a nearest-IP or nearest-time match.
LEFT JOIN security_alerts a ON a.id = COALESCE(f.manual_alert_id, f.event_id)
CROSS JOIN LATERAL (
    SELECT jsonb_build_object(
      'actor', f.actor,
      'block_origin', CASE WHEN f.action='BLOCK' THEN
        CASE WHEN f.source IN ('AUTO_PUBLIC','AUTO_POLICY','AUTO') THEN 'AUTO_POLICY'
             WHEN f.source IN ('API','MANUAL','UI') THEN 'MANUAL' END END,
      'alert_id', a.id,
      'alert_source', CASE WHEN a.source='APPLICATION' THEN 'STUDENT_AUDIT'
                           WHEN a.id IS NOT NULL THEN a.source
                           WHEN f.source IN ('API','MANUAL','UI') THEN 'MANUAL' END,
      'rule_code', a.rule_code, 'rule_name', a.rule_name,
      'reason_display', CASE
        WHEN f.source IN ('AUTO_PUBLIC','AUTO_POLICY','AUTO') THEN COALESCE(a.rule_name,'Chính sách chặn tự động')
        WHEN f.source='AUTO_PEER_TEST' THEN 'Kiểm thử nội bộ'
        WHEN f.reason ~* '^[0-9a-f-]{32,64}$' THEN 'Xem chi tiết kỹ thuật'
        ELSE f.reason END
    ) AS context
) ctx
