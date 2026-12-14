//! Read-only operator view over canonical events and the current AI receipt stream.
use crate::*;
use serde_json::{Value, json};

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct LogQuery {
    limit: Option<i64>,
    offset: Option<i64>,
    from: Option<DateTime<Utc>>,
    to: Option<DateTime<Utc>>,
    snapshot: Option<DateTime<Utc>>,
    source: Option<String>,
    search: Option<String>,
    endpoint: Option<String>,
    client_ip: Option<IpAddr>,
    request_id: Option<String>,
    http_method: Option<String>,
    status_code: Option<i32>,
    role: Option<String>,
    inference: Option<String>,
    flow_id: Option<String>,
    tx_id: Option<String>,
    same_ip: Option<IpAddr>,
    omit: Option<String>,
}

impl LogQuery {
    fn validate(&self, from: DateTime<Utc>) -> Result<(i64, i64), ApiError> {
        let limit = self.limit.unwrap_or(25);
        let offset = self.offset.unwrap_or(0);
        if !(1..=200).contains(&limit) || !(0..=1_000_000).contains(&offset) {
            return Err(bad_request("Phân trang ngoài giới hạn"));
        }
        if self.to.is_some_and(|to| from >= to) {
            return Err(bad_request(
                "Thời gian bắt đầu phải trước thời gian kết thúc",
            ));
        }
        if self
            .source
            .as_deref()
            .is_some_and(|s| !matches!(s, "SURICATA" | "NGINX" | "STUDENT_AUDIT" | "AI"))
            || self.status_code.is_some_and(|s| !(100..=599).contains(&s))
            || self
                .request_id
                .as_deref()
                .is_some_and(|s| !events::valid_request_id(s))
            || [
                &self.search,
                &self.endpoint,
                &self.http_method,
                &self.role,
                &self.inference,
            ]
            .into_iter()
            .flatten()
            .any(|s| s.is_empty() || s.len() > 512 || s.chars().any(char::is_control))
            || [&self.flow_id, &self.tx_id]
                .into_iter()
                .flatten()
                .any(|s| s.parse::<u64>().is_err())
        {
            return Err(bad_request("Điều kiện lọc không hợp lệ"));
        }
        Ok((limit, offset))
    }
}

// Only the first page without a detail filter needs to be refreshed on
// every ingestion burst. Limit each source before doing lateral attribution,
// and reuse the normal projection so privacy and ambiguity rules are identical.
fn page_sql(q: &LogQuery) -> &'static str {
    const FULL: &str = include_str!("monitoring.sql");
    static FIRST: std::sync::LazyLock<String> = std::sync::LazyLock::new(|| {
        FULL.replace("/*event_stream*/ normalized_events", "(
          SELECT id, source, occurred_at, observed_at, event_type, uri_path, request_id, client_ip,
                 http_method, status_code, canonical
          FROM normalized_events
          WHERE occurred_at >= $3 AND ($4 IS NULL OR occurred_at < $4)
            AND observed_at <= (SELECT snapshot FROM args)
            AND ($6 IS NULL OR source=$6)
          ORDER BY occurred_at DESC, source, id::text DESC LIMIT $1
        )")
        .replace("/*receipt_stream*/ https_research_observations", "(
          SELECT * FROM https_research_observations
          WHERE received_at >= $3 AND ($4 IS NULL OR received_at < $4)
            AND received_at <= (SELECT snapshot FROM args)
            AND ($6 IS NULL OR $6='AI')
            AND observation->>'version'=$14 AND observation->>'model_sha256'=$15
          ORDER BY received_at DESC, request_id DESC LIMIT $1
        )")
        .replace("SELECT source, count(*) AS total FROM candidates GROUP BY source",
                 include_str!("monitoring_window.sql"))
    });
    if q.offset.unwrap_or_default() == 0 && q.client_ip.is_none() && q.same_ip.is_none()
        && q.status_code.is_none() && [&q.search, &q.endpoint, &q.request_id, &q.http_method,
            &q.role, &q.inference, &q.flow_id, &q.tx_id, &q.omit].iter().all(|f| f.is_none()) {
        FIRST.as_str()
    } else {
        FULL
    }
}

