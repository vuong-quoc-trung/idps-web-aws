-- A drawer reference is context only. Unlike event_id it must never authorize an
-- automated decision, consume a one-shot alert, or change the detector verdict.
ALTER TABLE firewall_actions ADD COLUMN IF NOT EXISTS manual_alert_id bigint REFERENCES security_alerts(id);
CREATE INDEX IF NOT EXISTS ws_manual_alert ON firewall_actions(manual_alert_id) WHERE manual_alert_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS ws_completed_blocks ON firewall_actions(completed_at, id)
    WHERE action='BLOCK' AND status='SUCCESS' AND source IN ('AUTO_PUBLIC','AUTO_POLICY','AUTO');
CREATE INDEX IF NOT EXISTS ws_log_window ON normalized_events(occurred_at DESC,source,(id::text) DESC) INCLUDE (observed_at);
CREATE INDEX IF NOT EXISTS ws_receipt_window ON https_research_observations
    ((observation->>'version'),(observation->>'model_sha256'),received_at DESC,request_id DESC);

-- PostgreSQL folds identical channel/payload pairs in one transaction. Publish
-- only after commit, without any request, identity or measurement data.
CREATE FUNCTION ws_notify_operator() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF pg_notification_queue_usage() < 0.5 THEN
        PERFORM pg_notify(TG_ARGV[0], '');
    END IF;
    RETURN NULL;
EXCEPTION WHEN OTHERS THEN
    RAISE WARNING 'operator notification unavailable';
    RETURN NULL;
END
$$;
CREATE TRIGGER ws_log_added AFTER INSERT ON normalized_events
    FOR EACH ROW EXECUTE FUNCTION ws_notify_operator('ws_logs_updated');
CREATE TRIGGER ws_receipt_changed AFTER INSERT OR UPDATE ON https_research_observations
    FOR EACH ROW EXECUTE FUNCTION ws_notify_operator('ws_logs_updated');
CREATE TRIGGER ws_action_changed AFTER INSERT OR UPDATE OF status ON firewall_actions
    FOR EACH ROW EXECUTE FUNCTION ws_notify_operator('ws_prevention_updated');
