//! Authenticated, read-only views of canonical observations (not attack labels).
use crate::*;
use events::CanonicalEvent;
use serde_json::{Value, json};

#[derive(Default, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct AuditQuery {
    limit: Option<i64>,
    offset: Option<i64>,
    from: Option<DateTime<Utc>>,
    to: Option<DateTime<Utc>>,
    source: Option<String>,
    client_ip: Option<IpAddr>,
    uri_path: Option<String>,
    status_code: Option<i32>,
    request_id: Option<String>,
    http_method: Option<String>,
}

impl AuditQuery {
    fn validate(&self) -> Result<(i64, i64), ApiError> {
        let limit = self.limit.unwrap_or(25);
        let offset = self.offset.unwrap_or(0);
        if !(1..=200).contains(&limit) || !(0..=1_000_000).contains(&offset) {
            return Err(bad_request("limit phải từ 1–200; offset từ 0–1000000"));
        }
        if matches!((self.from, self.to), (Some(from), Some(to)) if from >= to) {
            return Err(bad_request(
                "Thời gian bắt đầu phải trước thời gian kết thúc",
            ));
        }
        if self
            .source
            .as_deref()
            .is_some_and(|s| !matches!(s, "STUDENT_AUDIT" | "NGINX" | "SURICATA"))
        {
            return Err(bad_request("Nguồn sự kiện không hợp lệ"));
        }
        if self.status_code.is_some_and(|s| !(100..=599).contains(&s)) {
            return Err(bad_request("Mã HTTP phải từ 100–599"));
        }
        if self
            .request_id
            .as_deref()
            .is_some_and(|s| !events::valid_request_id(s))
        {
            return Err(bad_request("Request ID không hợp lệ"));
        }
        if self
            .uri_path
            .as_deref()
            .is_some_and(|s| s.is_empty() || s.len() > 512 || s.chars().any(char::is_control))
        {
            return Err(bad_request(
                "Endpoint phải từ 1–512 byte, không chứa ký tự điều khiển",
            ));
        }
        if self.http_method.as_deref().is_some_and(|s| {
            !matches!(
                s,
                "GET"
                    | "HEAD"
                    | "OPTIONS"
                    | "POST"
                    | "PUT"
                    | "PATCH"
                    | "DELETE"
                    | "CONNECT"
                    | "TRACE"
                    | "OTHER"
            )
        }) {
            return Err(bad_request("HTTP method không hợp lệ"));
        }
        Ok((limit, offset))
    }
}

#[derive(Deserialize, FromRow)]
pub(crate) struct StoredEvent {
    id: i64,
    occurred_at: DateTime<Utc>,
    observed_at: DateTime<Utc>,
    canonical: Value,
}

impl StoredEvent {
    fn safe_event(&self) -> Result<CanonicalEvent, ApiError> {
        // Deserialize into the strict contract before returning anything. Unknown
        // fields, bodies, raw credentials and malformed identities never pass through.
        let event: CanonicalEvent = serde_json::from_value(self.canonical.clone())
            .map_err(|_| api_error("Stored canonical event does not match Schema v1"))?;
        event
            .display_view()
            .map_err(|_| api_error("Stored canonical event failed validation"))
    }

    pub(crate) fn summary(&self) -> Result<Value, ApiError> {
        let e = self.safe_event()?;
        Ok(
            json!({"id":self.id,"occurred_at":self.occurred_at,"observed_at":self.observed_at,
            "source":e.source,"request_id":e.request_id,"client_ip":e.client_ip,
            "http_method":e.http_method,"uri_path":e.uri_path,"status_code":e.status_code,
            "latency_ms":e.latency_ms,"event_type":e.event_type,"outcome":e.outcome,"role":e.role}),
        )
    }
}

