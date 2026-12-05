//! Public response evaluates only exact, request-bound rule evidence.
use crate::*;

pub const SOURCE: &str = "AUTO_PUBLIC";
pub const TTL: i64 = 300;
const THRESHOLD: u8 = 90;
const RULES: [(&str, &str, u8); 4] = [
    ("NGINX", "SQLI", 90),
    ("NGINX", "COMMAND_INJECTION", 90),
    ("SURICATA", "SID 1000002", 90),
    ("SURICATA", "SID 1000008", 90),
];

pub fn risk(source: &str, code: &str) -> Option<u8> {
    RULES
        .iter()
        .find_map(|&(s, c, points)| (source == s && code == c).then_some(points))
}

pub fn since() -> Option<DateTime<Utc>> {
    if env::var("ENFORCEMENT_MODE").as_deref() != Ok("AUTO")
        || env::var("AUTO_BLOCK").as_deref() != Ok("true")
        || env::var("PUBLIC_AUTO_BLOCK_ENABLED").as_deref() != Ok("true")
        || env::var("AUTO_BLOCK_TTL_SECS").as_deref() != Ok("300")
        || env::var("WS_AWS_ADMIN_PEER_FROM_EDGE").as_deref() != Ok("1")
        || env::var("WS_AWS_MANUAL_PUBLIC_IPV4").as_deref() != Ok("1")
        || env::var("WS_AWS_PEER_ACCEPTANCE").as_deref() == Ok("1")
        || env::var("AWS_MANUAL_WEB_EIP")
            .ok()
            .and_then(|ip| ip.parse().ok())
            .is_none_or(|ip| !aws_firewall::global_target(ip))
    {
        return None;
    }
    let cutover: DateTime<Utc> = env::var("PUBLIC_AUTO_BLOCK_SINCE").ok()?.parse().ok()?;
    (cutover <= Utc::now()).then_some(cutover)
}

pub fn enabled(state: &AppState) -> bool {
    state.safety.mode == "AUTO" && state.safety.discovery_ok && aws_firewall::available()
}

pub fn status(state: &AppState, firewall_synced: bool) -> serde_json::Value {
    let active = enabled(state) && firewall_synced;
    serde_json::json!({
        "configured": since().is_some(), "actuator_ready": active,
        "ttl_seconds": active.then_some(TTL), "rule_risk_threshold": active.then_some(THRESHOLD),
        "rules": if active {
            RULES.iter().map(|(source, code, risk)| serde_json::json!({"source": source, "code": code, "risk": risk})).collect::<Vec<_>>()
        } else { Vec::new() },
        "attribution_scope": "SIGNED_OR_DIRECT_NATIVE_EDGE_AND_VERIFIED_SENSOR_TRANSACTION",
        "requires_verified_admin_session": true,
    })
}

#[derive(FromRow)]
struct Evidence {
    id: i64,
    source: String,
    rule_code: String,
    ip: String,
}

async fn evidence(
    tx: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    rid: &str,
    id: Option<i64>,
    cutover: DateTime<Utc>,
    freshness: i64,
) -> Result<Option<Evidence>> {
    let rows: Vec<Evidence> = sqlx::query_as(include_str!("public_auto_evidence.sql"))
        .bind(rid)
        .bind(id)
        .bind(cutover)
        .bind(freshness as f64)
        .fetch_all(&mut **tx)
        .await?;
    Ok(rows
        .into_iter()
        .find(|e| risk(&e.source, &e.rule_code).is_some_and(|points| points >= THRESHOLD)))
}

