//! Server-confirmed decisions only: never infer ownership/privilege from generic 401/403.
use crate::*;
use events::{CanonicalEvent, SecuritySignals};
use serde_json::json;

#[derive(FromRow)]
struct Observation {
    event_key: String,
    occurred_at: DateTime<Utc>,
    signals: sqlx::types::Json<SecuritySignals>,
    status_code: i32,
}
fn has(s: &SecuritySignals, reason: &str) -> bool {
    s.reasons.iter().any(|r| r == reason)
}
fn matches(code: &str, s: &SecuritySignals, status: i32) -> bool {
    match code {
        "APP-1011" => has(s, "LOGIN_FAILED") && status == 401 && s.account_hmac.is_some(),
        "APP-1012" => {
            has(s, "OBJECT_ACCESS_DENIED") && matches!(status, 403 | 404) && s.object_hmac.is_some()
        }
        "APP-1013" => has(s, "MASS_ASSIGNMENT") && status == 400 && !s.forbidden_fields.is_empty(),
        "APP-1014" => has(s, "PRIVILEGE_DENIED") && status == 403,
        "APP-1015" => (has(s, "INVALID_SESSION") || has(s, "SESSION_REVOKED")) && status == 401,
        "APP-1016" => has(s, "WORKFLOW_DENIED") && matches!(status, 401 | 403 | 409),
        "APP-1017" => has(s, "RATE_LIMITED") && status == 429,
        "APP-1018" => has(s, "CSRF_INVALID") && status == 403,
        "APP-1019" => has(s, "RECOVERY_TOKEN_INVALID") && status == 400,
        _ => false,
    }
}
pub async fn observe(
    tx: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    event: &CanonicalEvent,
    key: &str,
) -> Result<()> {
    let Some(signals) = &event.security else {
        return Ok(());
    };
    if event.source != "STUDENT_AUDIT"
        || event.timestamp > Utc::now() + chrono::Duration::seconds(5)
    {
        return Ok(());
    }
    let Some(status) = event.status_code else {
        return Ok(());
    };
    sqlx::query("SELECT pg_advisory_xact_lock(7141002)")
        .execute(&mut **tx)
        .await?;
    sqlx::query("DELETE FROM application_security_observations WHERE received_at < now()-interval '10 minutes'").execute(&mut **tx).await?;
    let inserted=sqlx::query("INSERT INTO application_security_observations(event_key,source_instance,client_ip,actor_hmac,occurred_at,signals,status_code) VALUES($1,$2,$3::inet,$4,$5,$6,$7) ON CONFLICT DO NOTHING")
        .bind(key).bind(&event.source_instance).bind(event.client_ip.map(|ip|ip.to_string())).bind(&event.user_id).bind(event.timestamp).bind(sqlx::types::Json(signals)).bind(i32::from(status)).execute(&mut **tx).await?.rows_affected();
    if inserted == 0 {
        return Ok(());
    }
    sqlx::query("DELETE FROM application_security_observations WHERE event_key IN (SELECT event_key FROM application_security_observations ORDER BY received_at DESC,event_key DESC OFFSET 100000)").execute(&mut **tx).await?;
    for rule in application_detection::RULES.iter().skip(10) {
        if !matches(rule.code, signals, i32::from(status)) {
            continue;
        }
        let actor_group = rule.code == "APP-1012";
        let subject = if actor_group {
            event.user_id.clone()
        } else {
            event.client_ip.map(|ip| ip.to_string())
        };
        let Some(subject) = subject else {
            continue;
        };
        let watermark: DateTime<Utc> = sqlx::query_scalar("SELECT max(occurred_at) FROM application_security_observations WHERE source_instance=$1 AND (CASE WHEN $2 THEN actor_hmac=$3 ELSE host(client_ip)=$3 END)")
            .bind(&event.source_instance).bind(actor_group).bind(&subject).fetch_one(&mut **tx).await?;
        let rows=sqlx::query_as::<_,Observation>("SELECT event_key,occurred_at,signals,status_code FROM application_security_observations WHERE source_instance=$1 AND (CASE WHEN $2 THEN actor_hmac=$3 ELSE host(client_ip)=$3 END) AND occurred_at>$4 AND occurred_at<=$5 ORDER BY occurred_at")
            .bind(&event.source_instance).bind(actor_group).bind(&subject).bind(watermark-chrono::Duration::seconds(rule.seconds)).bind(watermark).fetch_all(&mut **tx).await?;
        let rows: Vec<_> = rows
            .iter()
            .filter(|o| matches(rule.code, &o.signals, o.status_code))
            .collect();
        let distinct: std::collections::BTreeSet<_> = rows
            .iter()
            .filter_map(|o| {
                if actor_group {
                    o.signals.object_hmac.as_deref()
                } else {
                    o.signals.account_hmac.as_deref()
                }
            })
            .collect();
        let count = if matches!(rule.code, "APP-1011" | "APP-1012") {
            distinct.len()
        } else {
            rows.len()
        };
        if count < rule.threshold as usize {
            continue;
        }
        let severity: i16 = if matches!(rule.code, "APP-1013" | "APP-1014") {
            1
        } else {
            2
        };
        let trigger = event.request_id.as_deref().filter(|_| {
            event.timestamp.timestamp_micros() == watermark.timestamp_micros()
                && rows.iter().any(|o| o.event_key == key)
        });
        let evidence = json!({"rule_code":rule.code,"source":"STUDENT_AUDIT","source_instance":event.source_instance,"subject_hmac_or_ip":subject,"first_seen":rows[0].occurred_at,"last_seen":watermark,"event_count":rows.len(),"window_event_count":rows.len(),"distinct_count":distinct.len(),"window_seconds":rule.seconds,"uri_path":event.uri_path,"request_id":trigger,"reason":format!("{}: {} server-confirmed {} in {} seconds; no IP/account auto-block",rule.name,count,if actor_group {"distinct objects"} else if rule.code=="APP-1011" {"attempted account pseudonyms"} else {"denials"},rule.seconds),"security_reasons":signals.reasons,"forbidden_fields":signals.forbidden_fields,"recommended_action":"ALERT_ONLY","action_mode":"ALERT_ONLY"});
        // Include a future episode for out-of-order arrival so late data never creates a second episode.
        let existing: Option<(i64, String, Option<String>)> = sqlx::query_as(
            "SELECT a.id,a.evidence,l.request_id
             FROM security_alerts a
             LEFT JOIN detector_alert_links l ON l.alert_id=a.id AND l.link_basis='REQUEST_ID'
             WHERE a.source='STUDENT_AUDIT' AND a.signature=$1 AND a.evidence::jsonb->>'source_instance'=$2
               AND a.evidence::jsonb->>'subject_hmac_or_ip'=$3 AND a.occurred_at>$4 AND a.occurred_at<$5
             ORDER BY a.occurred_at DESC LIMIT 1 FOR UPDATE OF a",
        )
        .bind(rule.code)
        .bind(&event.source_instance)
        .bind(&subject)
        .bind(watermark - chrono::Duration::seconds(rule.seconds))
        .bind(watermark + chrono::Duration::seconds(rule.seconds))
        .fetch_optional(&mut **tx)
        .await?;
        if let Some((id, old, linked_request_id)) = existing {
            let old: serde_json::Value = serde_json::from_str(&old)?;
            let mut evidence = evidence;
            // Keep the episode trigger aligned with the persisted detector link.
            evidence["request_id"] = json!(linked_request_id);
            if old["event_count"].as_u64() > evidence["event_count"].as_u64() {
                evidence["event_count"] = old["event_count"].clone();
            }
            if old["last_seen"]
                .as_str()
                .and_then(|v| DateTime::parse_from_rfc3339(v).ok())
                .is_some_and(|v| v > watermark)
            {
                continue;
            }
            evidence["first_seen"] = old["first_seen"].clone();
            sqlx::query("UPDATE security_alerts SET evidence=$2 WHERE id=$1")
                .bind(id)
                .bind(evidence.to_string())
                .execute(&mut **tx)
                .await?;
        } else {
            sqlx::query("WITH alert AS (INSERT INTO security_alerts(occurred_at,source,event_type,src_ip,proto,rule_name,signature,category,severity,action,evidence,event_key) VALUES($1,'STUDENT_AUDIT','alert',$2::inet,'HTTP',$3,$4,'Application Security Decision',$5,'ALERT',$6,$7) ON CONFLICT(event_key) DO NOTHING RETURNING id) INSERT INTO detector_alert_links(alert_id,request_id,source_instance,link_basis) SELECT id,$8,$9,'REQUEST_ID' FROM alert WHERE $8::text IS NOT NULL")
                .bind(watermark).bind(if actor_group { None } else { event.client_ip.map(|ip|ip.to_string()) }).bind(format!("{}: {}",rule.code,rule.name)).bind(rule.code).bind(severity).bind(evidence.to_string()).bind(format!("{key}:{}",rule.code)).bind(trigger).bind(&event.source_instance).execute(&mut **tx).await?;
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    const SIGNAL_CASES: [(&str, &str, usize, u16); 9] = [
        ("APP-1011", "LOGIN_FAILED", 8, 401),
        ("APP-1012", "OBJECT_ACCESS_DENIED", 5, 404),
        ("APP-1013", "MASS_ASSIGNMENT", 1, 400),
        ("APP-1014", "PRIVILEGE_DENIED", 1, 403),
        ("APP-1015", "SESSION_REVOKED", 10, 401),
        ("APP-1016", "WORKFLOW_DENIED", 1, 403),
        ("APP-1017", "RATE_LIMITED", 5, 429),
        ("APP-1018", "CSRF_INVALID", 5, 403),
        ("APP-1019", "RECOVERY_TOKEN_INVALID", 5, 400),
    ];
    fn event(reason: &str, n: usize, status: u16) -> CanonicalEvent {
        let mut e = CanonicalEvent::new("STUDENT_AUDIT", Utc::now());
        e.client_ip = Some("192.0.2.10".parse().unwrap());
        e.user_id = Some(format!("hmac-sha256:{}", "a".repeat(64)));
        e.status_code = Some(status);
        e.security = Some(SecuritySignals {
            reasons: vec![reason.into()],
            account_hmac: Some(format!("hmac-sha256:{n:064x}")),
            object_hmac: Some(format!("hmac-sha256:{n:064x}")),
            forbidden_fields: vec!["role".into()],
        });
        e
    }
    #[sqlx::test(migrations = "./migrations")]
    async fn f2_server_signals_from_audit_file_to_api(pool: PgPool) {
        use std::fmt::Write;
        let logs = integration_tests::TempLog::new();
        let path = logs.file();
        let mut st = integration_tests::state(pool.clone());
        Arc::make_mut(&mut st.ingestion).collect_all = true;
        let mut lines = String::new();
        let mut expected_events: i64 = 0;
        for (group, (code, reason, threshold, status)) in SIGNAL_CASES.iter().enumerate() {
            // The control has the same HTTP outcome, without a server decision.
            for n in 0..=*threshold {
                let mut row = event(reason, n, *status);
                row.source_instance = format!("fixture-{code}");
                row.event_id = format!("{code}-{n}");
                row.request_id = Some(format!("{group:016x}{n:016x}"));
                row.client_ip = Some(if *code == "APP-1012" {
                    format!("192.0.2.{}", n + 1).parse().unwrap()
                } else {
                    "192.0.2.20".parse().unwrap()
                });
                row.http_method = Some("GET".into());
                row.uri_path = Some("/catalog".into());
                row.redacted = true;
                if n == 0 {
                    row.security = None;
                }
                writeln!(lines, "{}", serde_json::to_string(&row).unwrap()).unwrap();
                expected_events += 1;
            }
        }
        std::fs::write(&path, lines.repeat(2)).unwrap();
        ingest::scan(&st, "STUDENT_AUDIT", path.to_str().unwrap())
            .await
            .unwrap();
        let population: i64 = sqlx::query_scalar("SELECT count(*) FROM normalized_events")
            .fetch_one(&pool)
            .await
            .unwrap();
        assert_eq!(population, expected_events);
        for (code, _, threshold, _) in SIGNAL_CASES {
            let counts: Vec<i64> = sqlx::query_scalar(
                "SELECT (evidence::jsonb->>'event_count')::bigint FROM security_alerts WHERE rule_code=$1"
            ).bind(code).fetch_all(&pool).await.unwrap();
            assert_eq!(counts, [threshold as i64], "{code}");
        }
        integration_tests::check_audit_details(&pool, &SIGNAL_CASES.map(|case| case.0)).await;
        let actions: i64 = sqlx::query_scalar("SELECT count(*) FROM firewall_actions")
            .fetch_one(&pool)
            .await
            .unwrap();
        assert_eq!(actions, 0);
    }
    #[sqlx::test(migrations = "./migrations")]
    async fn thresholds_distinct_subjects_replay_and_out_of_order(pool: PgPool) {
        for (code, reason, threshold, status) in SIGNAL_CASES {
            let mut tx = pool.begin().await.unwrap();
            for n in 0..threshold {
                let mut e = event(reason, n, status);
                e.source_instance = code.into();
                e.request_id = Some(format!("{n:032x}"));
                // A late final observation must complete the window, not be discarded.
                if code != "APP-1011" && n == threshold - 1 {
                    e.timestamp -= chrono::Duration::seconds(1);
                }
                if code == "APP-1012" {
                    e.client_ip = Some(format!("192.0.2.{}", n + 1).parse().unwrap());
                }
                let key = format!("{code}-{n}");
                observe(&mut tx, &e, &key).await.unwrap();
                observe(&mut tx, &e, &key).await.unwrap();
                let count: i64 =
                    sqlx::query_scalar("SELECT count(*) FROM security_alerts WHERE signature=$1")
                        .bind(code)
                        .fetch_one(&mut *tx)
                        .await
                        .unwrap();
                assert_eq!(count, i64::from(n == threshold - 1), "{code}, n={n}");
            }
            tx.commit().await.unwrap();
        }
        let stored_ip: Option<String> = sqlx::query_scalar(
            "SELECT host(src_ip) FROM security_alerts WHERE signature='APP-1012'",
        )
        .fetch_one(&pool)
        .await
        .unwrap();
        assert!(stored_ip.is_none());
        // A Beta row retained the last participant's IP. Reading it must still
        // describe an actor-scoped episode, without rewriting the stored evidence.
        sqlx::query("UPDATE security_alerts SET src_ip='192.0.2.5' WHERE signature='APP-1012'")
            .execute(&pool)
            .await
            .unwrap();
        integration_tests::check_audit_details(
            &pool,
            &[
                "APP-1011", "APP-1012", "APP-1013", "APP-1014", "APP-1015", "APP-1016", "APP-1017",
                "APP-1018", "APP-1019",
            ],
        )
        .await;
        let actions: Vec<String> =
            sqlx::query_scalar("SELECT DISTINCT action FROM security_alerts")
                .fetch_all(&pool)
                .await
                .unwrap();
        assert_eq!(actions, vec!["ALERT"]);
        let links: Vec<String> = sqlx::query_scalar(
            "SELECT l.request_id FROM detector_alert_links l JOIN security_alerts a ON l.alert_id=a.id WHERE a.signature IN ('APP-1011','APP-1012')"
        ).fetch_all(&pool).await.unwrap();
        assert_eq!(links, vec![format!("{:032x}", 7)]);
    }
    #[test]
    fn new_rules_require_confirmed_reason_and_status() {
        for (code, reason, status) in [
            ("APP-1017", "RATE_LIMITED", 429),
            ("APP-1018", "CSRF_INVALID", 403),
            ("APP-1019", "RECOVERY_TOKEN_INVALID", 400),
        ] {
            let signal = event(reason, 1, status).security.unwrap();
            assert!(matches(code, &signal, status as i32));
            assert!(!matches(code, &signal, 200));
            assert!(!matches(
                code,
                &event("LOGIN_FAILED", 1, status).security.unwrap(),
                status as i32
            ));
        }
    }
    #[sqlx::test(migrations = "./migrations")]
    async fn repeated_one_identity_and_generic_errors_do_not_trigger(pool: PgPool) {
        let mut tx = pool.begin().await.unwrap();
        for n in 0..20 {
            let e = event("LOGIN_FAILED", 1, 401);
            observe(&mut tx, &e, &format!("repeated-{n}"))
                .await
                .unwrap();
            let mut generic = e.clone();
            generic.security = None;
            observe(&mut tx, &generic, &format!("generic-{n}"))
                .await
                .unwrap();
        }
        let count: i64 = sqlx::query_scalar("SELECT count(*) FROM security_alerts")
            .fetch_one(&mut *tx)
            .await
            .unwrap();
        assert_eq!(count, 0);
    }
    #[test]
    fn requires_explicit_decision_and_matching_status() {
        let e = event("MASS_ASSIGNMENT", 1, 400);
        let s = e.security.unwrap();
        assert!(matches("APP-1013", &s, 400));
        assert!(!matches("APP-1013", &s, 200));
        assert!(!matches("APP-1014", &s, 403));
        assert!(!matches("APP-1015", &s, 401));
    }
}