pub async fn list(
    State(state): State<AppState>,
    Query(q): Query<AuditQuery>,
) -> Result<Json<Value>, ApiError> {
    let (limit, offset) = q.validate()?;
    // One statement gives the count and page the same PostgreSQL snapshot.
    let page = sqlx::query_scalar::<_, Value>(include_str!("application_audit.sql"))
        .bind(limit)
        .bind(offset)
        .bind(q.from)
        .bind(q.to)
        .bind(q.source)
        .bind(q.client_ip.map(|ip| ip.to_string()))
        .bind(q.uri_path)
        .bind(q.status_code)
        .bind(q.request_id)
        .bind(q.http_method)
        .fetch_one(&state.pool)
        .await
        .map_err(api_error)?;
    let rows: Vec<StoredEvent> = serde_json::from_value(page["items"].clone())
        .map_err(|_| api_error("Invalid application audit page"))?;
    let items = rows
        .iter()
        .map(StoredEvent::summary)
        .collect::<Result<Vec<_>, _>>()?;
    let watchers = state.watchers.read().await;
    let sources = watchers.iter().map(|(source, w)| (source.clone(), json!({
        "state":w.state,"last_success_at":w.last_success_at,"last_data_at":w.last_data_at,
        "pending_bytes":w.pending_bytes,"error_present":w.error.is_some()
    }))).collect::<BTreeMap<_, _>>();
    Ok(Json(
        json!({"items":items,"total":page["total"],"limit":limit,"offset":offset,
        "collection":{"enabled":state.ingestion.collect_all,
            "retention_days":state.ingestion.retention_days,"max_events":state.ingestion.max_events,
            "watchers":sources}}),
    ))
}