/// Explain the current policy for an alert without mutating its history or
/// turning an investigation projection into an enforcement credential.
pub async fn explain(
    tx: &mut sqlx::Transaction<'_, sqlx::Postgres>, state: &AppState,
    detail: &serde_json::Value,
) -> Result<Option<serde_json::Value>> {
    let alert = &detail["alert"];
    let (Some(source), Some(code), Some(id)) = (
        alert["source"].as_str(), alert["rule_code"].as_str(), alert["id"].as_i64(),
    ) else { return Ok(None); };
    let Some(points) = risk(source, code) else { return Ok(None); };
    let rid = detail["link"]["request_id"].as_str().or_else(|| {
        let rows = detail["sensor_http_candidates"].as_array()?;
        let [sensor] = rows.as_slice() else { return None; };
        sensor["request_id"].as_str()
    });
    let reason = if !enabled(state) {
        "AUTO_PROFILE_UNAVAILABLE"
    } else if let Some(rid) = rid {
        let candidate = evidence(tx, rid, Some(id), DateTime::<Utc>::UNIX_EPOCH, 315_360_000).await?;
        if let Some(candidate) = candidate {
            match firewall::validate(state, &candidate.ip) {
                Ok(ip) if aws_firewall::public_target(ip) => {
                    if let Some(veto) = state.auth.public_block_veto(ip).await {
                        veto
                    } else if evidence(tx, rid, Some(id), since().unwrap(), state.ingestion.max_response_age_seconds).await?.is_some() {
                        "RULE_CHECKS_PASSED"
                    } else {
                        "STALE_OR_PRE_CUTOVER"
                    }
                }
                _ => "PROTECTED_OR_OUTSIDE_PUBLIC_SCOPE",
            }
        } else {
            "INSUFFICIENT_RULE_ATTRIBUTION"
        }
    } else {
        "INSUFFICIENT_RULE_ATTRIBUTION"
    };
    Ok(Some(serde_json::json!({
        "scope":"CURRENT_POLICY_CHECK", "reason":reason, "risk":points, "threshold":THRESHOLD,
    })))
}

/// Reconcile eligible alerts over their freshness window while the collector
/// commits edge, alert, sidecar and proof independently. No dashboard/Hybrid
/// page limit or in-memory cursor can discard a late-arriving prerequisite.
pub async fn recheck(state: &AppState) -> Result<()> {
    let Some(cutover) = since().filter(|_| enabled(state)) else { return Ok(()); };
    let sources: Vec<_> = RULES.iter().map(|(source, _, _)| *source).collect();
    let codes: Vec<_> = RULES.iter().map(|(_, code, _)| *code).collect();
    let requests: Vec<String> = sqlx::query_scalar(include_str!("public_auto_requests.sql"))
        .bind(cutover)
        .bind(state.ingestion.max_response_age_seconds as f64)
        .bind(sources)
        .bind(codes)
        .fetch_all(&state.pool)
        .await?;
    for rid in requests {
        let mut tx = state.pool.begin().await?;
        enqueue(&mut tx, state, &rid).await?;
        tx.commit().await?;
    }
    Ok(())
}

async fn enqueue(
    tx: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    state: &AppState,
    rid: &str,
) -> Result<Option<i64>> {
    let Some(cutover) = since().filter(|_| enabled(state)) else {
        return Ok(None);
    };
    let Some(candidate) = evidence(
        tx,
        rid,
        None,
        cutover,
        state.ingestion.max_response_age_seconds,
    )
    .await?
    else {
        return Ok(None);
    };
    let Ok(ip) = firewall::validate(state, &candidate.ip) else {
        return Ok(None);
    };
    if !aws_firewall::public_target(ip) || !state.auth.public_block_safe(ip).await {
        return Ok(None);
    }
    queue(tx, rid, candidate.id, ip).await
}

#[cfg(test)]
mod tests {
    use super::*;

