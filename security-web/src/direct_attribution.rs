//! Read-only list projection. The same witnesses and validators serve alert detail.
use crate::{alert_display_evidence, investigation};
use chrono::{DateTime, Utc};
use serde_json::{Value, json};
use sqlx::{PgConnection, PgPool, Postgres, Transaction};
use std::{collections::HashMap, net::IpAddr, sync::LazyLock};

#[derive(Clone, Copy)]
pub enum Rows {
    Alerts,
    Logs,
}

pub async fn snapshot(pool: &PgPool) -> sqlx::Result<Transaction<'_, Postgres>> {
    let mut tx = pool.begin().await?;
    sqlx::query("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        .execute(&mut *tx)
        .await?;
    Ok(tx)
}

pub fn search_ip(value: Option<&str>) -> Option<IpAddr> {
    value?.trim().parse().ok()
}

pub async fn project(
    conn: &mut PgConnection,
    rows: Rows,
    ids: &[i64],
) -> sqlx::Result<HashMap<i64, Value>> {
    static ALERTS: LazyLock<String> =
        LazyLock::new(|| investigation::direct_query(include_str!("direct_alert_page.sql")));
    static LOGS: LazyLock<String> =
        LazyLock::new(|| investigation::direct_query(include_str!("direct_log_page.sql")));
    if ids.is_empty() {
        return Ok(HashMap::new());
    }
    let statement = match rows {
        Rows::Alerts => &*ALERTS,
        Rows::Logs => &*LOGS,
    };
    let details = sqlx::query_scalar::<_, Value>(statement)
        .bind(ids)
        .fetch_all(conn)
        .await?;
    Ok(details
        .into_iter()
        .filter_map(|mut detail| {
            let id = detail["row_id"].as_i64()?;
            let native = alert_display_evidence(&detail["alert"]);
            detail["sensor_http_observation"] =
                json!(investigation::sensor_http(&detail, native.as_ref()));
            let proof = investigation::direct_evidence(&detail)?;
            Some((
                id,
                json!({
                    "status":proof["status"], "scope":proof["scope"], "basis":proof["basis"],
                    "reason":proof["reason"], "prevention_eligible":false,
                    "client_ip":proof["client_ip"],
                }),
            ))
        })
        .collect())
}

/// Shortlist via existing indexes. A later contradictory observation revokes
/// the IP even when a client is paging through an older row cutoff.
pub async fn matching(
    conn: &mut PgConnection,
    rows: Rows,
    requested: [Option<IpAddr>; 3],
    from: Option<DateTime<Utc>>,
    to: Option<DateTime<Utc>>,
) -> sqlx::Result<[Vec<i64>; 3]> {
    let ips: Vec<String> = requested.iter().flatten().map(IpAddr::to_string).collect();
    if ips.is_empty() {
        return Ok(Default::default());
    }
    let ids = sqlx::query_scalar::<_, i64>(include_str!("direct_ip_candidates.sql"))
        .bind(ips)
        .bind(from)
        .bind(to)
        .bind(matches!(rows, Rows::Logs))
        .fetch_all(&mut *conn)
        .await?;
    let proofs = project(conn, rows, &ids).await?;
    Ok(requested.map(|ip| {
        proofs
            .iter()
            .filter_map(|(&id, proof)| {
                let verified = proof["status"] == "VERIFIED"
                    && proof["scope"] == "INVESTIGATION_ONLY"
                    && proof["prevention_eligible"] == false;
                let observed = proof["client_ip"].as_str()?.parse::<IpAddr>().ok()?;
                (verified && Some(observed) == ip).then_some(id)
            })
            .collect()
    }))
}