pub async fn detail(
    State(state): State<AppState>,
    Path(id): Path<i64>,
) -> Result<Json<Value>, ApiError> {
    let row = sqlx::query_as::<_, StoredEvent>(
        "SELECT id,occurred_at,observed_at,canonical FROM normalized_events WHERE id=$1",
    )
    .bind(id)
    .fetch_optional(&state.pool)
    .await
    .map_err(api_error)?
    .ok_or_else(|| {
        (
            StatusCode::NOT_FOUND,
            Json(json!({"message":"Không tìm thấy sự kiện audit"})),
        )
    })?;
    let event = row.safe_event()?;
    let direct_attribution = if event.source == "SURICATA" {
        let mut conn = state.pool.acquire().await.map_err(api_error)?;
        crate::direct_attribution::project(&mut conn, crate::direct_attribution::Rows::Logs, &[id])
            .await.map_err(api_error)?.remove(&id)
    } else {
        None
    };
    let request_id = if event.source == "SURICATA" {
        sqlx::query_scalar::<_, String>(
            "SELECT s.request_id FROM suricata_lua_shadow s JOIN request_correlations c USING (request_id)
             WHERE s.generation=$1 AND s.flow_id=$2 AND s.tx_id=$3
               AND s.proof_present AND s.receipt_present AND NOT s.mismatched
               AND c.result->>'status'='MATCHED' AND c.result->'late_event'='false'::jsonb AND c.result->>'sensor_instance'=s.generation
               AND c.result->>'flow_id'=s.flow_id AND c.result->>'tx_id'=s.tx_id::text",
        )
        .bind(event.source_instance.strip_prefix("suricata-"))
        .bind(&event.flow_id)
        .bind(event.suricata_origin.as_ref().and_then(|o| i64::try_from(o.tx_id?).ok()))
        .fetch_optional(&state.pool)
        .await
        .map_err(api_error)?
    } else {
        event.request_id.clone()
    };
    let binding = if let Some(rid) = &request_id {
        investigation::binding_for(&state.pool, rid)
            .await
            .map_err(api_error)?
            .filter(|b| {
                let member = match event.source.as_str() {
                    "NGINX" => "edge",
                    "STUDENT_AUDIT" => "audit",
                    "SURICATA" => "sensor",
                    _ => return false,
                };
                b[member]["event_id"] == event.event_id
                    && b[member]["source_instance"] == event.source_instance
            })
    } else {
        None
    };
    let verified = binding
        .as_ref()
        .filter(|proof| proof["status"] == "VERIFIED");
    let related = if let (Some(request_id), Some(proof)) = (&request_id, verified) {
        sqlx::query_as::<_, StoredEvent>("SELECT id,occurred_at,observed_at,canonical FROM normalized_events WHERE request_id=$1 AND id<>$2 AND ((source='NGINX' AND source_instance=$3 AND source_event_id=$4) OR (source='STUDENT_AUDIT' AND source_instance=$5 AND source_event_id=$6)) ORDER BY occurred_at DESC,id DESC LIMIT 10")
            .bind(request_id).bind(id).bind(proof["edge"]["source_instance"].as_str()).bind(proof["edge"]["event_id"].as_str()).bind(proof["audit"]["source_instance"].as_str()).bind(proof["audit"]["event_id"].as_str()).fetch_all(&state.pool).await.map_err(api_error)?
            .iter().map(StoredEvent::summary).collect::<Result<Vec<_>, _>>()?
    } else {
        Vec::new()
    };
    let detections: Vec<(i64, String, i16, String)> = sqlx::query_as(
        "SELECT a.id,a.rule_name,a.severity,a.evidence FROM security_alerts a
         LEFT JOIN detector_alert_links l ON l.alert_id=a.id
         WHERE a.source=$1 AND (
           (l.link_basis='REQUEST_ID' AND l.request_id=$2 AND l.source_instance=$3
              AND (SELECT count(*)=1 FROM normalized_events WHERE request_id=$2 AND source=$1 AND source_instance=$3))
           OR ($1='SURICATA' AND a.event_key=(SELECT event_key FROM normalized_events WHERE id=$4)||':SURICATA')
         )
         ORDER BY a.id DESC LIMIT 10",
    )
    .bind(&event.source)
    .bind(&request_id)
    .bind(&event.source_instance)
    .bind(id)
    .fetch_all(&state.pool)
    .await
    .map_err(api_error)?;
    let detections: Vec<_> = detections
        .into_iter()
        .map(|(id, rule, severity, raw)| {
            let record = crate::events::alert_evidence(&raw, &event.source);
            let evidence = record
                .filter(|value| value.get("schema_version").is_none())
                .and_then(|value| serde_json::to_string_pretty(&value).ok());
            json!({"id":id,"rule":rule,"severity":severity,"evidence_json":evidence})
        })
        .collect();
    let canonical = crate::events::canonical_evidence(row.canonical).map_err(api_error)?;
    let direct = json!({"source":event.source,"src_ip":event.client_ip,"dest_ip":event.dest_ip,
        "proto":event.transport,"client_ip":event.client_ip,
        "client_ip_verified":event.suricata_origin.as_ref().map(|o|o.client_ip_verified),
        "evidence":canonical.to_string()});
    let tx_id = event
        .suricata_origin
        .as_ref()
        .and_then(|origin| origin.tx_id);
    let basis = match (event.source.as_str(), tx_id) {
        ("SURICATA", Some(_)) => "SENSOR_TRANSACTION",
        ("SURICATA", None) => "FLOW_CONTEXT",
        _ => "SOURCE_EVENT",
    };
    let mut net = investigation::network(
        &json!({"alert":direct,"linked_request_evidence":binding,"link":{"basis":basis,"tx_id":tx_id}}),
        Some(&canonical),
    );
    net["canonical_scope"] = json!("SOURCE_EVENT");
    let canonical_json = serde_json::to_string_pretty(&canonical).map_err(api_error)?;
    Ok(Json(
        json!({"id":id,"occurred_at":row.occurred_at,"observed_at":row.observed_at,
        "canonical":canonical,"canonical_json":canonical_json,"transaction_id_text":tx_id.map(|id|id.to_string()),"network":net,"request_evidence":binding,"analysis_request_id":verified.map(|b| &b["request_id"]),
        "direct_attribution":direct_attribution,"detections":detections,"related":related}),
    ))
}