pub async fn list(
    State(state): State<AppState>,
    Query(q): Query<LogQuery>,
) -> Result<Json<Value>, ApiError> {
    let from = q.from.unwrap_or(DateTime::<Utc>::UNIX_EPOCH);
    let (limit, offset) = q.validate(from)?;
    let omitted = activity_history::exclusion(q.same_ip, q.from, q.to, q.omit.as_deref(), false)?;
    let (model, digest) = https_research::candidate_identity(state.ingestion.ai_v4_since);
    use crate::direct_attribution::{self, Rows};
    let mut tx = direct_attribution::snapshot(&state.pool).await.map_err(api_error)?;
    let [direct_search, direct_exact, direct_related] = direct_attribution::matching(
        &mut tx, Rows::Logs,
        [direct_attribution::search_ip(q.search.as_deref()), q.client_ip, q.same_ip],
        q.from, q.to,
    ).await.map_err(api_error)?;
    let mut result = sqlx::query_scalar::<_, Value>(page_sql(&q))
        .bind(limit)
        .bind(offset)
        .bind(from)
        .bind(q.to)
        .bind(q.snapshot)
        .bind(q.source)
        .bind(q.search)
        .bind(q.endpoint)
        .bind(q.client_ip.map(|ip| ip.to_string()))
        .bind(q.request_id)
        .bind(q.http_method)
        .bind(q.status_code)
        .bind(q.role)
        .bind(model)
        .bind(digest)
        .bind(q.inference)
        .bind(q.flow_id)
        .bind(q.tx_id)
        .bind(q.same_ip.map(|ip| ip.to_string()))
        .bind(omitted.map(|record| record.0))
        .bind(omitted.map(|record| record.1))
        .bind(direct_search)
        .bind(direct_exact)
        .bind(direct_related)
        .fetch_one(&mut *tx)
        .await
        .map_err(api_error)?;
    let ids: Vec<_> = result["items"].as_array().into_iter().flatten()
        .filter(|row| row["source"] == "SURICATA")
        .filter_map(|row| row["event"]["id"].as_i64())
        .collect();
    let mut attribution = direct_attribution::project(&mut tx, Rows::Logs, &ids)
        .await.map_err(api_error)?;
    tx.commit().await.map_err(api_error)?;
    for row in result["items"].as_array_mut().into_iter().flatten() {
        let record = row
            .as_object_mut()
            .ok_or_else(|| api_error("Invalid monitoring row"))?;
        let event = record.remove("event").unwrap_or(Value::Null);
        let mut analysis = record.remove("analysis").unwrap_or(Value::Null);
        if let Some(fields) = analysis.as_object_mut() {
            // The receipt relation is keyed by a 128-bit request ID, not a serial.
            // Keep the decimal projection for existing clients. The five-digit
            // label may repeat; navigation always uses the full receipt key.
            if let Some(id) = fields.get("request_id").and_then(Value::as_str)
                .filter(|id| id.len() == 32).and_then(|id| u128::from_str_radix(id, 16).ok())
            {
                fields.insert("id_text".into(), json!(id.to_string()));
                fields.insert("display_id".into(), json!(format!("{:05}", id % 100_000)));
            }
            let edge = fields
                .remove("edge")
                .and_then(|value| events::canonical_evidence(value).ok());
            if let Some(edge) = edge {
                for key in ["client_ip", "http_method", "uri_path", "status_code"] {
                    fields.insert(key.into(), edge[key].clone());
                }
                if edge["client_ip"].is_string() {
                    fields.insert("attribution".into(), json!("OBSERVED"));
                }
            }
            record.insert("data".into(), analysis);
        } else {
            let event: application_audit::StoredEvent = serde_json::from_value(event)
                .map_err(|_| api_error("Invalid canonical observation"))?;
            let mut summary = event.summary()?;
            if let Some(proof) = summary["id"].as_i64().and_then(|id| attribution.remove(&id)) {
                summary["direct_attribution"] = proof;
            }
            record.insert("data".into(), summary);
        }
    }
    result["retention_days"] = json!(state.ingestion.retention_days);
    Ok(Json(result))
}
