mod activity_history;
mod ai_shadow;
#[cfg(test)]
mod ai_verdict_contract;
mod application_audit;
mod application_detection;
mod auth;
mod aws_firewall;
#[cfg(feature = "isolated-c2")]
mod c2_ingress;
mod controlled_prevention;
mod detection;
mod events;
mod firewall;
mod https_research;
mod hybrid;
#[cfg(feature = "dev-hybrid-review")]
mod hybrid_review;
mod ingest;
mod investigation;
mod direct_attribution;
mod lua_shadow;
mod metrics;
mod monitoring;
mod network;
mod nginx_detection;
mod operations;
mod peer_acceptance;
mod pipeline;
mod prevention;
mod public_auto;
#[cfg(test)]
mod prevention_simulation;
mod realtime;
mod security_detection;
mod suricata_origin;
mod three_source;
#[cfg(test)]
mod transaction_proof;
mod triage;
use anyhow::{Context, Result, bail};
use axum::{
    Extension, Json, Router,
    extract::{Path, Query, State},
    http::{StatusCode, header},
    middleware,
    response::Response,
    routing::{delete, get, post},
};
use chrono::{DateTime, Utc};
use regex::Regex;
use serde::{Deserialize, Serialize};
use sqlx::{FromRow, PgPool, postgres::PgPoolOptions};
use std::{
    collections::BTreeMap,
    env,
    net::IpAddr,
    sync::{Arc, OnceLock},
};
use tokio::sync::RwLock;
use tower_http::{services::ServeDir, trace::TraceLayer};
use tracing::{info, warn};
#[derive(Clone)]
struct AppState {
    pool: PgPool,
    ingestion: Arc<ingest::Config>,
    sensor_id: String,
    safety: Arc<network::Safety>,
    auth: auth::Auth,
    policy: PolicyEngine,
    firewall_cmd: String,
    whitelist: Arc<Vec<IpAddr>>,
    watchers: Arc<RwLock<BTreeMap<String, ingest::WatcherStatus>>>,
}
type ApiError = (StatusCode, Json<serde_json::Value>);
fn api_error(e: impl std::fmt::Display) -> ApiError {
    tracing::error!(error=%e, "request failed");
    (
        StatusCode::INTERNAL_SERVER_ERROR,
        Json(serde_json::json!({"message":"Operation failed; check server logs and audit status"})),
    )
}
fn bad_request(e: impl std::fmt::Display) -> ApiError {
    (
        StatusCode::BAD_REQUEST,
        Json(serde_json::json!({"message":e.to_string()})),
    )
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum EventPolicyDecision {
    /// Pure observation / logging only - do not invoke firewall.
    AlertOnly,
    /// Qualified for automated active response (kernel dropping).
    EligibleForAutoBlock,
}

#[derive(Debug, Clone)]
pub struct PolicyEngine {
    pub auto_block_enabled: bool,
    pub allowed_sids: Vec<u32>,
    pub allow_nginx_sqli: bool,
}

impl PolicyEngine {
    pub fn new(auto_block_enabled: bool, allowed_sids: Vec<u32>, allow_nginx_sqli: bool) -> Self {
        Self {
            auto_block_enabled,
            allowed_sids,
            allow_nginx_sqli,
        }
    }

    pub fn from_env() -> Self {
        let auto_block_enabled = env::var("AUTO_BLOCK")
            .unwrap_or_else(|_| "false".into())
            .parse::<bool>()
            .unwrap_or(false);

        // Default response candidate: SQLi only; SYN burst is an observation, not proof of scan.
        // Can be overridden or extended via AUTO_BLOCK_SIDS="1000001,1000002"
        let sids_str = env::var("AUTO_BLOCK_SIDS").unwrap_or_else(|_| "1000002".into());
        let allowed_sids: Vec<u32> = sids_str
            .split(',')
            .filter_map(|s| s.trim().parse::<u32>().ok())
            .collect();

        let allow_nginx_sqli = env::var("AUTO_BLOCK_NGINX_SQLI")
            .unwrap_or_else(|_| "true".into())
            .parse::<bool>()
            .unwrap_or(true);

        Self {
            auto_block_enabled,
            allowed_sids,
            allow_nginx_sqli,
        }
    }

    /// Evaluates whether an incoming Suricata event qualifies for AUTO-BLOCK or is ALERT-only
    pub fn evaluate_suricata(&self, signature_id: Option<u32>) -> EventPolicyDecision {
        if !self.auto_block_enabled {
            return EventPolicyDecision::AlertOnly;
        }
        let Some(sid) = signature_id else {
            return EventPolicyDecision::AlertOnly;
        };
        if self.allowed_sids.contains(&sid) {
            EventPolicyDecision::EligibleForAutoBlock
        } else {
            EventPolicyDecision::AlertOnly
        }
    }

    /// Evaluates whether an incoming Nginx WAF event qualifies for AUTO-BLOCK or is ALERT-only
    pub fn evaluate_nginx(&self) -> EventPolicyDecision {
        if self.auto_block_enabled && self.allow_nginx_sqli {
            EventPolicyDecision::EligibleForAutoBlock
        } else {
            EventPolicyDecision::AlertOnly
        }
    }
}

#[derive(Debug, Serialize, FromRow)]
struct BlockedIpRow {
    #[serde(flatten)]
    context: serde_json::Value,
    ip: String,
    reason: String,
    blocked_at: DateTime<Utc>,
    unblocked_at: Option<DateTime<Utc>>,
    active: bool,
    expires_at: Option<DateTime<Utc>>,
}

#[derive(Debug, Deserialize)]
struct AlertQuery {
    limit: Option<i64>,
    offset: Option<i64>,
    search: Option<String>,
    severity: Option<i16>,
    from: Option<DateTime<Utc>>,
    to: Option<DateTime<Utc>>,
    source: Option<String>,
    action: Option<String>,
    dest_ip: Option<std::net::IpAddr>,
    triage_status: Option<String>,
    rule_code: Option<String>,
    client_ip: Option<IpAddr>,
    snapshot: Option<DateTime<Utc>>,
    facets: Option<bool>,
    same_ip: Option<IpAddr>,
    omit: Option<String>,
}

#[derive(Debug, Deserialize)]
struct BlockRequest {
    manual_alert_id: Option<i64>,
    ip: String,
    reason: String,
    event_id: Option<i64>,
    ttl_seconds: Option<u64>,
}

#[derive(Debug, Serialize)]
struct RuleInfo {
    sid: u32,
    name: &'static str,
    category: &'static str,
    severity: i16,
    auto_block_eligible: bool,
}

#[cfg(test)]
#[derive(Debug)]
struct NginxRequest {
    src_ip: IpAddr,
    target: String,
}

#[cfg(test)]
static NGINX_LOG_RE: OnceLock<Regex> = OnceLock::new();
#[cfg(test)]
static SQLI_RE: OnceLock<Regex> = OnceLock::new();

#[tokio::main]
async fn main() -> Result<()> {
    if env::args().any(|a| a == "--hash-password") {
        return auth::print_password_hash();
    }
    #[cfg(feature = "dev-hybrid-review")]
    if env::args().nth(1).as_deref() == Some("--dev-edge-gate") {
        return hybrid_review::serve_edge_gate().await;
    }
    #[cfg(feature = "dev-hybrid-review")]
    if matches!(
        env::args().nth(1).as_deref(),
        Some("--dev-auto-canary" | "--native-adaptive-plan")
    ) {
        let rules = |i| {
            env::args()
                .nth(i)
                .unwrap_or_default()
                .split(',')
                .filter(|s| !s.is_empty())
                .map(String::from)
                .collect::<Vec<_>>()
        };
        let pool = PgPoolOptions::new()
            .max_connections(1)
            .connect(&env::var("DATABASE_URL")?)
            .await?;
        println!(
            "{}",
            if env::args().nth(1).as_deref() == Some("--native-adaptive-plan") {
                let policy =
                    serde_json::from_str(&env::args().nth(4).context("Missing native threshold")?)?;
                serde_json::to_string(
                    &hybrid_review::adaptive_plan(&pool, &rules(2), &rules(3), Some(&policy))
                        .await?,
                )?
            } else {
                serde_json::to_string(
                    &hybrid_review::auto_canary(&pool, &rules(2), &rules(3)).await?,
                )?
            }
        );
        return Ok(());
    }
    #[cfg(feature = "dev-hybrid-review")]
    if matches!(
        env::args().nth(1).as_deref(),
        Some("--dev-session-plan" | "--dev-action-plan")
    ) {
        let rid = env::args().nth(2).context("request ID required")?;
        anyhow::ensure!(events::valid_request_id(&rid), "invalid request ID");
        let pool = PgPoolOptions::new()
            .max_connections(1)
            .connect(&env::var("DATABASE_URL")?)
            .await?;
        let action = if env::args().nth(1).as_deref() == Some("--dev-session-plan") {
            "BLOCK_SESSION".into()
        } else {
            env::args().nth(3).context("action required")?
        };
        println!(
            "{}",
            hybrid_review::action_plan(&pool, &rid, &action).await?
        );
        return Ok(());
    }
    dotenvy::dotenv().ok();
    tracing_subscriber::fmt()
        .with_env_filter(env::var("RUST_LOG").unwrap_or("info".into()))
        .init();
    let auth = auth::Auth::from_env()?;
    if env::args().any(|a| a == "--check-config") {
        info!("Authentication configuration is valid");
        return Ok(());
    }
    let pool = PgPoolOptions::new()
        .max_connections(10)
        .connect(&env::var("DATABASE_URL")?)
        .await?;
    let migrations = sqlx::migrate!("./migrations");
    if env::var("WS_NATIVE_SCHEMA_CHECK_ONLY").as_deref() == Ok("1") {
        let applied: Vec<(i64, Vec<u8>, bool)> = sqlx::query_as(
            "SELECT version, checksum, success FROM _sqlx_migrations ORDER BY version",
        )
        .fetch_all(&pool)
        .await?;
        anyhow::ensure!(
            applied.len() == migrations.iter().count()
                && applied
                    .iter()
                    .zip(migrations.iter())
                    .all(|((v, c, ok), m)| *ok
                        && *v == m.version
                        && c.as_slice() == m.checksum.as_ref()),
            "Native database migration checksum mismatch"
        );
    } else {
        migrations.run(&pool).await?;
    }
    let whitelist = env::var("IP_WHITELIST")
        .unwrap_or("127.0.0.1,192.168.10.1,192.168.20.1,192.168.20.10".into())
        .split(',')
        .filter(|s| !s.trim().is_empty())
        .map(|s| s.trim().parse())
        .collect::<std::result::Result<Vec<IpAddr>, _>>()?;
    let state = AppState {
        pool,
        ingestion: Arc::new(ingest::Config::from_env()?),
        sensor_id: env::var("SECURITY_SENSOR_ID").unwrap_or_else(|_| "local".into()),
        safety: Arc::new(network::Safety::from_env().await?),
        auth,
        policy: PolicyEngine::from_env(),
        firewall_cmd: env::var("PBL4_FIREWALL_CMD")
            .unwrap_or("/usr/local/bin/pbl4-firewall".into()),
        whitelist: Arc::new(whitelist),
        watchers: Default::default(),
    };
    anyhow::ensure!(
        events::valid_request_id(&state.sensor_id),
        "SECURITY_SENSOR_ID must be 1..128 safe ASCII characters"
    );
    let mut sources = vec![
        (
            "SURICATA",
            env::var("SURICATA_EVE_PATH").unwrap_or("/var/log/suricata/eve.json".into()),
        ),
        (
            "NGINX",
            env::var("NGINX_ACCESS_PATH").unwrap_or("/var/log/nginx/access.log".into()),
        ),
    ];
    if let Ok(path) = env::var("SURICATA_HTTP_PATH")
        && !path.trim().is_empty()
    {
        anyhow::ensure!(
            state.ingestion.suricata_origin.post_proxy
                && state.ingestion.suricata_origin.generation_host,
            "The HTTP metadata input requires a generation-bound post-proxy sensor"
        );
        sources.push(("SURICATA_HTTP", path));
    }
    if let Ok(path) = env::var("SURICATA_LUA_PATH")
        && !path.trim().is_empty()
    {
        anyhow::ensure!(
            aws_firewall::observation_profile_allowed(),
            "Lua metadata requires OFF or an attested AWS prevention profile"
        );
        sources.push(("SURICATA_LUA", path));
    }
    if let Ok(path) = env::var("STUDENT_AUDIT_LOG_PATH")
        && !path.trim().is_empty()
    {
        sources.push(("STUDENT_AUDIT", path));
    }
    if let Ok(path) = env::var("AI_HTTPS_RESULTS_PATH")
        && !path.trim().is_empty()
    {
        sources.push(("HTTPS_RESEARCH", path));
    }
    if !operations::aws_staging()
        && let Ok(path) = env::var("AI_SHADOW_RESULTS_PATH")
        && !path.trim().is_empty()
    {
        sources.push(("AI_SHADOW", path));
    }
    if let Ok(path) = env::var("THREE_SOURCE_RESULTS_PATH")
        && !path.trim().is_empty()
    {
        sources.push(("THREE_SOURCE", path));
    }
    if !operations::aws_staging()
        && let Ok(path) = env::var("GLU207_RESULTS_PATH")
        && !path.trim().is_empty()
    {
        sources.push(("GLU207_SHADOW", path));
    }
    for (name, path) in sources {
        state
            .watchers
            .write()
            .await
            .insert(name.into(), ingest::WatcherStatus::default());
        tokio::spawn(ingest::watch(state.clone(), name.into(), path));
    }
    tokio::spawn(ingest::retention_worker(state.clone()));
    tokio::spawn(metrics::sample_resources());
    tokio::spawn(operations::monitor());
    if peer_acceptance::configured() {
        tokio::spawn(peer_acceptance::worker(state.clone()));
    } else {
        tokio::spawn(firewall::worker(state.clone()));
    }
    tokio::spawn(realtime::listen(state.pool.clone()));
    tokio::spawn(hybrid::worker(state.clone()));
    let addr = env::var("APP_ADDR").unwrap_or("127.0.0.1:3000".into());
    let listener = tokio::net::TcpListener::bind(&addr).await?;
    info!(%addr, "security dashboard starting");
    axum::serve(
        listener,
        router(state).into_make_service_with_connect_info::<std::net::SocketAddr>(),
    )
    .with_graceful_shutdown(async {
        let _ = tokio::signal::ctrl_c().await;
    })
    .await?;
    Ok(())
}
fn router(state: AppState) -> Router {
    let api = Router::new()
        .route(
            "/api/auth/me",
            get(|Extension(user): Extension<auth::Identity>| async { Json(user) }),
        )
        .route("/api/auth/logout", post(auth::logout))
        .route("/api/alerts", get(list_alerts))
        .route("/api/alerts/search", get(search_alerts))
        .route("/api/alerts/{id}", get(alert_detail))
        .route("/api/alerts/{id}/triage", post(triage::update))
        .route(
            "/api/alerts/{id}/block-eligibility",
            get(prevention::evaluate),
        )
        .route("/api/stats", get(metrics::stats))
        .route("/api/events", get(realtime::events))
        .route("/api/pipeline/window", get(pipeline::metrics))
        .route("/api/status", get(metrics::status))
        .route("/api/ready", get(metrics::readiness))
        .route("/api/ready/monitoring", get(metrics::monitoring_readiness))
        .route("/api/rules", get(api_rules))
        .route(
            "/api/prevention/proposals",
            get(prevention::proposals).post(prevention::propose),
        )
        .route(
            "/api/prevention/proposals/{id}/review",
            post(prevention::review),
        )
        .route("/api/blocked-ips", get(firewall::list).post(block_ip))
        .route("/api/blocked-ips/{ip}", delete(unblock_ip))
        .route("/api/audit", get(firewall::audit))
        .route("/api/application-audit", get(application_audit::list))
        .route("/api/monitoring/logs", get(monitoring::list))
        .route("/api/logs", get(monitoring::list))
        .route("/api/ai/funnel", get(https_research::funnel))
        .route("/api/ai", get(https_research::report))
        .route("/api/hybrid-incidents", get(hybrid::list))
        .route("/api/hybrid-proposals/{id}/approve", post(hybrid::approve))
        .route(
            "/api/application-audit/{id}",
            get(application_audit::detail),
        );
    let api = if operations::aws_staging() {
        api
    } else {
        api.route("/api/ai-shadow", get(ai_shadow::list)).route(
            "/api/prevention/ai-verdict",
            post(controlled_prevention::intake),
        )
    };
    let api = api.route_layer(middleware::from_fn_with_state(state.clone(), auth::guard));
    Router::new()
        .merge(api)
        .route("/api/auth/login", post(auth::login))
        .route(
            "/health",
            get(|| async { Json(serde_json::json!({"status":"alive"})) }),
        )
        .fallback_service(ServeDir::new("frontend/dist").append_index_html_on_directories(true))
        .layer(middleware::map_response(html_cache_control))
        .layer(axum::extract::DefaultBodyLimit::max(16 * 1024))
        .layer(TraceLayer::new_for_http())
        .with_state(state)
}
async fn html_cache_control(mut response: Response) -> Response {
    let headers = response.headers_mut();
    if headers
        .get(header::CONTENT_TYPE)
        .and_then(|value| value.to_str().ok())
        .is_some_and(|value| value.split(';').next() == Some("text/html"))
    {
        headers.insert(
            header::CACHE_CONTROL,
            header::HeaderValue::from_static("no-cache"),
        );
    }
    response
}

async fn search_alerts(
    State(state): State<AppState>,
    Query(q): Query<AlertQuery>,
) -> Result<Json<serde_json::Value>, ApiError> {
    if matches!((q.from, q.to), (Some(from), Some(to)) if from >= to) {
        return Err(bad_request(
            "Thời gian bắt đầu phải trước thời gian kết thúc",
        ));
    }
    if q.triage_status
        .as_deref()
        .is_some_and(|s| !triage::valid_status(s))
    {
        return Err(bad_request("Trạng thái xử lý không hợp lệ"));
    }
    if [&q.search, &q.rule_code]
        .into_iter()
        .flatten()
        .any(|s| s.len() > 512 || s.chars().any(char::is_control))
        || q.offset.is_some_and(|offset| offset > 1_000_000)
    {
        return Err(bad_request("Điều kiện lọc ngoài giới hạn"));
    }
    let omitted = activity_history::exclusion(q.same_ip, q.from, q.to, q.omit.as_deref(), true)?;
    use direct_attribution::Rows;
    let mut tx = direct_attribution::snapshot(&state.pool).await.map_err(api_error)?;
    let ip_filters = [direct_attribution::search_ip(q.search.as_deref()), q.client_ip, q.same_ip];
    let mut matches = direct_attribution::matching(&mut tx, Rows::Alerts, ip_filters, q.from, q.to)
        .await.map_err(api_error)?;
    for (ids, ai_ids) in matches.iter_mut().zip(
        investigation::ai_alert_ip_matches(&mut tx, ip_filters, q.from, q.to).await.map_err(api_error)?
    ) {
        ids.extend(ai_ids);
    }
    let [projected_search, projected_exact, projected_related] = matches;
    let mut result = sqlx::query_scalar::<_, serde_json::Value>(include_str!("alert_search.sql"))
        .bind(q.limit.unwrap_or(50).clamp(1, 200))
        .bind(q.offset.unwrap_or(0).max(0))
        .bind(q.search)
        .bind(q.severity)
        .bind(q.from)
        .bind(q.to)
        .bind(q.source)
        .bind(q.action)
        .bind(q.dest_ip.map(|ip| ip.to_string()))
        .bind(q.triage_status)
        .bind(operations::aws_staging())
        .bind(q.rule_code)
        .bind(q.client_ip.map(|ip| ip.to_string()))
        .bind(q.snapshot)
        .bind(q.facets.unwrap_or(false))
        .bind(q.same_ip.map(|ip| ip.to_string()))
        .bind(omitted.map(|record| record.0))
        .bind(omitted.map(|record| record.1))
        .bind(projected_search)
        .bind(projected_exact)
        .bind(projected_related)
        .fetch_one(&mut *tx)
        .await
        .map_err(api_error)?;
    let ids: Vec<_> = result["items"].as_array().into_iter().flatten()
        .filter(|row| row["source"] == "SURICATA")
        .filter_map(|row| row["id"].as_i64())
        .collect();
    let mut attribution = direct_attribution::project(&mut tx, Rows::Alerts, &ids)
        .await.map_err(api_error)?;
    let ai_ids: Vec<_> = result["items"].as_array().into_iter().flatten()
        .filter(|row| row["source"] == "AI").filter_map(|row| row["id"].as_i64()).collect();
    let mut advisory = investigation::ai_alert_context(&mut tx, &ai_ids).await.map_err(api_error)?;
    tx.commit().await.map_err(api_error)?;
    for alert in result["items"].as_array_mut().into_iter().flatten() {
        sanitize_alert_evidence(alert);
        if let Some(context) = alert["id"].as_i64().and_then(|id| advisory.remove(&id)) {
            alert["ai_context"] = context;
        }
        if let Some(proof) = alert["id"].as_i64().and_then(|id| attribution.remove(&id)) {
            alert["direct_attribution"] = proof;
        }
    }
    Ok(Json(result))
}
pub(crate) fn sanitize_alert_evidence(alert: &mut serde_json::Value) {
    let record = alert_display_evidence(alert);
    if let Some(post) = record
        .as_ref()
        .and_then(|r| r["suricata_origin"]["post_proxy"].as_bool())
    {
        alert["suricata_post_proxy"] = post.into();
    }
    alert["evidence"] =
        serde_json::Value::String(record.map(|record| record.to_string()).unwrap_or_default());
}
fn alert_display_evidence(alert: &serde_json::Value) -> Option<serde_json::Value> {
    events::alert_evidence(alert["evidence"].as_str()?, alert["source"].as_str()?)
}
// Preserve the original array response for existing clients.
async fn list_alerts(
    state: State<AppState>,
    query: Query<AlertQuery>,
) -> Result<Json<serde_json::Value>, ApiError> {
    let Json(report) = search_alerts(state, query).await?;
    Ok(Json(report["items"].clone()))
}
async fn alert_detail(
    State(state): State<AppState>,
    Extension(actor): Extension<auth::Identity>,
    axum::extract::Path(id): axum::extract::Path<i64>,
) -> Result<Json<serde_json::Value>, ApiError> {
    let (model, digest) = https_research::candidate_identity(state.ingestion.ai_v4_since);
    let mut tx = direct_attribution::snapshot(&state.pool).await.map_err(api_error)?;
    let result = sqlx::query_scalar::<_, serde_json::Value>(&investigation::ALERT_DETAIL)
        .bind(id)
        .bind(operations::aws_staging())
        .bind(model)
        .bind(digest)
        .fetch_optional(&mut *tx)
        .await
        .map_err(api_error)?;
    let context = if result.as_ref().is_some_and(|row| row["alert"]["source"] == "AI") {
        investigation::ai_alert_context(&mut tx, &[id]).await.map_err(api_error)?.remove(&id)
    } else {
        None
    };
    let auto = match &result {
        Some(detail) if actor.role == "admin" => public_auto::explain(&mut tx, &state, detail).await.map_err(api_error)?,
        _ => None,
    };
    tx.commit().await.map_err(api_error)?;
    result
        .map(|mut detail| {
            if let Some(context) = context {
                detail["alert"]["ai_context"] = context;
            }
            if let Some(auto) = auto {
                detail["public_auto_check"] = auto;
            }
            let stored = alert_display_evidence(&detail["alert"]);
            if let Some(post) = stored.as_ref().and_then(|r|r["suricata_origin"]["post_proxy"].as_bool()) {
                detail["alert"]["suricata_post_proxy"] = post.into();
            }
            let is_canonical = stored
                .as_ref()
                .is_some_and(|v| v["schema_version"] == "1.0");
            let related = detail
                .as_object_mut()
                .and_then(|fields| fields.remove("linked_normalized"))
                .filter(|value| !value.is_null())
                .and_then(|value| events::canonical_evidence(value).ok());
            let normalized = if is_canonical {
                stored.as_ref()
            } else {
                related.as_ref()
            };
            let binding = detail.as_object_mut().and_then(|d| d.remove("request_binding"))
                .and_then(investigation::request_evidence);
            if let Some(proof) = &binding {
                let rules = proof["rules"].as_array().into_iter().flatten().filter(|r| r["id"] != id)
                    .map(|r| serde_json::json!({"id":r["id"],"occurred_at":r["occurred_at"],"rule_name":r["rule_code"],"severity":r["severity"],"source":r["source"],"basis":r["basis"]})).collect::<Vec<_>>();
                detail["related"]=serde_json::json!(rules);
            }
            detail["linked_request_json"] = serde_json::json!(binding.as_ref().and_then(|v| serde_json::to_string_pretty(v).ok()));
            detail["linked_request_evidence"] = serde_json::json!(binding);
            detail["sensor_http_observation"] = serde_json::json!(investigation::sensor_http(&detail, normalized));
            detail["direct_request_evidence"] = serde_json::json!(investigation::direct_evidence(&detail));
            let detail_fields = detail.as_object_mut().expect("detail object");
            detail_fields.remove("sensor_http_candidates");
            detail_fields.remove("sensor_source_instance");
            detail_fields.remove("direct_candidates");
            if detail["sensor_http_observation"]["status"] != "OBSERVED" {
                detail["sensor_siblings"] = serde_json::Value::Null;
            }
            let network=investigation::network(&detail,normalized);
            let student_audit_group = investigation::student_audit_group(
                &detail, stored.as_ref().filter(|_| !is_canonical), related.as_ref(), &network,
            );
            detail["investigation"]=serde_json::json!({
                "version":"1.0","network":network,"student_audit_group":student_audit_group,"normalized":normalized,"normalized_json_text":normalized.map(|v|v.to_string()),
                "detection":stored.as_ref().filter(|_|!is_canonical),
                "normalized_provenance":if is_canonical {"STORED_CANONICAL"}else if related.is_some() {"UNIQUE_REQUEST_SOURCE"}else{"UNAVAILABLE"},
                "source_evidence":{"status":"UNAVAILABLE","reason":"NO_RETAINED_RAW_REFERENCE"},
                "rule_code":detail["alert"]["rule_code"],"identity":detail["link"],
                "request_analysis":detail["request_analysis"],"source_evidence_projection":{"provenance":"STORED_ALERT_REDACTED","value":stored},
                "http_transactions":detail["suricata_http"],"execution_history":detail["firewall"]
            });
            detail["normalized_json"] =
                serde_json::json!(normalized.and_then(|v| serde_json::to_string_pretty(v).ok()));
            detail["detection_json"] = serde_json::json!(
                stored
                    .as_ref()
                    .filter(|_| !is_canonical)
                    .and_then(|v| serde_json::to_string_pretty(v).ok())
            );
            detail["alert"]["evidence"] =
                serde_json::json!(stored.map(|v| v.to_string()).unwrap_or_default());
            Json(detail)
        })
        .ok_or((
            StatusCode::NOT_FOUND,
            Json(serde_json::json!({"message":"Không tìm thấy cảnh báo"})),
        ))
}
fn manual_reference_matches(detail: &serde_json::Value, ip: IpAddr) -> bool {
    let a = &detail["alert"];
    let net = &detail["investigation"]["network"];
    let candidate = if a["source"] == "AI" {
        &a["ai_context"]["client_ip"]
    } else if !net["verified_client_ip"].is_null() {
        &net["verified_client_ip"]
    } else if !detail["direct_request_evidence"]["client_ip"].is_null() {
        &detail["direct_request_evidence"]["client_ip"]
    } else if a["source"] == "NGINX" {
        &a["src_ip"]
    } else {
        &detail["investigation"]["student_audit_group"]["subject_ip"]
    };
    candidate.as_str().and_then(|value| value.parse::<IpAddr>().ok()) == Some(ip)
}

async fn block_ip(
    State(state): State<AppState>,
    Extension(actor): Extension<auth::Identity>,
    Json(req): Json<BlockRequest>,
) -> Result<(StatusCode, Json<serde_json::Value>), ApiError> {
    firewall::admit_manual(&state).await.map_err(bad_request)?;
    let ip = firewall::validate(&state, &req.ip).map_err(bad_request)?;
    if req.reason.trim().is_empty() || req.reason.len() > 500 {
        return Err(bad_request("Reason must contain 1–500 characters"));
    }
    firewall::check_session_guard(&state, ip)
        .await
        .map_err(bad_request)?;
    let ttl = req.ttl_seconds.unwrap_or(60);
    if aws_firewall::configured() && !aws_firewall::valid_manual_ttl(ttl) {
        return Err(bad_request(
            "Thời hạn chặn thủ công AWS phải từ 60 đến 86.400 giây",
        ));
    }
    if !(1..=aws_firewall::delivery_ttl_limit()).contains(&ttl) {
        return Err(bad_request("TTL must be between 1 and 300 seconds"));
    }
    if let Some(id) = req.manual_alert_id {
        if req.event_id.is_some() || id <= 0 {
            return Err(bad_request("Invalid manual alert reference"));
        }
        // Reuse the same redacted observation as the drawer. This link never
        // supplies an IP or substitutes for any of the manual safety checks.
        let Json(detail) = alert_detail(State(state.clone()), Extension(actor.clone()), axum::extract::Path(id)).await?;
        if !manual_reference_matches(&detail, ip) {
            return Err(bad_request("Địa chỉ không khớp với cảnh báo đã chọn"));
        }
    }
    if let Some(event_id) = req.event_id {
        #[cfg(not(feature = "isolated-c2"))]
        {
            let _ = event_id;
            return Err(bad_request("Isolated rule attribution is unavailable"));
        }
        #[cfg(feature = "isolated-c2")]
        if !firewall::lab_rule_matches(&state.pool, event_id, ip)
            .await
            .map_err(api_error)?
        {
            return Err(bad_request(
                "Source alert does not match the verified lab peer",
            ));
        }
    }
    let mut tx = state.pool.begin().await.map_err(api_error)?;
    let id = firewall::enqueue_tx(
        &mut tx,
        ip,
        "BLOCK",
        &actor.username,
        &req.reason,
        req.event_id,
        ttl,
    )
    .await
    .map_err(firewall::admission_error)?;
    if let Some(alert) = req.manual_alert_id {
        sqlx::query("UPDATE firewall_actions SET manual_alert_id=$1 WHERE id=$2 AND source='API'")
            .bind(alert).bind(id).execute(&mut *tx).await.map_err(api_error)?;
    }
    tx.commit().await.map_err(api_error)?;
    Ok((
        StatusCode::ACCEPTED,
        Json(serde_json::json!({"id":id,"status":"PENDING"})),
    ))
}
async fn unblock_ip(
    State(state): State<AppState>,
    Extension(actor): Extension<auth::Identity>,
    Path(ip): Path<String>,
) -> Result<(StatusCode, Json<serde_json::Value>), ApiError> {
    firewall::admit_manual(&state).await.map_err(bad_request)?;
    let ip = firewall::validate(&state, &ip).map_err(bad_request)?;
    let id = firewall::enqueue(
        &state.pool,
        ip,
        "UNBLOCK",
        &actor.username,
        "manual unblock",
        None,
    )
    .await
    .map_err(api_error)?;
    Ok((
        StatusCode::ACCEPTED,
        Json(serde_json::json!({"id":id,"status":"PENDING"})),
    ))
}
async fn api_rules(State(state): State<AppState>) -> Json<Vec<serde_json::Value>> {
    let automatic = prevention::automatic_execution_enabled(&state.safety.mode);
    let mut rules: Vec<_> = suricata_rule_catalog(&state.policy)
        .into_iter()
        .map(|r| {
            let mut v = serde_json::to_value(&r).expect("rule metadata");
            let code = format!("SID {}", r.sid);
            let eligible = (automatic && r.auto_block_eligible)
                || (public_auto::enabled(&state) && public_auto::risk("SURICATA", &code).is_some());
            v["auto_block_eligible"] = serde_json::json!(eligible);
            v["code"] = serde_json::json!(code);
            v["source"] = serde_json::json!("SURICATA");
            v["action_mode"] = serde_json::json!(if eligible {
                "POLICY_CONTROLLED"
            } else {
                "ALERT_ONLY"
            });
            v
        })
        .collect();
    // Existing Nginx detection families (raw access logs and trusted edge signals).
    // Metadata only: no new detection or response policy is introduced here.
    for (code, name, category, severity) in [
        ("SQLI", "SQL Injection Attempt", "Web Application Attack", 1),
        (
            "XSS",
            "Cross-Site Scripting Attempt",
            "Web Application Attack",
            2,
        ),
        (
            "PATH_TRAVERSAL",
            "Path Traversal or Sensitive File Probe",
            "Web Application Attack",
            2,
        ),
        (
            "COMMAND_INJECTION",
            "OS Command Injection Attempt",
            "Web Application Attack",
            1,
        ),
        (
            "SCANNER_UA",
            "Automated Scanner User-Agent",
            "Reconnaissance",
            3,
        ),
        (
            "AUTH_BRUTE_FORCE",
            "Repeated Authentication Failures",
            "Authentication Abuse",
            2,
        ),
    ] {
        let eligible = automatic
            && code == "SQLI"
            && state.policy.evaluate_nginx() == EventPolicyDecision::EligibleForAutoBlock
            || (public_auto::enabled(&state) && public_auto::risk("NGINX", code).is_some());
        let mut rule = serde_json::json!({
            "sid":null,"code":code,"source":"NGINX","name":name,
            "category":category,"severity":severity,"auto_block_eligible":eligible,
            "action_mode":if eligible { "POLICY_CONTROLLED" } else { "ALERT_ONLY" }
        });
        if code == "AUTH_BRUTE_FORCE" {
            rule["threshold"] = serde_json::json!(state.ingestion.auth_threshold);
            rule["window_seconds"] = serde_json::json!(state.ingestion.auth_window_seconds);
        }
        rules.push(rule);
    }
    rules.extend(nginx_detection::RULES.iter().map(|(code,name,threshold,seconds)| serde_json::json!({
        "sid":null,"code":code,"source":"NGINX","name":name,"category":"Proxy Behavior","severity":2,"auto_block_eligible":false,"action_mode":"ALERT_ONLY","threshold":threshold,"window_seconds":seconds
    })));
    rules.extend(application_detection::RULES.iter().map(|r| {
        serde_json::json!({
            "sid":null,"code":r.code,"source":"STUDENT_AUDIT","name":r.name,
            "category":"Application Behavior","severity":if r.code == "APP-1010" {3} else if matches!(r.code, "APP-1013"|"APP-1014") {1} else {2},"auto_block_eligible":false,
            "action_mode":"ALERT_ONLY","threshold":r.threshold,"window_seconds":r.seconds
        })
    }));
    operations::annotate_rules(&state, &mut rules).await;
    Json(rules)
}

fn suricata_rule_catalog(policy: &PolicyEngine) -> Vec<RuleInfo> {
    vec![
        RuleInfo {
            sid: 1000001,
            name: "TCP SYN Burst Threshold",
            category: "Reconnaissance",
            severity: 2,
            auto_block_eligible: policy.evaluate_suricata(Some(1000001))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
        RuleInfo {
            sid: 1000002,
            name: "SQL Injection - Boolean or Union Attempt",
            category: "Web Application Attack",
            severity: 1,
            auto_block_eligible: policy.evaluate_suricata(Some(1000002))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
        RuleInfo {
            sid: 1000008,
            name: "SQL Injection - Time/Blind, Error or Statement (URI)",
            category: "Web Application Attack",
            severity: 1,
            auto_block_eligible: policy.evaluate_suricata(Some(1000008))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
        RuleInfo {
            sid: 1000003,
            name: "Cross-Site Scripting (XSS) Attempt",
            category: "Web Application Attack",
            severity: 2,
            auto_block_eligible: policy.evaluate_suricata(Some(1000003))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
        RuleInfo {
            sid: 1000004,
            name: "Path Traversal (Directory Traversal) Attempt",
            category: "Web Application Attack",
            severity: 2,
            auto_block_eligible: policy.evaluate_suricata(Some(1000004))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
        RuleInfo {
            sid: 1000005,
            name: "OS Command Injection Attempt",
            category: "Web Application Attack",
            severity: 1,
            auto_block_eligible: policy.evaluate_suricata(Some(1000005))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
        RuleInfo {
            sid: 1000006,
            name: "Sensitive Configuration / Credential Probing",
            category: "Reconnaissance",
            severity: 2,
            auto_block_eligible: policy.evaluate_suricata(Some(1000006))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
        RuleInfo {
            sid: 1000007,
            name: "Automated Vulnerability Scanner Tool Detected",
            category: "Reconnaissance",
            severity: 3,
            auto_block_eligible: policy.evaluate_suricata(Some(1000007))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
        RuleInfo {
            sid: 1000009,
            name: "Repeated Login 401 or 403 Responses",
            category: "Authentication Abuse",
            severity: 2,
            auto_block_eligible: policy.evaluate_suricata(Some(1000009))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
        RuleInfo {
            sid: 1000010,
            name: "HTTP Request Flood (100 requests / 10s per source)",
            category: "Denial of Service",
            severity: 2,
            auto_block_eligible: policy.evaluate_suricata(Some(1000010))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
        RuleInfo {
            sid: 1000011,
            name: "Suspicious Web Shell File Upload",
            category: "Malicious File Upload",
            severity: 1,
            auto_block_eligible: policy.evaluate_suricata(Some(1000011))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
        RuleInfo {
            sid: 1000012,
            name: "Possible SSRF to Internal/Metadata Target (URI)",
            category: "Server-Side Request Forgery",
            severity: 2,
            auto_block_eligible: policy.evaluate_suricata(Some(1000012))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
        RuleInfo {
            sid: 1000013,
            name: "SQL Injection - Time/Blind Request Body",
            category: "Web Application Attack",
            severity: 1,
            auto_block_eligible: policy.evaluate_suricata(Some(1000013))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
        RuleInfo {
            sid: 1000014,
            name: "Possible SSRF to Internal/Metadata Target (Request Body)",
            category: "Server-Side Request Forgery",
            severity: 2,
            auto_block_eligible: policy.evaluate_suricata(Some(1000014))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
        RuleInfo {
            sid: 1000015,
            name: "Possible HTTP Request Smuggling CL TE",
            category: "HTTP Request Smuggling",
            severity: 1,
            auto_block_eligible: policy.evaluate_suricata(Some(1000015))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
        RuleInfo {
            sid: 1000016,
            name: "Possible XML External Entity Declaration",
            category: "XML External Entity",
            severity: 1,
            auto_block_eligible: policy.evaluate_suricata(Some(1000016))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
        RuleInfo {
            sid: 1000017,
            name: "Possible Host Header Injection Invalid Authority",
            category: "Host Header Injection",
            severity: 2,
            auto_block_eligible: policy.evaluate_suricata(Some(1000017))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
        RuleInfo {
            sid: 1000018,
            name: "Dangerous HTTP Method or WebDAV Observation",
            category: "HTTP Method Policy",
            severity: 2,
            auto_block_eligible: policy.evaluate_suricata(Some(1000018))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
        RuleInfo {
            sid: 1000019,
            name: "JNDI Injection Attempt",
            category: "JNDI Injection",
            severity: 1,
            auto_block_eligible: policy.evaluate_suricata(Some(1000019))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
        RuleInfo {
            sid: 1000020,
            name: "CRLF HTTP Header Injection Attempt",
            category: "HTTP Header Injection",
            severity: 1,
            auto_block_eligible: policy.evaluate_suricata(Some(1000020))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
        RuleInfo {
            sid: 1000021,
            name: "Possible Server Side Template Injection",
            category: "Template Injection",
            severity: 2,
            auto_block_eligible: policy.evaluate_suricata(Some(1000021))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
        RuleInfo {
            sid: 1000022,
            name: "Possible NoSQL Operator Injection",
            category: "NoSQL Injection",
            severity: 2,
            auto_block_eligible: policy.evaluate_suricata(Some(1000022))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
        RuleInfo {
            sid: 1000023,
            name: "Possible HTTP Request Smuggling Duplicate Content Length",
            category: "HTTP Request Smuggling",
            severity: 1,
            auto_block_eligible: policy.evaluate_suricata(Some(1000023))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
        RuleInfo {
            sid: 1000024,
            name: "Shellshock Style HTTP Header Injection",
            category: "Web Application Attack",
            severity: 1,
            auto_block_eligible: policy.evaluate_suricata(Some(1000024))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
        RuleInfo {
            sid: 1000025,
            name: "SQL Injection Boolean or Union Request Body Attempt",
            category: "Web Application Attack",
            severity: 1,
            auto_block_eligible: policy.evaluate_suricata(Some(1000025))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
        RuleInfo {
            sid: 1000026,
            name: "XSS Request Body Attempt",
            category: "Web Application Attack",
            severity: 2,
            auto_block_eligible: policy.evaluate_suricata(Some(1000026))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
        RuleInfo {
            sid: 1000027,
            name: "Command Injection Request Body Attempt",
            category: "Web Application Attack",
            severity: 1,
            auto_block_eligible: policy.evaluate_suricata(Some(1000027))
                == EventPolicyDecision::EligibleForAutoBlock,
        },
    ]
}

#[cfg(test)]
fn parse_suricata_timestamp(value: &str) -> Result<DateTime<Utc>> {
    Ok(DateTime::parse_from_str(value, "%Y-%m-%dT%H:%M:%S%.f%z")?.with_timezone(&Utc))
}

#[cfg(test)]
fn parse_nginx_request(line: &str) -> Option<NginxRequest> {
    let re = NGINX_LOG_RE.get_or_init(|| {
        Regex::new(r#"^(\S+) \S+ \S+ \[[^\]]+\] \"(\S+) ([^\"]+) HTTP/[0-9.]+\" (\d{3}) "#)
            .expect("valid nginx regex")
    });
    let caps = re.captures(line)?;
    Some(NginxRequest {
        src_ip: caps.get(1)?.as_str().parse().ok()?,
        target: caps.get(3)?.as_str().to_string(),
    })
}

#[cfg(test)]
fn sql_injection_re() -> &'static Regex {
    SQLI_RE.get_or_init(|| {
        Regex::new(
            r#"(?i)(union\s+select|(?:'|")?\s*(?:or|and)\s+(?:'|")?\d+(?:'|")?\s*=\s*(?:'|")?\d+(?:'|")?|sleep\s*\(|information_schema)"#
        ).expect("valid SQLi regex")
    })
}

#[cfg(test)]
fn validate_lab_attacker_ip(value: &str) -> Result<IpAddr> {
    let raw = value.trim();
    let clean = if let Some((ip_part, mask)) = raw.split_once('/') {
        let mask = mask.trim();
        if !mask.is_empty() && mask != "32" {
            bail!("only single-host IP addresses (/32) are allowed in this demo");
        }
        ip_part.trim()
    } else {
        raw
    };
    let ip: IpAddr = clean.parse().context("invalid IP address")?;
    let octets = match ip {
        IpAddr::V4(v4) => v4.octets(),
        IpAddr::V6(_) => bail!("only IPv4 lab attacker addresses are allowed"),
    };
    if octets[0] != 192 || octets[1] != 168 || octets[2] != 10 || !(2..=254).contains(&octets[3]) {
        bail!("only 192.168.10.2-192.168.10.254 may be blocked in this demo");
    }
    Ok(ip)
}

#[cfg(test)]
mod integration_tests;

#[cfg(test)]
mod parser_tests {
    use super::*;
    #[test]
    fn catalog_sids_and_severity_match_the_installed_rule_source() {
        let rules = suricata_rule_catalog(&PolicyEngine::new(false, vec![], false));
        let pattern = Regex::new(r"priority:(\d+); sid:(\d+);").unwrap();
        let sensor: std::collections::BTreeMap<u32, i16> = pattern
            .captures_iter(include_str!("../suricata/pbl4.rules"))
            .map(|m| (m[2].parse().unwrap(), m[1].parse().unwrap()))
            .collect();
        assert_eq!(rules.len(), sensor.len());
        for rule in rules {
            assert_eq!(sensor.get(&rule.sid), Some(&rule.severity));
            assert!(!rule.auto_block_eligible);
        }
    }

    #[test]
    fn extended_rules_require_explicit_response_opt_in() {
        let sids = vec![
            1000008, 1000010, 1000011, 1000012, 1000013, 1000014, 1000015, 1000016, 1000017,
            1000018, 1000019, 1000020, 1000021, 1000022, 1000023, 1000024, 1000025, 1000026,
            1000027,
        ];
        let off = PolicyEngine::new(false, sids.clone(), false);
        let original = PolicyEngine::new(true, vec![1000002], false);
        let enabled = PolicyEngine::new(true, sids.clone(), false);
        for sid in sids {
            assert_eq!(
                off.evaluate_suricata(Some(sid)),
                EventPolicyDecision::AlertOnly
            );
            assert_eq!(
                original.evaluate_suricata(Some(sid)),
                EventPolicyDecision::AlertOnly
            );
            assert_eq!(
                enabled.evaluate_suricata(Some(sid)),
                EventPolicyDecision::EligibleForAutoBlock
            );
        }
    }

    #[test]
    fn extended_alerts_have_named_metadata_without_raw_payloads() {
        for (sid, severity) in [
            (1000008, 1),
            (1000010, 2),
            (1000011, 1),
            (1000012, 2),
            (1000013, 1),
            (1000014, 2),
            (1000015, 1),
            (1000016, 1),
            (1000017, 2),
            (1000018, 2),
            (1000019, 1),
            (1000020, 1),
            (1000021, 2),
            (1000022, 2),
            (1000023, 1),
            (1000024, 1),
            (1000025, 1),
            (1000026, 2),
            (1000027, 1),
        ] {
            let parsed = events::parse("SURICATA", &serde_json::json!({
                "timestamp":"2026-10-29T10:00:00Z", "event_type":"alert",
                "src_ip":"192.168.10.10", "dest_ip":"192.168.10.1", "proto":"TCP",
                "alert":{"signature_id":sid,"severity":severity,"signature":"RAW_CANARY_SECRET"},
                "payload":"RAW_CANARY_SECRET"
            }).to_string()).unwrap();
            let native = parsed.native_alert.unwrap();
            assert_eq!(native.sid, Some(sid));
            assert_eq!(native.severity, severity);
            assert_ne!(native.category.as_deref(), Some("Sensor Alert"));
            assert!(!native.signature.contains("RAW_CANARY_SECRET"));
            assert!(
                !serde_json::to_string(&parsed.canonical)
                    .unwrap()
                    .contains("RAW_CANARY_SECRET")
            );
        }
    }

    #[test]
    fn validates_lab_hosts_and_rejects_subnets() {
        for ip in ["192.168.10.2", "192.168.10.254", "192.168.10.10/32"] {
            assert!(validate_lab_attacker_ip(ip).is_ok());
        }
        for ip in [
            "192.168.10.1",
            "192.168.10.255",
            "192.168.10.10/24",
            "127.0.0.1",
            "::1",
            "not-ip",
        ] {
            assert!(validate_lab_attacker_ip(ip).is_err());
        }
    }
    #[test]
    fn parses_timestamp_and_nginx_combined() {
        assert!(parse_suricata_timestamp("2026-10-23T12:00:00.123456+0000").is_ok());
        assert!(parse_suricata_timestamp("invalid").is_err());
        let parsed=parse_nginx_request(r#"192.168.10.10 - - [23/Oct/2026:12:00:00 +0000] "GET /login?q=hello HTTP/1.1" 200 15 "-" "curl""#).unwrap();
        assert_eq!(parsed.target, "/login?q=hello");
        assert_eq!(parsed.src_ip.to_string(), "192.168.10.10");
        assert!(parse_nginx_request("invalid").is_none());
    }
    #[test]
    fn sqli_signatures_do_not_match_normal_routes() {
        for target in [
            "/students?q=1' union select 1,2--",
            "/login?user=admin' or 1=1--",
            "/api?id=sleep(5)",
        ] {
            assert!(sql_injection_re().is_match(target));
        }
        for target in ["/api/v1/students", "/dashboard", "/style.css"] {
            assert!(!sql_injection_re().is_match(target));
        }
    }
}

#[cfg(test)]
mod foundation_tests;

#[cfg(test)]
mod rule_matrix_tests;
