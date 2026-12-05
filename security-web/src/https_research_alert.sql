WITH edge AS MATERIALIZED (
    SELECT occurred_at, ($6::timestamptz IS NULL OR occurred_at >= $6)
           AND event_type='http_request'
           AND source_event_id='r51-main-'||$1
           AND (canonical @> '{"observation_leg":"signed","ai_projection":true}'
             OR ($6::timestamptz IS NOT NULL AND canonical @> '{"observation_leg":"direct"}')) AS eligible
    FROM normalized_events
    WHERE request_id=$1 AND source='NGINX'
    LIMIT 2
), receipt AS MATERIALIZED (
    SELECT r.observation, r.conflicted
    FROM model_receipts r
    WHERE r.request_id=$1 AND r.version=$2 AND r.model_sha256=$3
), withdrawal AS (
    UPDATE security_alerts
    SET action='WITHDRAWN'
    WHERE event_key=$4 AND source='AI' AND action='ALERT'
      AND (EXISTS (SELECT 1 FROM receipt WHERE conflicted)
           OR (SELECT count(*) FROM edge)>1)
    RETURNING id
), published AS (
    INSERT INTO security_alerts
        (occurred_at,source,event_type,rule_name,category,severity,action,evidence,event_key)
    SELECT e.occurred_at,'AI','ai_observation','AI: HTTPS advisory score above threshold',
           'AI advisory',3,'ALERT',jsonb_build_object(
               'request_id',$1::text,'model_version',$2::text,'model_sha256',$3::text,
               'score',r.observation->'score','threshold',to_jsonb($5::double precision),
               'operator','>','authority','ADVISORY','enforcement',false
           )::text,$4
    FROM edge e CROSS JOIN receipt r
    WHERE (SELECT count(*) FROM edge)=1 AND e.eligible AND NOT r.conflicted
      AND r.observation->>'status'='SCORED'
      AND r.observation->>'request_id'=$1 AND r.observation->>'enforcement'='false'
      AND CASE WHEN jsonb_typeof(r.observation->'score')='number'
                     AND jsonb_typeof(r.observation->'threshold')='number'
               THEN (r.observation->>'threshold')::double precision = $5::double precision
                    AND (r.observation->>'score')::double precision > $5::double precision
               ELSE false END
      AND EXISTS (SELECT 1 FROM model_inputs WHERE request_id=$1 AND version=$2 AND model_sha256=$3)
    ON CONFLICT(event_key) DO NOTHING RETURNING id
), linked AS (
    INSERT INTO detector_alert_links(alert_id,request_id,source_instance,link_basis)
    SELECT id,$1,'HTTPS_RESEARCH','REQUEST_ID' FROM published
)
SELECT pg_notify('ws_alert_created','resync')
FROM withdrawal WHERE pg_notification_queue_usage() < 0.5