    #[sqlx::test(migrations = "./migrations")]
    async fn exact_signed_rule_evidence_and_lease(pool: PgPool) {
        let rid = "a".repeat(32);
        let generation = "b".repeat(32);
        let ip: IpAddr = "203.0.113.10".parse().unwrap();
        let cutover = Utc::now() - chrono::Duration::seconds(1);
        let mut tx = pool.begin().await.unwrap();
        for source in ["NGINX", "STUDENT_AUDIT"] {
            let key = if source == "NGINX" {
                "fixture-edge"
            } else {
                "fixture-audit"
            };
            sqlx::query(
                "INSERT INTO normalized_events(event_key,schema_version,source,source_instance,
                source_event_id,occurred_at,request_id,client_ip,event_type,canonical)
                VALUES($1,'1.0',$2,'fixture','r51-main-'||$3,now(),$3,$4::inet,'http_request',$5)",
            )
            .bind(key)
            .bind(source)
            .bind(&rid)
            .bind(ip.to_string())
            .bind(serde_json::json!({"observation_leg":"signed","ai_projection":true,"peer_ip":ip}))
            .execute(&mut *tx)
            .await
            .unwrap();
        }
        sqlx::query("INSERT INTO request_correlations(request_id,observed_at,result) VALUES($1,now(),$2)")
            .bind(&rid).bind(serde_json::json!({"status":"MATCHED","late_event":false,
                "sensor_instance":generation,"flow_id":"14","tx_id":0,"basis":"EDGE_RESPONSE_ID_AND_HTTP_CONSISTENCY"}))
            .execute(&mut *tx).await.unwrap();
        sqlx::query("INSERT INTO suricata_lua_shadow(generation,flow_id,tx_id,request_id,record_hash,proof_present,receipt_present)
            VALUES($1,'14',0,$2,'fixture',true,true)").bind(&generation).bind(&rid).execute(&mut *tx).await.unwrap();
        let ai = sqlx::query_scalar::<_,i64>("INSERT INTO security_alerts(occurred_at,source,event_type,rule_name,severity,action,evidence,event_key)
            VALUES(now(),'AI','ai_observation','Advisory',1,'ALERT','{}','fixture-ai') RETURNING id")
            .fetch_one(&mut *tx).await.unwrap();
        sqlx::query(
            "INSERT INTO detector_alert_links(alert_id,request_id,source_instance,link_basis)
            VALUES($1,$2,'fixture','REQUEST_ID')",
        )
        .bind(ai)
        .bind(&rid)
        .execute(&mut *tx)
        .await
        .unwrap();
        assert!(
            evidence(&mut tx, &rid, None, cutover, 60)
                .await
                .unwrap()
                .is_none()
        );
        let alert = sqlx::query_scalar::<_,i64>("INSERT INTO security_alerts(occurred_at,source,event_type,src_ip,rule_name,signature,severity,action,evidence,event_key)
            VALUES(now(),'NGINX','alert',$1::inet,'NGINX: SQL Injection','SQLI',1,'ALERT','{}','fixture-edge:SQLI') RETURNING id")
            .bind(ip.to_string()).fetch_one(&mut *tx).await.unwrap();
        sqlx::query("INSERT INTO detector_alert_links(alert_id,request_id,source_instance,link_basis) VALUES($1,$2,'fixture','REQUEST_ID')")
            .bind(alert).bind(&rid).execute(&mut *tx).await.unwrap();
        assert_eq!(
            evidence(&mut tx, &rid, None, cutover, 60)
                .await
                .unwrap()
                .unwrap()
                .id,
            alert
        );
        let job = queue(&mut tx, &rid, alert, ip).await.unwrap().unwrap();
        assert!(queue(&mut tx, &rid, alert, ip).await.unwrap().is_none());
        let ttl: i32 = sqlx::query_scalar("SELECT extract(epoch FROM expires_at-created_at)::int FROM firewall_actions WHERE id=$1")
            .bind(job).fetch_one(&mut *tx).await.unwrap();
        assert_eq!(ttl, 300);
        assert!(!aws_firewall::global_target("127.0.0.1".parse().unwrap()));
        assert!(!aws_firewall::global_target("172.31.4.8".parse().unwrap()));
        for update in [
            "UPDATE normalized_events SET canonical=jsonb_set(canonical,'{peer_ip}','\"203.0.113.11\"') WHERE source='NGINX'",
            "UPDATE normalized_events SET source_event_id='unattested' WHERE source='NGINX'",
        ] {
            sqlx::query("SAVEPOINT conflict")
                .execute(&mut *tx)
                .await
                .unwrap();
            sqlx::query(update).execute(&mut *tx).await.unwrap();
            assert!(
                evidence(&mut tx, &rid, Some(alert), cutover, 60)
                    .await
                    .unwrap()
                    .is_none()
            );
            sqlx::query("ROLLBACK TO SAVEPOINT conflict")
                .execute(&mut *tx)
                .await
                .unwrap();
        }
        assert!(
            evidence(&mut tx, &rid, Some(alert), Utc::now(), 60)
                .await
                .unwrap()
                .is_none()
        );
        sqlx::query("DELETE FROM normalized_events WHERE source='STUDENT_AUDIT'")
            .execute(&mut *tx).await.unwrap();
        sqlx::query("DELETE FROM request_correlations").execute(&mut *tx).await.unwrap();
        sqlx::query("DELETE FROM suricata_lua_shadow").execute(&mut *tx).await.unwrap();
        assert_eq!(evidence(&mut tx, &rid, Some(alert), cutover, 60).await.unwrap().unwrap().id, alert);
        let digest = "c".repeat(64);
        sqlx::query("UPDATE normalized_events SET canonical=$1 WHERE source='NGINX'")
            .bind(serde_json::json!({"observation_leg":"direct","peer_ip":ip,
                "direct_witness_digest":digest,"http_method":"GET","status_code":401}))
            .execute(&mut *tx).await.unwrap();
        assert_eq!(evidence(&mut tx, &rid, Some(alert), cutover, 60).await.unwrap().unwrap().id,alert);
        let sid = sqlx::query_scalar::<_,i64>("INSERT INTO security_alerts(occurred_at,source,event_type,rule_name,severity,action,evidence,event_key,suricata_post_proxy)
            VALUES(now(),'SURICATA','alert','SURICATA: SID 1000008: fixture',1,'ALERT','{}','fixture-sid',true) RETURNING id")
            .fetch_one(&mut *tx).await.unwrap();
        sqlx::query("INSERT INTO detector_alert_links(alert_id,source_instance,flow_id,tx_id,link_basis)
            VALUES($1,'suricata-'||$2,'14',0,'SENSOR_TRANSACTION')")
            .bind(sid).bind(&generation).execute(&mut *tx).await.unwrap();
        assert!(evidence(&mut tx,&rid,Some(sid),cutover,60).await.unwrap().is_none());
        sqlx::query("INSERT INTO normalized_events(event_key,schema_version,source,source_instance,source_event_id,occurred_at,request_id,event_type,canonical)
            VALUES('fixture-sensor','1.0','SURICATA','suricata-'||$1,'sidecar',now(),$2,'http_request',$3)")
            .bind(&generation).bind(&rid).bind(serde_json::json!({
                "observation_leg":"direct","transport":"TCP","flow_id":"14","http_method":"GET","status_code":401,
                "suricata_origin":{"post_proxy":true,"interface":"lo","network_src_ip":"127.77.0.1","tx_id":0},
                "dest_ip":"127.0.0.1","dest_port":18081,"direct_witness_digest":digest}))
            .execute(&mut *tx).await.unwrap();
        assert_eq!(evidence(&mut tx,&rid,Some(sid),cutover,60).await.unwrap().unwrap().id,sid);
        sqlx::query("UPDATE normalized_events SET canonical=canonical-'direct_witness_digest' WHERE source='SURICATA'")
            .execute(&mut *tx).await.unwrap();
        assert!(evidence(&mut tx,&rid,Some(sid),cutover,60).await.unwrap().is_none());
        tx.rollback().await.unwrap();
    }
}

async fn queue(
    tx: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    rid: &str,
    id: i64,
    ip: IpAddr,
) -> Result<Option<i64>> {
    sqlx::query("SELECT pg_advisory_xact_lock(7272402)")
        .execute(&mut **tx)
        .await?;
    if !firewall::block_budget(tx, ip).await? {
        return Ok(None);
    }
    let id = sqlx::query_scalar(
        "INSERT INTO firewall_actions(ip,action,source,reason,status,actor,event_id,expires_at)
         SELECT $1::inet,'BLOCK',$2,$3,'PENDING','system',$4,now()+make_interval(secs=>$5)
         WHERE NOT EXISTS(SELECT 1 FROM firewall_actions WHERE source=$2 AND reason=$3)
         ON CONFLICT(event_id) DO NOTHING RETURNING id",
    )
    .bind(ip.to_string())
    .bind(SOURCE)
    .bind(rid)
    .bind(id)
    .bind(TTL as f64)
    .fetch_optional(&mut **tx)
    .await?;
    if id.is_some() {
        realtime::notify_prevention(tx).await?;
    }
    Ok(id)
}

pub async fn still_authorized(
    tx: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    state: &AppState,
    rid: &str,
    id: Option<i64>,
    ip: IpAddr,
) -> Result<bool> {
    let (Some(cutover), Some(id)) = (since().filter(|_| enabled(state)), id) else {
        return Ok(false);
    };
    if !aws_firewall::public_target(ip) || !state.auth.public_block_safe(ip).await {
        return Ok(false);
    }
    Ok(evidence(
        tx,
        rid,
        Some(id),
        cutover,
        state.ingestion.max_response_age_seconds,
    )
    .await?
    .is_some_and(|candidate| candidate.ip.parse::<IpAddr>() == Ok(ip)))
}
