//! Owner-controlled rule fixture. No HTTP endpoint, production alert or caller-selected IP.
use crate::*;
use serde_json::json;
use std::{
    fs,
    os::unix::fs::{FileTypeExt, MetadataExt},
    path::Path,
};
use tokio::{
    io::{AsyncReadExt, AsyncWriteExt},
    net::UnixStream,
    time::{Duration, timeout},
};

const DIR: &str = "/run/websentinel-peer-acceptance";
const SOURCE: &str = "AUTO_PEER_TEST";
const PEER: &str = aws_firewall::PEER;

pub fn configured() -> bool {
    operations::aws_staging()
        && env::var("WS_AWS_PEER_ACCEPTANCE").as_deref() == Ok("1")
        && env::var("WS_AWS_SCOPED_PREVENTION").as_deref() == Ok("1")
        && env::var("ENFORCEMENT_MODE").as_deref() == Ok("MANUAL")
        && env::var("AUTO_BLOCK").as_deref() == Ok("true")
        && env::var("WS_AWS_MANUAL_PUBLIC_IPV4").as_deref() == Ok("0")
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Receipt {
    id: String,
    issued: DateTime<Utc>,
    operation: String,
    rule: String,
    peer: String,
}
impl Receipt {
    fn decision(&self, policy: &PolicyEngine, now: DateTime<Utc>) -> Result<(&'static str, i64)> {
        anyhow::ensure!(
            self.id.len() == 32
                && self.id.bytes().all(|b| b.is_ascii_hexdigit())
                && self.peer == PEER
                && self.rule == "SQLI"
                && (0..=90).contains(&(now - self.issued).num_seconds()),
            "Invalid or stale peer receipt"
        );
        if self.operation == "UNBLOCK" {
            return Ok(("UNBLOCK", 0));
        }
        let ttl = match self.operation.as_str() {
            "AUTO_BAN" => prevention::AUTO_LEASE_SECONDS,
            "EXPIRY_CONTROL" => 60,
            _ => bail!("Unknown fixture operation"),
        };
        // Use the same safe metadata signal emitted by the NGINX producer. Never ingest the fixture.
        let line=json!({"timestamp":self.issued,"client_ip":self.peer,"http_method":"GET","uri_path":"/","status":200,"rule_signals":{"SQLI":1}}).to_string();
        let parsed =
            events::parse_with_origin("NGINX", &line, &suricata_origin::Policy::default())?;
        anyhow::ensure!(
            parsed.canonical.client_ip == Some(PEER.parse()?)
                && parsed.detections.iter().any(|r| r.rule_id == "SQLI")
                && policy.evaluate_nginx() == EventPolicyDecision::EligibleForAutoBlock,
            "Rule did not authorize peer fixture"
        );
        Ok(("BLOCK", ttl))
    }
}

fn protected_path(path: &Path) -> Result<fs::Metadata> {
    let m = fs::symlink_metadata(path)?;
    anyhow::ensure!(
        m.uid() == 0 && m.mode() & 0o022 == 0,
        "Untrusted owner or permissions"
    );
    Ok(m)
}
async fn actuator(command: &str) -> Result<bool> {
    let dir = Path::new(DIR);
    anyhow::ensure!(protected_path(dir)?.is_dir(), "Untrusted peer directory");
    let path = dir.join("peer.sock");
    let m = fs::symlink_metadata(&path)?;
    anyhow::ensure!(
        m.file_type().is_socket() && m.uid() == 0 && m.mode() & 0o007 == 0,
        "Untrusted peer socket"
    );
    timeout(Duration::from_secs(4), async {
        let mut s = UnixStream::connect(path).await?;
        anyhow::ensure!(s.peer_cred()?.uid() == 0, "Untrusted actuator");
        s.write_all(command.as_bytes()).await?;
        s.shutdown().await?;
        let mut reply = String::new();
        s.take(32).read_to_string(&mut reply).await?;
        match reply.as_str() {
            "ACTIVE\n" => Ok(true),
            "CLEAR\n" => Ok(false),
            _ => bail!("Peer readback failed"),
        }
    })
    .await?
}

pub async fn observation(pool: &PgPool, rows: &Option<Vec<BlockedIpRow>>) -> serde_json::Value {
    let actual = actuator("STATUS\n").await.ok();
    let kernel = actual.map(|present| if present { vec![PEER] } else { vec![] });
    let audit=sqlx::query_scalar::<_,bool>("SELECT NOT EXISTS(SELECT 1 FROM blocked_ips b WHERE b.active AND b.expires_at>now() AND NOT EXISTS(SELECT 1 FROM firewall_actions f WHERE f.ip=b.ip AND f.reason=b.reason AND f.source=$1 AND f.action='BLOCK' AND f.status='SUCCESS' AND f.expires_at=b.expires_at))")
        .bind(SOURCE).fetch_one(pool).await.ok();
    let synced = rows
        .as_ref()
        .zip(kernel.as_ref())
        .zip(audit)
        .map(|((db, k), journal)| {
            journal && db.len() == k.len() && db.iter().all(|r| r.ip == PEER)
        });
    let status = match synced {
        Some(true) => "SYNCED",
        Some(false) => "OUT_OF_SYNC",
        None => "UNVERIFIED",
    };
    json!({"database":rows,"kernel":kernel,"in_sync":synced,"sync":{"scope":"owner-private-peer-namespace","status":status,"reason":"PEER_DB_AUDIT_AND_KERNEL_READBACK","differences":[]},"error":if synced.is_none(){Some("READBACK_UNAVAILABLE")}else{None}})
}

async fn record(state: &AppState, r: &Receipt, action: &str, ttl: i64, reason: &str) -> Result<()> {
    let mut tx = state.pool.begin().await?;
    sqlx::query("SELECT pg_advisory_xact_lock(7272402)")
        .execute(&mut *tx)
        .await?;
    let exists: bool = sqlx::query_scalar(
        "SELECT EXISTS(SELECT 1 FROM firewall_actions WHERE source=$1 AND reason=$2)",
    )
    .bind(SOURCE)
    .bind(reason)
    .fetch_one(&mut *tx)
    .await?;
    if exists {
        return Ok(());
    }
    let peer: IpAddr = PEER.parse()?;
    if action == "BLOCK" {
        anyhow::ensure!(
            firewall::block_budget(&mut tx, peer).await?,
            "Peer lease or cooldown already active"
        );
    } else {
        let own:bool=sqlx::query_scalar("SELECT EXISTS(SELECT 1 FROM blocked_ips WHERE ip=$1::inet AND active AND reason LIKE 'owner-fixture:%')").bind(PEER).fetch_one(&mut *tx).await?;
        anyhow::ensure!(own, "No fixture lease to release");
    }
    sqlx::query("INSERT INTO firewall_actions(ip,action,source,actor,reason,status,created_at,expires_at) VALUES($1::inet,$2,$3,'system:peer-acceptance',$4,'PENDING',statement_timestamp(),CASE WHEN $2='BLOCK' THEN statement_timestamp()+make_interval(secs=>$5) END)")
        .bind(&r.peer).bind(action).bind(SOURCE).bind(reason).bind(ttl as f64).execute(&mut *tx).await?;
    tx.commit().await?;
    Ok(())
}

async fn deliver(state: &AppState) -> Result<()> {
    let mut tx = state.pool.begin().await?;
    let job:Option<(i64,String,String,Option<DateTime<Utc>>,DateTime<Utc>)>=sqlx::query_as("SELECT id,action,reason,expires_at,created_at FROM firewall_actions WHERE source=$1 AND ip=$2::inet AND status='PENDING' ORDER BY id LIMIT 1 FOR UPDATE")
        .bind(SOURCE).bind(PEER).fetch_optional(&mut *tx).await?;
    let Some((id, action, reason, deadline, created)) = job else {
        return Ok(());
    };
    let block = action == "BLOCK";
    let duration = deadline.map(|v| (v - created).num_seconds());
    let valid = if block {
        let permitted = matches!(duration, Some(60 | 900))
            && deadline.is_some_and(|v| v > Utc::now())
            && (0..=90).contains(&(Utc::now() - created).num_seconds());
        permitted
            && firewall::validate(state, PEER).is_ok()
            && !network::discover().await?.contains(&PEER.parse()?)
            && state.auth.public_block_safe(PEER.parse()?).await
    } else {
        action == "UNBLOCK" && deadline.is_none()
    };
    if !valid {
        // If acknowledgement was interrupted, revoke this namespace-only lease before recording failure.
        anyhow::ensure!(!actuator("UNBLOCK\n").await?, "Peer cleanup incomplete");
        sqlx::query("UPDATE firewall_actions SET status='ERROR',completed_at=now(),details='Peer safety or freshness veto' WHERE id=$1").bind(id).execute(&mut *tx).await?;
    } else {
        let command = if let Some(end) = deadline {
            format!("BLOCK {}\n", end.timestamp_millis())
        } else {
            "UNBLOCK\n".into()
        };
        anyhow::ensure!(
            actuator(&command).await? == block,
            "Kernel readback differs from decision"
        );
        sqlx::query("INSERT INTO blocked_ips(ip,reason,active,expires_at,unblocked_at) VALUES($1::inet,$2,$3,$4,CASE WHEN $3 THEN NULL ELSE now() END) ON CONFLICT(ip) DO UPDATE SET reason=excluded.reason,active=excluded.active,blocked_at=now(),expires_at=excluded.expires_at,unblocked_at=excluded.unblocked_at WHERE NOT blocked_ips.active OR blocked_ips.reason LIKE 'owner-fixture:%'")
            .bind(PEER).bind(&reason).bind(block).bind(deadline).execute(&mut *tx).await?;
        sqlx::query("UPDATE firewall_actions SET status='SUCCESS',completed_at=now(),details='Verified private namespace kernel set; owner fixture' WHERE id=$1").bind(id).execute(&mut *tx).await?;
    }
    tx.commit().await?;
    Ok(())
}

async fn tick(state: &AppState) -> Result<()> {
    deliver(state).await?;
    let expired:bool=sqlx::query_scalar("SELECT EXISTS(SELECT 1 FROM blocked_ips WHERE ip=$1::inet AND active AND expires_at<=now() AND reason LIKE 'owner-fixture:%')").bind(PEER).fetch_one(&state.pool).await?;
    if expired && !actuator("STATUS\n").await? {
        sqlx::query("UPDATE blocked_ips SET active=false,unblocked_at=now() WHERE ip=$1::inet AND active AND expires_at<=now() AND reason LIKE 'owner-fixture:%'").bind(PEER).execute(&state.pool).await?;
    }
    let dir = Path::new(DIR);
    anyhow::ensure!(protected_path(dir)?.is_dir(), "Untrusted receipt directory");
    let path = dir.join("receipt.json");
    if !path.try_exists()? {
        return Ok(());
    }
    let m = protected_path(&path)?;
    anyhow::ensure!(m.is_file() && m.len() <= 1024, "Invalid receipt");
    let r: Receipt = serde_json::from_slice(&fs::read(path)?)?;
    if (Utc::now() - r.issued).num_seconds() > 90 {
        return Ok(());
    }
    let (action, ttl) = r.decision(&state.policy, Utc::now())?;
    let reason = format!("owner-fixture:{}:NGINX-SQLI:{}", r.id, r.operation);
    record(state, &r, action, ttl, &reason).await
}
pub async fn worker(state: AppState) {
    loop {
        if let Err(e) = tick(&state).await {
            warn!(error=%e,"Namespace acceptance did not complete");
        }
        tokio::time::sleep(Duration::from_secs(1)).await;
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn peer_closure_requires_exact_target_rule_fresh_receipt_and_enabled_policy() {
        let now = Utc::now();
        let mut r = Receipt {
            id: "a".repeat(32),
            issued: now,
            operation: "AUTO_BAN".into(),
            rule: "SQLI".into(),
            peer: PEER.into(),
        };
        let on = PolicyEngine::new(true, vec![], true);
        assert_eq!(r.decision(&on, now).unwrap(), ("BLOCK", 900));
        assert!(
            r.decision(&PolicyEngine::new(false, vec![], true), now)
                .is_err()
        );
        assert!(
            r.decision(&on, now + chrono::Duration::seconds(91))
                .is_err()
        );
        r.operation = "EXPIRY_CONTROL".into();
        assert_eq!(r.decision(&on, now).unwrap().1, 60);
        r.rule = "OTHER".into();
        assert!(r.decision(&on, now).is_err());
        r.rule = "SQLI".into();
        for ip in ["127.0.0.1", "172.31.0.2", "192.0.2.1", "10.254.63.1"] {
            r.peer = ip.into();
            assert!(r.decision(&on, now).is_err());
        }
    }
}
