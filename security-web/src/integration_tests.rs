use super::*;
use axum::{body::Body, http::Request};
use http_body_util::BodyExt;
use std::path::PathBuf;
use tower::ServiceExt;

fn application_event(
    source: &str,
    timestamp: &str,
    request_id: Option<&str>,
) -> events::CanonicalEvent {
    let mut event = events::CanonicalEvent::new(source, timestamp.parse().unwrap());
    event.event_id = format!("test-{}", rand::random::<u64>());
    event.request_id = request_id.map(str::to_owned);
    event.client_ip = Some("198.51.100.8".parse().unwrap());
    event.http_method = Some("GET".into());
    event.uri_path = Some("/api/students/123".into());
    event.status_code = Some(200);
    event.latency_ms = Some(12.5);
    event.role = Some("ANONYMOUS".into());
    event.outcome = "success".into();
    event
}

async fn insert_application_event(pool: &PgPool, e: events::CanonicalEvent) -> i64 {
    sqlx::query_scalar("INSERT INTO normalized_events(event_key,schema_version,source,source_instance,source_event_id,occurred_at,request_id,client_ip,event_type,http_method,uri_path,status_code,canonical) VALUES($1,'1.0',$2,$3,$1,$4,$5,$6::inet,$7,$8,$9,$10,$11) RETURNING id")
        .bind(&e.event_id).bind(&e.source).bind(&e.source_instance).bind(e.timestamp)
        .bind(&e.request_id).bind(e.client_ip.map(|ip|ip.to_string())).bind(&e.event_type)
        .bind(&e.http_method).bind(&e.uri_path).bind(e.status_code.map(i32::from))
        .bind(serde_json::to_value(&e).unwrap()).fetch_one(pool).await.unwrap()
}

#[sqlx::test(migrations = "./migrations")]
async fn application_audit_permissions_history_and_missing_records(pool: PgPool) {
    let id = insert_application_event(
        &pool,
        application_event("STUDENT_AUDIT", "2026-10-26T00:00:00Z", None),
    )
    .await;
    let app = router(state(pool.clone())); // collection is OFF, history must remain readable
    for path in [
        "/api/application-audit".to_string(),
        format!("/api/application-audit/{id}"),
    ] {
        assert_eq!(
            request(app.clone(), "GET", &path, None, serde_json::Value::Null)
                .await
                .0,
            StatusCode::UNAUTHORIZED
        );
    }
    let viewer = login(app.clone(), "viewer").await;
    let (status, page) = request(
        app.clone(),
        "GET",
        "/api/application-audit",
        Some(&viewer),
        serde_json::Value::Null,
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(page["total"], 1);
    assert_eq!(page["collection"]["enabled"], false);
    assert_eq!(page["collection"]["watchers"], serde_json::json!({}));
    assert_eq!(page["items"][0]["uri_path"], "/api/students/[id]");
    let (_, detail) = request(
        app.clone(),
        "GET",
        &format!("/api/application-audit/{id}"),
        Some(&viewer),
        serde_json::Value::Null,
    )
    .await;
    assert_eq!(detail["related"], serde_json::json!([]));
    assert_eq!(
        request(
            app.clone(),
            "GET",
            "/api/application-audit/999999",
            Some(&viewer),
            serde_json::Value::Null
        )
        .await
        .0,
        StatusCode::NOT_FOUND
    );
    assert_eq!(
        request(
            app.clone(),
            "POST",
            "/api/application-audit",
            Some(&viewer),
            serde_json::json!({})
        )
        .await
        .0,
        StatusCode::FORBIDDEN
    );
    let admin = login(app.clone(), "admin").await;
    assert_eq!(
        request(
            app.clone(),
            "POST",
            "/api/application-audit",
            Some(&admin),
            serde_json::json!({})
        )
        .await
        .0,
        StatusCode::METHOD_NOT_ALLOWED
    );
    assert_eq!(
        request(
            app,
            "GET",
            "/api/audit",
            Some(&viewer),
            serde_json::Value::Null
        )
        .await
        .0,
        StatusCode::OK
    );
    assert_eq!(
        sqlx::query_scalar::<_, i64>("SELECT count(*) FROM firewall_actions")
            .fetch_one(&pool)
            .await
            .unwrap(),
        0
    );
}

#[sqlx::test(migrations = "./migrations")]
async fn application_audit_filters_pagination_and_snapshot_count(pool: PgPool) {
    let first = insert_application_event(
        &pool,
        application_event(
            "STUDENT_AUDIT",
            "2026-10-26T00:00:00Z",
            Some("request-shared"),
        ),
    )
    .await;
    let second = insert_application_event(
        &pool,
        application_event("NGINX", "2026-10-26T00:00:00Z", Some("request-shared")),
    )
    .await;
    let mut failed = application_event(
        "STUDENT_AUDIT",
        "2026-10-26T00:00:00Z",
        Some("request-failed"),
    );
    failed.status_code = Some(403);
    failed.outcome = "failure".into();
    let third = insert_application_event(&pool, failed).await;
    insert_application_event(
        &pool,
        application_event("STUDENT_AUDIT", "2026-10-26T00:01:00Z", None),
    )
    .await;
    insert_application_event(
        &pool,
        application_event("SURICATA", "2026-10-25T23:59:59Z", None),
    )
    .await;
    let mut s = state(pool);
    s.ingestion = Arc::new(ingest::Config {
        collect_all: true,
        ..Default::default()
    });
    s.watchers
        .write()
        .await
        .insert("STUDENT_AUDIT".into(), ingest::WatcherStatus::default());
    let app = router(s);
    let viewer = login(app.clone(), "viewer").await;
    let get = |path: String| {
        let app = app.clone();
        let viewer = viewer.clone();
        async move { request(app, "GET", &path, Some(&viewer), serde_json::Value::Null).await }
    };
    // Equal timestamps are ordered by id DESC; page count does not change with LIMIT/OFFSET.
    let (_, page) = get("/api/application-audit?limit=2&offset=1".into()).await;
    assert_eq!(page["total"], 5);
    assert_eq!(page["items"][0]["id"], third);
    assert_eq!(page["items"][1]["id"], second);
    assert_eq!(page["collection"]["enabled"], true);
    assert_eq!(
        page["collection"]["watchers"]["STUDENT_AUDIT"]["state"],
        "starting"
    );
    let (_, filtered) = get("/api/application-audit?from=2026-10-26T00:00:00Z&to=2026-10-26T00:01:00Z&source=STUDENT_AUDIT&client_ip=198.51.100.8&uri_path=%2Fapi%2Fstudents&status_code=200&http_method=GET&request_id=request-shared".into()).await;
    assert_eq!(filtered["total"], 1);
    assert_eq!(filtered["items"][0]["id"], first);
    for (filter, total) in [
        ("source=SURICATA", 1),
        ("source=STUDENT_AUDIT", 3),
        ("status_code=403", 1),
        ("request_id=request-shared", 2),
        ("from=2026-10-26T00:00:00Z&to=2026-10-26T00:01:00Z", 3),
    ] {
        let (status, page) = get(format!("/api/application-audit?{filter}")).await;
        assert_eq!(status, StatusCode::OK);
        assert_eq!(page["total"], total, "filter: {filter}");
    }
    for filter in [
        "client_ip=2001%3Adb8%3A%3A1",
        "uri_path=%25",
        "uri_path=%27%20OR%201%3D1--",
        "http_method=POST",
        "offset=100",
    ] {
        let (status, empty) = get(format!("/api/application-audit?{filter}")).await;
        assert_eq!(status, StatusCode::OK);
        assert_eq!(empty["items"], serde_json::json!([]));
    }
}

#[sqlx::test(migrations = "./migrations")]
async fn application_audit_rejects_invalid_filters(pool: PgPool) {
    let app = router(state(pool));
    let viewer = login(app.clone(), "viewer").await;
    for query in [
        "limit=0",
        "limit=201",
        "offset=-1",
        "offset=1000001",
        "source=RAW",
        "status_code=99",
        "status_code=600",
        "status_code=abc",
        "request_id=bad%20id",
        "request_id=",
        "uri_path=",
        "uri_path=%0A",
        "http_method=get",
        "client_ip=bad",
        "from=bad",
        "from=2026-10-26T00:00:00Z&to=2026-10-26T00:00:00Z",
        "unknown=secret",
    ] {
        assert_eq!(
            request(
                app.clone(),
                "GET",
                &format!("/api/application-audit?{query}"),
                Some(&viewer),
                serde_json::Value::Null
            )
            .await
            .0,
            StatusCode::BAD_REQUEST,
            "query: {query}"
        );
    }
    for query in [
        format!("uri_path={}", "a".repeat(513)),
        format!("request_id={}", "a".repeat(129)),
    ] {
        assert_eq!(
            request(
                app.clone(),
                "GET",
                &format!("/api/application-audit?{query}"),
                Some(&viewer),
                serde_json::Value::Null
            )
            .await
            .0,
            StatusCode::BAD_REQUEST
        );
    }
}

#[sqlx::test(migrations = "./migrations")]
async fn application_audit_display_redaction_and_strict_contract(pool: PgPool) {
    let mut e = application_event("STUDENT_AUDIT", "2026-10-26T00:00:00Z", None);
    e.uri_path = Some("/api/students/private-student-name".into());
    e.query_string = Some(
        "password=plaintext-password&token=plaintext-token&private-email=plaintext-email".into(),
    );
    e.user_agent = Some("Mozilla/5.0 Chrome/123 plaintext-ua-secret".into());
    e.username = Some(format!("hmac-sha256:{}", "a".repeat(64)));
    let id = insert_application_event(&pool, e).await;
    let app = router(state(pool.clone()));
    let viewer = login(app.clone(), "viewer").await;
    for path in [
        "/api/application-audit".to_string(),
        format!("/api/application-audit/{id}"),
    ] {
        let (status, body) = request(
            app.clone(),
            "GET",
            &path,
            Some(&viewer),
            serde_json::Value::Null,
        )
        .await;
        assert_eq!(status, StatusCode::OK);
        for secret in ["plaintext-", "private-student-name", "private-email"] {
            assert!(!body.to_string().contains(secret));
        }
    }
    let (_, detail) = request(
        app.clone(),
        "GET",
        &format!("/api/application-audit/{id}"),
        Some(&viewer),
        serde_json::Value::Null,
    )
    .await;
    assert_eq!(
        detail["canonical"]["query_string"],
        "password=[REDACTED]&token=[REDACTED]&[key]=[REDACTED]"
    );
    assert_eq!(detail["canonical"]["redacted"], true);
    // The API is read-only: display sanitation must not rewrite stored training observations.
    let raw: serde_json::Value =
        sqlx::query_scalar("SELECT canonical FROM normalized_events WHERE id=$1")
            .bind(id)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert!(raw.to_string().contains("plaintext-password"));
    let canonical: events::CanonicalEvent = serde_json::from_value(raw.clone()).unwrap();
    let safe = canonical.clone().display_view().unwrap();
    assert_eq!(
        serde_json::to_value(safe.clone()).unwrap(),
        serde_json::to_value(safe.display_view().unwrap()).unwrap()
    );
    let mut orphan_query = canonical;
    orphan_query.uri_path = None;
    assert_eq!(
        orphan_query.display_view().unwrap().query_string.as_deref(),
        Some("[REDACTED]")
    );
    for patch in [
        serde_json::json!({"body":"never-show-this-body"}),
        serde_json::json!({"username":"never-show-this-user"}),
    ] {
        sqlx::query("UPDATE normalized_events SET canonical=canonical || $1 WHERE id=$2")
            .bind(patch)
            .bind(id)
            .execute(&pool)
            .await
            .unwrap();
        let (status, body) = request(
            app.clone(),
            "GET",
            &format!("/api/application-audit/{id}"),
            Some(&viewer),
            serde_json::Value::Null,
        )
        .await;
        assert_eq!(status, StatusCode::INTERNAL_SERVER_ERROR);
        assert!(!body.to_string().contains("never-show"));
        let (status, body) = request(
            app.clone(),
            "GET",
            "/api/application-audit",
            Some(&viewer),
            serde_json::Value::Null,
        )
        .await;
        assert_eq!(status, StatusCode::INTERNAL_SERVER_ERROR);
        assert!(!body.to_string().contains("never-show"));
        sqlx::query("UPDATE normalized_events SET canonical=$1 WHERE id=$2")
            .bind(&raw)
            .bind(id)
            .execute(&pool)
            .await
            .unwrap();
    }
}

#[sqlx::test(migrations = "./migrations")]
async fn application_audit_request_id_search_does_not_establish_correlation(pool: PgPool) {
    let id = insert_application_event(
        &pool,
        application_event(
            "STUDENT_AUDIT",
            "2026-10-26T00:00:00Z",
            Some("same-request"),
        ),
    )
    .await;
    for _ in 0..12 {
        insert_application_event(
            &pool,
            application_event("NGINX", "2026-10-26T00:00:00Z", Some("same-request")),
        )
        .await;
    }
    insert_application_event(
        &pool,
        application_event(
            "SURICATA",
            "2026-10-26T00:00:00Z",
            Some("different-request"),
        ),
    )
    .await;
    let app = router(state(pool));
    let viewer = login(app.clone(), "viewer").await;
    let (status, detail) = request(
        app.clone(),
        "GET",
        &format!("/api/application-audit/{id}"),
        Some(&viewer),
        serde_json::Value::Null,
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let related = detail["related"].as_array().unwrap();
    // The ID is useful for search. A dozen competing edge observations and
    // no authenticated signed transaction cannot be returned as evidence.
    assert!(related.is_empty());
    let (_, page) = request(
        app,
        "GET",
        "/api/application-audit?request_id=same-request",
        Some(&viewer),
        serde_json::Value::Null,
    )
    .await;
    assert_eq!(page["total"], 13);
}
pub(crate) fn state(pool: PgPool) -> AppState {
    AppState {
        pool,
        ingestion: Arc::new(ingest::Config::default()),
        sensor_id: "test-sensor".into(),
        safety: Arc::new(network::Safety::test()),
        auth: auth::test_auth(),
        policy: PolicyEngine::new(true, vec![1000002], true),
        firewall_cmd: "/not-installed".into(),
        whitelist: Arc::new(vec!["192.168.10.20".parse().unwrap()]),
        watchers: Default::default(),
    }
}
async fn request(
    app: Router,
    method: &str,
    path: &str,
    token: Option<&str>,
    body: serde_json::Value,
) -> (StatusCode, serde_json::Value) {
    let mut req = Request::builder()
        .method(method)
        .uri(path)
        .header("Content-Type", "application/json");
    if let Some(token) = token {
        req = req.header("Authorization", format!("Bearer {token}"));
    }
    let response = app
        .oneshot(req.body(Body::from(body.to_string())).unwrap())
        .await
        .unwrap();
    let status = response.status();
    let bytes = response.into_body().collect().await.unwrap().to_bytes();
    (
        status,
        serde_json::from_slice(&bytes).unwrap_or(serde_json::Value::Null),
    )
}
async fn login(app: Router, user: &str) -> String {
    let (status, body) = request(
        app,
        "POST",
        "/api/auth/login",
        None,
        serde_json::json!({"username":user,"password":"test-password-long"}),
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    body["token"].as_str().unwrap().into()
}
#[sqlx::test(migrations = "./migrations")]
async fn authentication_roles_and_audit(pool: PgPool) {
    let state = state(pool);
    let app = router(state.clone());
    assert_eq!(
        request(
            app.clone(),
            "GET",
            "/api/alerts",
            None,
            serde_json::Value::Null
        )
        .await
        .0,
        StatusCode::UNAUTHORIZED
    );
    assert_eq!(
        request(
            app.clone(),
            "POST",
            "/api/auth/login",
            None,
            serde_json::json!({"username":"admin","password":"wrong"})
        )
        .await
        .0,
        StatusCode::UNAUTHORIZED
    );
    let viewer = login(app.clone(), "viewer").await;
    assert_eq!(
        request(
            app.clone(),
            "GET",
            "/api/alerts",
            Some(&viewer),
            serde_json::Value::Null
        )
        .await
        .0,
        StatusCode::OK
    );
    let payload = serde_json::json!({"ip":"192.168.10.10","reason":"test"});
    assert_eq!(
        request(
            app.clone(),
            "POST",
            "/api/blocked-ips",
            Some(&viewer),
            payload.clone()
        )
        .await
        .0,
        StatusCode::FORBIDDEN
    );
    let admin = login(app.clone(), "admin").await;
    assert_eq!(
        request(
            app.clone(),
            "POST",
            "/api/blocked-ips",
            Some(&admin),
            serde_json::json!({"ip":"192.168.10.20","reason":"test"})
        )
        .await
        .0,
        StatusCode::BAD_REQUEST
    );
    assert_eq!(
        request(
            app.clone(),
            "POST",
            "/api/blocked-ips",
            Some(&admin),
            payload
        )
        .await
        .0,
        StatusCode::BAD_REQUEST
    );
    assert!(
        !firewall::process_one(&state, |_, _, _| async {
            panic!("C2 legacy route must never execute")
        })
        .await
        .unwrap()
    );
    let count: i64 = sqlx::query_scalar("SELECT count(*) FROM firewall_actions")
        .fetch_one(&state.pool)
        .await
        .unwrap();
    assert_eq!(count, 0);
    request(
        app.clone(),
        "POST",
        "/api/auth/logout",
        Some(&admin),
        serde_json::Value::Null,
    )
    .await;
    assert_eq!(
        request(
            app,
            "GET",
            "/api/alerts",
            Some(&admin),
            serde_json::Value::Null
        )
        .await
        .0,
        StatusCode::UNAUTHORIZED
    );
}
pub(crate) struct TempLog(PathBuf);
impl TempLog {
    pub(crate) fn new() -> Self {
        let path = std::env::temp_dir().join(format!("pbl4-ingest-{}", rand::random::<u64>()));
        std::fs::create_dir(&path).unwrap();
        Self(path)
    }
    pub(crate) fn file(&self) -> PathBuf {
        self.0.join("eve.json")
    }
}
impl Drop for TempLog {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}
fn event(ip: &str) -> String {
    format!(
        "{{\"timestamp\":\"{}\",\"event_type\":\"alert\",\"src_ip\":\"{ip}\",\"alert\":{{\"signature_id\":1000002,\"signature\":\"test SQLi\",\"severity\":1}}}}\n",
        Utc::now().format("%Y-%m-%dT%H:%M:%S%.6f%z")
    )
}
async fn count(pool: &PgPool) -> i64 {
    sqlx::query_scalar("SELECT count(*) FROM security_alerts")
        .fetch_one(pool)
        .await
        .unwrap()
}
#[sqlx::test(migrations = "./migrations")]
async fn ingestion_rotation_restart_partial_and_dedup(pool: PgPool) {
    let s = state(pool);
    let temp = TempLog::new();
    let file = temp.file();
    let first = event("192.168.10.10");
    tokio::fs::write(&file, &first).await.unwrap();
    ingest::process_file(&s, "SURICATA", &file).await.unwrap();
    assert_eq!(count(&s.pool).await, 1);
    ingest::process_file(&s, "SURICATA", &file).await.unwrap();
    assert_eq!(count(&s.pool).await, 1);
    // Replay after checkpoint rollback still deduplicates by stable event identity.
    sqlx::query("UPDATE log_cursors SET byte_offset=0,anchor=''")
        .execute(&s.pool)
        .await
        .unwrap();
    ingest::process_file(&s, "SURICATA", &file).await.unwrap();
    assert_eq!(count(&s.pool).await, 1);
    std::fs::rename(&file, temp.0.join("eve.json.1")).unwrap();
    let second = event("192.168.10.11");
    std::fs::write(&file, second.trim_end()).unwrap();
    ingest::scan(&s, "SURICATA", file.to_str().unwrap())
        .await
        .unwrap();
    assert_eq!(count(&s.pool).await, 1);
    use std::io::Write;
    std::fs::OpenOptions::new()
        .append(true)
        .open(&file)
        .unwrap()
        .write_all(b"\n")
        .unwrap();
    ingest::scan(&s, "SURICATA", file.to_str().unwrap())
        .await
        .unwrap();
    assert_eq!(count(&s.pool).await, 2);
    std::fs::write(&file, event("192.168.10.12")).unwrap();
    ingest::process_file(&s, "SURICATA", &file).await.unwrap();
    assert_eq!(count(&s.pool).await, 3);
    let pending: i64 =
        sqlx::query_scalar("SELECT count(*) FROM firewall_actions WHERE status='PENDING'")
            .fetch_one(&s.pool)
            .await
            .unwrap();
    // Production ingestion keeps this observation-only fixture out of the actuator queue.
    assert_eq!(pending, 0);
    assert!(
        !firewall::process_one(&s, |_, _, _| async { panic!("legacy auto job bypass") })
            .await
            .unwrap()
    );
    let actions: Vec<String> = sqlx::query_scalar("SELECT action FROM security_alerts ORDER BY id")
        .fetch_all(&s.pool)
        .await
        .unwrap();
    assert_eq!(actions, ["ALERT", "ALERT", "ALERT"]);
    assert!(
        firewall::enqueue(
            &s.pool,
            "192.168.10.10".parse().unwrap(),
            "UNBLOCK",
            "admin",
            "test",
            None
        )
        .await
        .is_err()
    );
    let blocks: i64 = sqlx::query_scalar("SELECT count(*) FROM blocked_ips")
        .fetch_one(&s.pool)
        .await
        .unwrap();
    assert_eq!(blocks, 0);
    let pending: i64 =
        sqlx::query_scalar("SELECT count(*) FROM firewall_actions WHERE status='PENDING'")
            .fetch_one(&s.pool)
            .await
            .unwrap();
    assert_eq!(pending, 0);
}
#[sqlx::test(migrations = "./migrations")]
async fn database_failure_retains_cursor_and_retries(pool: PgPool) {
    let s = state(pool);
    let temp = TempLog::new();
    let file = temp.file();
    std::fs::write(&file, event("192.168.10.10")).unwrap();
    sqlx::query(
        "ALTER TABLE security_alerts ADD CONSTRAINT simulated_failure CHECK (source != 'SURICATA')",
    )
    .execute(&s.pool)
    .await
    .unwrap();
    assert!(ingest::process_file(&s, "SURICATA", &file).await.is_err());
    assert_eq!(count(&s.pool).await, 0);
    sqlx::query("ALTER TABLE security_alerts DROP CONSTRAINT simulated_failure")
        .execute(&s.pool)
        .await
        .unwrap();
    ingest::process_file(&s, "SURICATA", &file).await.unwrap();
    assert_eq!(count(&s.pool).await, 1);
    std::fs::write(&file, "not json\n").unwrap();
    ingest::process_file(&s, "SURICATA", &file).await.unwrap();
    assert_eq!(
        sqlx::query_scalar::<_, i64>("SELECT count(*) FROM ingestion_errors")
            .fetch_one(&s.pool)
            .await
            .unwrap(),
        1
    );
}

#[sqlx::test(migrations = false)]
async fn legacy_schema_upgrade_preserves_data(pool: PgPool) {
    sqlx::raw_sql(include_str!("../sql/schema.sql"))
        .execute(&pool)
        .await
        .unwrap();
    sqlx::query("INSERT INTO security_alerts(occurred_at,source,event_type,rule_name,severity,action,evidence) VALUES(now(),'SURICATA','alert','legacy',2,'ALERT','legacy evidence')")
        .execute(&pool).await.unwrap();
    sqlx::migrate!("./migrations").run(&pool).await.unwrap();
    sqlx::migrate!("./migrations").run(&pool).await.unwrap();
    assert_eq!(count(&pool).await, 1);
    assert_eq!(
        sqlx::query_scalar::<_, String>("SELECT evidence FROM security_alerts")
            .fetch_one(&pool)
            .await
            .unwrap(),
        "legacy evidence"
    );
}
#[sqlx::test(migrations = "./migrations")]
async fn restore_does_not_override_pending_unblock(pool: PgPool) {
    let s = state(pool);
    sqlx::query("INSERT INTO blocked_ips(ip,reason) VALUES('192.168.10.10','test')")
        .execute(&s.pool)
        .await
        .unwrap();
    assert!(
        firewall::enqueue(
            &s.pool,
            "192.168.10.10".parse().unwrap(),
            "UNBLOCK",
            "admin",
            "test",
            None
        )
        .await
        .is_err()
    );
    sqlx::query("INSERT INTO firewall_actions(ip,action,source,reason,status,actor) VALUES('192.168.10.10','UNBLOCK','API','legacy rollback','PENDING','admin')").execute(&s.pool).await.unwrap();
    firewall::restore_jobs(&s.pool).await.unwrap();
    assert_eq!(
        sqlx::query_scalar::<_, i64>("SELECT count(*) FROM firewall_actions")
            .fetch_one(&s.pool)
            .await
            .unwrap(),
        1
    );
    assert!(
        !firewall::process_one(&s, |_, _, _| async { panic!("unblock bypass") })
            .await
            .unwrap()
    );
    assert!(
        sqlx::query_scalar::<_, bool>("SELECT active FROM blocked_ips")
            .fetch_one(&s.pool)
            .await
            .unwrap()
    );
    let action: String = sqlx::query_scalar("SELECT action FROM firewall_actions")
        .fetch_one(&s.pool)
        .await
        .unwrap();
    assert_eq!(action, "UNBLOCK");
}

#[sqlx::test(migrations = "./migrations")]
async fn overview_time_windows_and_aggregates(pool: PgPool) {
    sqlx::query("INSERT INTO security_alerts (occurred_at,source,event_type,src_ip,dest_ip,rule_name,severity,action,evidence) VALUES (now()-interval '10 minutes','NGINX','alert','192.0.2.1',NULL,'SQLi',2,'ALERT','test'), (now()-interval '20 minutes','SURICATA','alert','192.0.2.1','192.0.2.2','SQLi',1,'AUTO-BLOCK','test'), (now()-interval '2 days','SURICATA','alert','192.0.2.3',NULL,'Scan',3,'ALERT','test'), (now()-interval '8 days','NGINX','alert','192.0.2.4',NULL,'Old',1,'ALERT','test')")
        .execute(&pool).await.unwrap();
    sqlx::query("INSERT INTO firewall_actions (ip,action,source,reason,status,created_at) VALUES ('192.0.2.1','BLOCK','AUTO','test','PENDING',now()-interval '5 minutes'), ('192.0.2.1','UNBLOCK','MANUAL','test','SUCCESS',now()-interval '5 minutes'), ('192.0.2.1','BLOCK','AUTO','old','ERROR',now()-interval '8 days')")
        .execute(&pool).await.unwrap();
    for (seconds, buckets, expected) in [(3600_i64, 12_i64, 2_i64), (86400, 24, 2), (604800, 7, 3)]
    {
        let result = sqlx::query_scalar::<_, serde_json::Value>(include_str!("overview.sql"))
            .bind(seconds)
            .bind(buckets)
            .bind(None::<i64>)
            .bind(false)
            .fetch_one(&pool)
            .await
            .unwrap();
        assert_eq!(result["total_alerts"], expected);
        assert_eq!(result["critical_alerts"], 1);
        assert_eq!(result["trend"].as_array().unwrap().len(), buckets as usize);
        let sum: i64 = result["trend"]
            .as_array()
            .unwrap()
            .iter()
            .map(|x| x["count"].as_i64().unwrap())
            .sum();
        assert_eq!(sum, expected);
        assert_eq!(
            result["recent"].as_array().unwrap().len(),
            expected as usize
        );
        for point in result["trend"].as_array().unwrap() {
            let sum: i64 = point["sources"]
                .as_object()
                .unwrap()
                .values()
                .map(|v| v.as_i64().unwrap())
                .sum();
            assert_eq!(sum, point["count"].as_i64().unwrap());
        }
        assert_eq!(result["alert_updates"]["count"], 0);
        let source_rows = result["source_ips"].as_array().unwrap();
        assert!(source_rows.iter().any(|r| r["ip"] == "192.0.2.1"
            && r["ip_kind"] == "client"
            && r["count"] == 1
            && r["severity"] == 2));
        assert!(source_rows.iter().any(|r| r["ip"] == "192.0.2.1"
            && r["ip_kind"] == "network"
            && r["count"] == 1
            && r["severity"] == 1));
        assert_eq!(result["destination_ips"].as_array().unwrap().len(), 1);
        assert_eq!(result["unknown_destinations"], expected - 1);
        assert_eq!(
            result["jobs"],
            serde_json::json!([{"status":"PENDING","count":1}])
        );
    }
    sqlx::query("DELETE FROM security_alerts")
        .execute(&pool)
        .await
        .unwrap();
    let empty = sqlx::query_scalar::<_, serde_json::Value>(include_str!("overview.sql"))
        .bind(3600_i64)
        .bind(12_i64)
        .bind(None::<i64>)
        .bind(false)
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(empty["total_alerts"], 0);
    assert_eq!(empty["recent"], serde_json::json!([]));
    assert_eq!(empty["source_ips"], serde_json::json!([]));
}

#[sqlx::test(migrations = "./migrations")]
async fn alert_investigation_filters_and_links(pool: PgPool) {
    let id = sqlx::query_scalar::<_, i64>("INSERT INTO security_alerts(occurred_at,source,event_type,src_ip,dest_ip,proto,rule_name,signature,category,severity,action,evidence) VALUES ('2026-10-24T10:00:00Z','SURICATA','alert','192.0.2.1','192.0.2.2','TCP','SQLi','signature','Web',1,'ALERT','evidence') RETURNING id")
        .fetch_one(&pool).await.unwrap();
    sqlx::query("INSERT INTO security_alerts(occurred_at,source,event_type,src_ip,rule_name,severity,action,evidence) VALUES ('2026-10-23T10:00:00Z','NGINX','alert','192.0.2.1','Other',2,'ALERT','test')").execute(&pool).await.unwrap();
    sqlx::query("INSERT INTO firewall_actions(ip,action,source,reason,status,event_id) VALUES ('192.0.2.1','BLOCK','AUTO','linked','ERROR',$1),('192.0.2.1','BLOCK','MANUAL','unrelated','SUCCESS',NULL)").bind(id).execute(&pool).await.unwrap();
    let app = router(state(pool));
    for path in [
        "/api/alerts/search".to_string(),
        format!("/api/alerts/{id}"),
    ] {
        assert_eq!(
            request(app.clone(), "GET", &path, None, serde_json::Value::Null)
                .await
                .0,
            StatusCode::UNAUTHORIZED
        );
    }
    let token = login(app.clone(), "viewer").await;
    let path = "/api/alerts/search?from=2026-10-24T00:00:00Z&to=2026-10-25T00:00:00Z&source=SURICATA&action=ALERT&dest_ip=192.0.2.2&severity=1&limit=1";
    let (status, result) = request(
        app.clone(),
        "GET",
        path,
        Some(&token),
        serde_json::Value::Null,
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(result["total"], 1);
    assert_eq!(result["items"][0]["id"], id);
    let (_, empty_page) = request(
        app.clone(),
        "GET",
        &format!("{path}&offset=1"),
        Some(&token),
        serde_json::Value::Null,
    )
    .await;
    assert_eq!(empty_page["total"], 1);
    assert_eq!(empty_page["items"], serde_json::json!([]));
    let (_, detail) = request(
        app.clone(),
        "GET",
        &format!("/api/alerts/{id}"),
        Some(&token),
        serde_json::Value::Null,
    )
    .await;
    assert_eq!(detail["alert"]["proto"], "TCP");
    // A second alert at the same address on another day has no transaction evidence.
    assert!(detail["related"].as_array().unwrap().is_empty());
    assert_eq!(detail["firewall"].as_array().unwrap().len(), 1);
    assert_eq!(detail["firewall"][0]["status"], "ERROR");
    let (audit_status, linked_audit) = request(
        app.clone(),
        "GET",
        &format!("/api/audit?event_id={id}"),
        Some(&token),
        serde_json::Value::Null,
    )
    .await;
    assert_eq!(audit_status, StatusCode::OK);
    assert_eq!(linked_audit.as_array().unwrap().len(), 1);
    assert_eq!(linked_audit[0]["event_id"], id);
    assert_eq!(linked_audit[0]["source"], "AUTO");
    assert!(linked_audit[0].get("completed_at").is_some());

    assert_eq!(
        request(
            app.clone(),
            "GET",
            "/api/alerts/999999",
            Some(&token),
            serde_json::Value::Null
        )
        .await
        .0,
        StatusCode::NOT_FOUND
    );
    assert_eq!(
        request(
            app.clone(),
            "GET",
            "/api/alerts/search?from=2026-10-25T00:00:00Z&to=2026-10-24T00:00:00Z",
            Some(&token),
            serde_json::Value::Null
        )
        .await
        .0,
        StatusCode::BAD_REQUEST
    );
    assert_eq!(
        request(
            app,
            "GET",
            "/api/alerts/search?dest_ip=invalid",
            Some(&token),
            serde_json::Value::Null
        )
        .await
        .0,
        StatusCode::BAD_REQUEST
    );
}

#[sqlx::test(migrations = "./migrations")]
async fn collection_status_empty_partial_error_and_recovery(pool: PgPool) {
    let s = state(pool);
    let temp = TempLog::new();
    let file = temp.file();
    let path = file.to_str().unwrap();
    std::fs::write(&file, "").unwrap();
    ingest::scan(&s, "SURICATA", path).await.unwrap();
    let empty = s.watchers.read().await["SURICATA"].clone();
    assert!(empty.last_success_at.is_some());
    assert!(empty.last_data_at.is_none());
    assert_eq!(empty.pending_bytes, Some(0));
    std::fs::write(&file, "partial").unwrap();
    ingest::scan(&s, "SURICATA", path).await.unwrap();
    let partial = s.watchers.read().await["SURICATA"].clone();
    assert_eq!(partial.pending_bytes, Some(7));
    assert!(partial.last_data_at.is_some());
    ingest::scan(&s, "SURICATA", path).await.unwrap();
    assert_eq!(
        s.watchers.read().await["SURICATA"].last_data_at,
        partial.last_data_at
    );
    std::fs::write(&file, format!("invalid\n{}", event("192.168.10.10"))).unwrap();
    ingest::scan(&s, "SURICATA", path).await.unwrap();
    let (_, Json(report)) = metrics::readiness(State(s.clone())).await;
    assert_eq!(report["collection"]["SURICATA"]["error_count"], 1);
    assert!(report["collection"]["SURICATA"]["last_alert_at"].is_string());
    assert!(report["collection"]["SURICATA"]["last_error"]["reason"].is_string());
    let last_success = s.watchers.read().await["SURICATA"].last_success_at;
    std::fs::remove_file(&file).unwrap();
    assert!(ingest::scan(&s, "SURICATA", path).await.is_err());
    let failed = s.watchers.read().await["SURICATA"].clone();
    assert_eq!(failed.state, "error");
    assert_eq!(failed.pending_bytes, None);
    assert_eq!(failed.last_success_at, last_success);
    std::fs::write(&file, "").unwrap();
    ingest::scan(&s, "SURICATA", path).await.unwrap();
    assert_eq!(s.watchers.read().await["SURICATA"].state, "watching");
    assert!(s.watchers.read().await["SURICATA"].error.is_none());
}

#[sqlx::test(migrations = "./migrations")]
async fn overview_source_buckets_and_alert_cursor(pool: PgPool) {
    for source in ["SURICATA", "NGINX", "STUDENT_AUDIT", "APPLICATION"] {
        sqlx::query("INSERT INTO security_alerts (occurred_at,source,event_type,rule_name,severity,action,evidence) VALUES (now()-interval '2 minutes',$1,'alert','fixture',2,'ALERT','{}')")
            .bind(source).execute(&pool).await.unwrap();
    }
    let report = sqlx::query_scalar::<_, serde_json::Value>(include_str!("overview.sql"))
        .bind(3600_i64)
        .bind(12_i64)
        .bind(0_i64)
        .bind(false)
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(report["alert_updates"]["count"], 4);
    assert_eq!(report["alert_updates"]["severity"], 2);
    let points = report["trend"].as_array().unwrap();
    assert_eq!(points.iter().filter(|p| p["count"] == 0).count(), 11);
    for source in ["SURICATA", "NGINX", "STUDENT_AUDIT"] {
        assert_eq!(
            points
                .iter()
                .map(|p| p["sources"][source].as_i64().unwrap())
                .sum::<i64>(),
            if source == "STUDENT_AUDIT" { 2 } else { 1 }
        );
    }
    assert!(
        report["sources"]
            .as_array()
            .unwrap()
            .iter()
            .any(|s| s["name"] == "STUDENT_AUDIT" && s["count"] == 2)
    );
    assert!(
        !report["sources"]
            .as_array()
            .unwrap()
            .iter()
            .any(|s| s["name"] == "APPLICATION")
    );
    let cursor = report["alert_updates"]["watermark"].as_i64().unwrap();
    let again = sqlx::query_scalar::<_, serde_json::Value>(include_str!("overview.sql"))
        .bind(604800_i64)
        .bind(7_i64)
        .bind(cursor)
        .bind(false)
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(again["alert_updates"]["count"], 0);
    assert_eq!(again["trend"].as_array().unwrap().len(), 7);
}

#[sqlx::test(migrations = "./migrations")]
async fn overview_public_counts_observations_and_hides_archived_ai(pool: PgPool) {
    for source in ["NGINX", "AI_SHADOW"] {
        sqlx::query("INSERT INTO security_alerts(occurred_at,source,event_type,rule_name,severity,action,evidence) VALUES(now()-interval '2 seconds',$1,'alert','fixture',2,'ALERT','{}')")
            .bind(source).execute(&pool).await.unwrap();
    }
    sqlx::query("INSERT INTO normalized_events(event_key,schema_version,source,source_instance,source_event_id,occurred_at,event_type,canonical) VALUES('fixture','1.0','NGINX','fixture','fixture',now()-interval '2 seconds','http','{\"schema_version\":\"1.0\"}')")
        .execute(&pool).await.unwrap();
    let report: serde_json::Value = sqlx::query_scalar(include_str!("overview.sql"))
        .bind(3600_i64)
        .bind(12_i64)
        .bind(0_i64)
        .bind(true)
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(report["observation_counts"]["NGINX"], 1);
    assert_eq!(report["total_alerts"], 1);
    assert_eq!(report["alert_updates"]["count"], 1);
    assert_eq!(
        report["sources"],
        serde_json::json!([{"name":"NGINX","count":1}])
    );
}

#[sqlx::test(migrations = "./migrations")]
async fn triage_permissions_conflicts_history_and_rule_evidence(pool: PgPool) {
    let id:i64=sqlx::query_scalar("INSERT INTO security_alerts(occurred_at,source,event_type,rule_name,signature,severity,action,evidence) VALUES(now(),'STUDENT_AUDIT','alert','APP-1017: test','APP-1017',2,'ALERT','{}') RETURNING id").fetch_one(&pool).await.unwrap();
    insert_application_event(
        &pool,
        application_event("STUDENT_AUDIT", "2026-11-07T00:00:00Z", None),
    )
    .await;
    let app = router(state(pool.clone()));
    let admin = login(app.clone(), "admin").await;
    let viewer = login(app.clone(), "viewer").await;
    let path = format!("/api/alerts/{id}/triage");
    let body =
        serde_json::json!({"status":"INVESTIGATING","version":0,"note":"Investigating fixture"});
    assert_eq!(
        request(app.clone(), "POST", &path, None, body.clone())
            .await
            .0,
        StatusCode::UNAUTHORIZED
    );
    assert_eq!(
        request(app.clone(), "POST", &path, Some(&viewer), body.clone())
            .await
            .0,
        StatusCode::FORBIDDEN
    );
    assert_eq!(
        request(app.clone(), "POST", &path, Some(&admin), body.clone())
            .await
            .0,
        StatusCode::OK
    );
    assert_eq!(
        request(app.clone(), "POST", &path, Some(&admin), body)
            .await
            .0,
        StatusCode::CONFLICT
    );
    assert_eq!(
        request(
            app.clone(),
            "POST",
            &path,
            Some(&admin),
            serde_json::json!({"status":"WRONG","version":1,"note":"invalid"})
        )
        .await
        .0,
        StatusCode::BAD_REQUEST
    );
    assert_eq!(
        request(
            app.clone(),
            "POST",
            &path,
            Some(&admin),
            serde_json::json!({"status":"RESOLVED","version":1,"note":" "})
        )
        .await
        .0,
        StatusCode::BAD_REQUEST
    );
    let (_, detail) = request(
        app.clone(),
        "GET",
        &format!("/api/alerts/{id}"),
        Some(&viewer),
        serde_json::Value::Null,
    )
    .await;
    assert_eq!(detail["triage_history"].as_array().unwrap().len(), 1);
    assert_eq!(detail["alert"]["triage_version"], 1);
    assert_eq!(detail["alert"]["action"], "ALERT");
    assert_eq!(detail["triage_history"][0]["actor"], "admin");
    let (_, list) = request(
        app.clone(),
        "GET",
        "/api/alerts/search?triage_status=INVESTIGATING",
        Some(&viewer),
        serde_json::Value::Null,
    )
    .await;
    assert_eq!(list["total"], 1);
    let (_, list) = request(
        app.clone(),
        "GET",
        "/api/alerts/search?triage_status=NEW",
        Some(&viewer),
        serde_json::Value::Null,
    )
    .await;
    assert_eq!(list["total"], 0);
    let (_, rules) = request(
        app.clone(),
        "GET",
        "/api/rules",
        Some(&viewer),
        serde_json::Value::Null,
    )
    .await;
    let rule = rules
        .as_array()
        .unwrap()
        .iter()
        .find(|r| r["code"] == "APP-1017")
        .unwrap();
    assert_eq!(rule["verification"]["last_alert"]["alert_id"], id);
    assert_eq!(rule["verification"]["deployment"], "BUILT_IN");
    assert_eq!(rule["verification"]["tested_current_deployment"], false);
    let (_, health) = request(
        app.clone(),
        "GET",
        "/api/status",
        Some(&viewer),
        serde_json::Value::Null,
    )
    .await;
    assert!(health["collection"]["STUDENT_AUDIT"]["last_ingested_at"].is_string());
    assert!(health["collection"]["STUDENT_AUDIT"]["last_ingested_event_at"].is_string());
    assert_eq!(health["dataset_collection"], false);
    assert!(health["checked_at"].is_string());
    let sensor = rules
        .as_array()
        .unwrap()
        .iter()
        .find(|r| r["source"] == "SURICATA")
        .unwrap();
    assert_eq!(sensor["verification"]["deployment"], "UNVERIFIED");
    assert_eq!(
        sqlx::query_scalar::<_, i64>("SELECT count(*) FROM firewall_actions")
            .fetch_one(&pool)
            .await
            .unwrap(),
        0
    );
}

#[sqlx::test(migrations = false)]
async fn rust_idps_database_upgrades_to_ai_without_rewriting_history(pool: PgPool) {
    let full = sqlx::migrate!("./migrations");
    let original = sqlx::migrate::Migrator {
        migrations: std::borrow::Cow::Owned(
            full.iter().filter(|m| m.version <= 10).cloned().collect(),
        ),
        ..sqlx::migrate::Migrator::DEFAULT
    };
    original.run(&pool).await.unwrap();
    let before: Vec<(i64, Vec<u8>)> =
        sqlx::query_as("SELECT version,checksum FROM _sqlx_migrations ORDER BY version")
            .fetch_all(&pool)
            .await
            .unwrap();
    assert_eq!(before.len(), 10);
    sqlx::query("INSERT INTO security_alerts(occurred_at,source,event_type,rule_name,severity,action,evidence,triage_status) VALUES(now(),'NGINX','alert','retained',2,'ALERT','retained evidence','INVESTIGATING')").execute(&pool).await.unwrap();
    full.run(&pool).await.unwrap();
    full.run(&pool).await.unwrap();
    let after: Vec<(i64, Vec<u8>)> = sqlx::query_as(
        "SELECT version,checksum FROM _sqlx_migrations WHERE version<=10 ORDER BY version",
    )
    .fetch_all(&pool)
    .await
    .unwrap();
    assert_eq!(before, after);
    assert_eq!(
        sqlx::query_scalar::<_, String>(
            "SELECT triage_status FROM security_alerts WHERE rule_name='retained'"
        )
        .fetch_one(&pool)
        .await
        .unwrap(),
        "INVESTIGATING"
    );
    for table in [
        "ai_shadow_results",
        "ai_shadow_worker",
        "request_correlations",
        "glu207_shadow_results",
        "detector_alert_links",
    ] {
        assert_eq!(
            sqlx::query_scalar::<_, i64>(&format!("SELECT count(*) FROM {table}"))
                .fetch_one(&pool)
                .await
                .unwrap(),
            0
        );
    }
    assert_eq!(
        sqlx::query_scalar::<_, i64>("SELECT count(*) FROM _sqlx_migrations")
            .fetch_one(&pool)
            .await
            .unwrap(),
        full.iter().count() as i64
    );
    let untouched: bool = sqlx::query_scalar("SELECT client_ip IS NULL AND network_src_ip IS NULL AND client_ip_verified IS NULL FROM security_alerts WHERE rule_name='retained'").fetch_one(&pool).await.unwrap();
    assert!(
        untouched,
        "migration must not invent historical attribution"
    );
}

#[sqlx::test(migrations = "./migrations")]
async fn checkpoint_restart_rotation_partial_and_conflict(pool: PgPool) {
    let s = state(pool.clone());
    let temp = TempLog::new();
    let path = temp.file();
    let line = format!(
        "123\t0\tproof\treceipt\t192.0.2.1\trid\thttps\tlab\t{}\n",
        "a".repeat(32)
    );
    std::fs::write(&path, line.trim_end()).unwrap();
    ingest::scan(&s, "SURICATA_LUA", path.to_str().unwrap())
        .await
        .unwrap();
    let count: i64 = sqlx::query_scalar("SELECT count(*) FROM suricata_lua_shadow")
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(count, 0);
    std::fs::write(&path, &line).unwrap();
    ingest::scan(&s, "SURICATA_LUA", path.to_str().unwrap())
        .await
        .unwrap();
    let restarted = state(pool.clone());
    ingest::scan(&restarted, "SURICATA_LUA", path.to_str().unwrap())
        .await
        .unwrap();
    let n: i64 = sqlx::query_scalar("SELECT duplicate_count FROM suricata_lua_shadow")
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(n, 0);
    std::fs::rename(&path, path.with_extension("json.1")).unwrap();
    std::fs::write(&path, &line).unwrap();
    ingest::scan(&restarted, "SURICATA_LUA", path.to_str().unwrap())
        .await
        .unwrap();
    let n: i64 = sqlx::query_scalar("SELECT duplicate_count FROM suricata_lua_shadow")
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(n, 1);
    std::fs::write(&path, line.replace("receipt", "conflicting")).unwrap();
    ingest::scan(&restarted, "SURICATA_LUA", path.to_str().unwrap())
        .await
        .unwrap();
    let bad: bool = sqlx::query_scalar("SELECT mismatched FROM suricata_lua_shadow")
        .fetch_one(&pool)
        .await
        .unwrap();
    assert!(bad);
}

#[sqlx::test(migrations = "./migrations")]
async fn lua_shadow_rollback_and_generation_view(pool: PgPool) {
    let generation = "a".repeat(32);
    let row = format!("123\t0\tproof\treceipt\t192.0.2.1\trid\thttps\tlab\t{generation}\n");
    let mut tx = pool.begin().await.unwrap();
    crate::lua_shadow::ingest(&mut tx, "rolled-back", row.as_bytes())
        .await
        .unwrap();
    tx.rollback().await.unwrap();
    for table in ["suricata_lua_shadow", "suricata_lua_seen"] {
        let count: i64 = sqlx::query_scalar(&format!("SELECT count(*) FROM {table}"))
            .fetch_one(&pool)
            .await
            .unwrap();
        assert_eq!(count, 0);
    }
    let mut tx = pool.begin().await.unwrap();
    crate::lua_shadow::ingest(&mut tx, "committed", row.as_bytes())
        .await
        .unwrap();
    tx.commit().await.unwrap();
    let id: i64 = sqlx::query_scalar("INSERT INTO security_alerts(occurred_at,source,event_type,rule_name,severity,action,evidence) VALUES(now(),'SURICATA','alert','test',2,'ALERT','{}') RETURNING id").fetch_one(&pool).await.unwrap();
    sqlx::query("INSERT INTO detector_alert_links(alert_id,source_instance,flow_id,tx_id,request_id,link_basis) VALUES($1,'local','123',0,'rid','SENSOR_TRANSACTION')").bind(id).execute(&pool).await.unwrap();
    async fn status(pool: &PgPool, id: i64) -> String {
        sqlx::query_scalar("SELECT status FROM suricata_lua_alert_status WHERE alert_id=$1")
            .bind(id)
            .fetch_one(pool)
            .await
            .unwrap()
    }
    assert_eq!(status(&pool, id).await, "PENDING_GENERATION");
    sqlx::query("UPDATE detector_alert_links SET source_instance=$2 WHERE alert_id=$1")
        .bind(id)
        .bind(format!("suricata-{}", "b".repeat(32)))
        .execute(&pool)
        .await
        .unwrap();
    assert_eq!(status(&pool, id).await, "PENDING_EVIDENCE");
    sqlx::query("UPDATE detector_alert_links SET source_instance=$2 WHERE alert_id=$1")
        .bind(id)
        .bind(format!("suricata-{generation}"))
        .execute(&pool)
        .await
        .unwrap();
    assert_eq!(status(&pool, id).await, "MATCHED_SHADOW");
    sqlx::query("UPDATE detector_alert_links SET request_id='other' WHERE alert_id=$1")
        .bind(id)
        .execute(&pool)
        .await
        .unwrap();
    assert_eq!(status(&pool, id).await, "MISMATCHED");
    sqlx::query("UPDATE detector_alert_links SET request_id='rid' WHERE alert_id=$1")
        .bind(id)
        .execute(&pool)
        .await
        .unwrap();
    let mut tx = pool.begin().await.unwrap();
    crate::lua_shadow::ingest(&mut tx, "copy", row.as_bytes())
        .await
        .unwrap();
    tx.commit().await.unwrap();
    assert_eq!(status(&pool, id).await, "DUPLICATE_SHADOW");
    let mut tx = pool.begin().await.unwrap();
    crate::lua_shadow::ingest(
        &mut tx,
        "conflict",
        row.replace("receipt", "changed").as_bytes(),
    )
    .await
    .unwrap();
    tx.commit().await.unwrap();
    assert_eq!(status(&pool, id).await, "MISMATCHED");
    let verified: bool = sqlx::query_scalar(
        "SELECT client_ip_verified FROM suricata_lua_alert_status WHERE alert_id=$1",
    )
    .bind(id)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert!(!verified);
}

#[sqlx::test(migrations = "./migrations")]
async fn c2_http_roles_and_closed_legacy_routes(pool: PgPool) {
    let app = router(state(pool.clone()));
    let viewer = login(app.clone(), "viewer").await;
    let admin = login(app.clone(), "admin").await;
    for (method, path, body) in [
        (
            "POST",
            "/api/prevention/proposals",
            serde_json::json!({"alert_id":1,"reason":"test","idempotency_key":"http","ttl_seconds":60}),
        ),
        (
            "POST",
            "/api/prevention/proposals/1/review",
            serde_json::json!({"approve":true,"reason":"test"}),
        ),
        (
            "POST",
            "/api/blocked-ips",
            serde_json::json!({"ip":"8.8.8.8","reason":"test"}),
        ),
        (
            "DELETE",
            "/api/blocked-ips/8.8.8.8",
            serde_json::Value::Null,
        ),
    ] {
        assert_eq!(
            request(app.clone(), method, path, None, body.clone())
                .await
                .0,
            StatusCode::UNAUTHORIZED
        );
        assert_eq!(
            request(app.clone(), method, path, Some(&viewer), body.clone())
                .await
                .0,
            StatusCode::FORBIDDEN
        );
        let status = request(app.clone(), method, path, Some(&admin), body)
            .await
            .0;
        assert_eq!(status, StatusCode::BAD_REQUEST);
    }
    assert_eq!(
        request(
            app.clone(),
            "GET",
            "/api/prevention/proposals",
            Some(&viewer),
            serde_json::Value::Null
        )
        .await
        .0,
        StatusCode::FORBIDDEN
    );
    assert_eq!(
        request(
            app,
            "GET",
            "/api/prevention/proposals",
            Some(&admin),
            serde_json::Value::Null
        )
        .await
        .0,
        StatusCode::OK
    );
    let jobs: i64 = sqlx::query_scalar("SELECT count(*) FROM firewall_actions")
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(jobs, 0);
}

#[sqlx::test(migrations = "./migrations")]
async fn c3_ai_intake_http_auth_closed_without_key(pool: PgPool) {
    let app = router(state(pool));
    let viewer = login(app.clone(), "viewer").await;
    let admin = login(app.clone(), "admin").await;
    let body = serde_json::json!({"payload":"{}","mac":"00"});
    assert_eq!(
        request(
            app.clone(),
            "POST",
            "/api/prevention/ai-verdict",
            None,
            body.clone()
        )
        .await
        .0,
        StatusCode::UNAUTHORIZED
    );
    assert_eq!(
        request(
            app.clone(),
            "POST",
            "/api/prevention/ai-verdict",
            Some(&viewer),
            body.clone()
        )
        .await
        .0,
        StatusCode::FORBIDDEN
    );
    assert_eq!(
        request(
            app,
            "POST",
            "/api/prevention/ai-verdict",
            Some(&admin),
            body
        )
        .await
        .0,
        StatusCode::BAD_REQUEST
    );
}

#[sqlx::test(migrations = false)]
async fn r35_legacy_ai_history_rekey_then_apply_https(pool: PgPool) {
    let full = sqlx::migrate!("./migrations");
    let old = sqlx::migrate::Migrator {
        migrations: std::borrow::Cow::Owned(
            full.iter()
                .filter(|m| m.version <= 13 || m.version == 18)
                .cloned()
                .map(|mut m| {
                    if m.version == 18 {
                        m.version = 14;
                    }
                    m
                })
                .collect(),
        ),
        ..sqlx::migrate::Migrator::DEFAULT
    };
    old.run(&pool).await.unwrap();
    sqlx::query("INSERT INTO hybrid_incidents(request_id,evidence_fingerprint,policy_version,observed_at,decision) VALUES('retained','sha','v1',now(),'{}')")
        .execute(&pool).await.unwrap();
    assert!(full.run(&pool).await.is_err());
    sqlx::raw_sql(include_str!("../scripts/rekey-ai-hybrid-migration.sql"))
        .execute(&pool)
        .await
        .unwrap();
    full.run(&pool).await.unwrap();
    full.run(&pool).await.unwrap();
    assert_eq!(
        sqlx::query_scalar::<_, String>("SELECT request_id FROM hybrid_incidents")
            .fetch_one(&pool)
            .await
            .unwrap(),
        "retained"
    );
    assert_eq!(
        sqlx::query_scalar::<_, i64>("SELECT count(*) FROM _sqlx_migrations")
            .fetch_one(&pool)
            .await
            .unwrap(),
        full.iter().count() as i64
    );
}

#[sqlx::test(migrations = "./migrations")]
async fn realtime_committed_alert_reaches_two_viewers(pool: PgPool) {
    use std::time::Duration;
    let app = router(state(pool.clone()));
    assert_eq!(
        request(
            app.clone(),
            "GET",
            "/api/events",
            None,
            serde_json::Value::Null
        )
        .await
        .0,
        StatusCode::UNAUTHORIZED
    );
    let token = login(app.clone(), "viewer").await;
    let mut bodies = Vec::new();
    for _ in 0..2 {
        let response = app
            .clone()
            .oneshot(
                Request::get("/api/events")
                    .header("authorization", format!("Bearer {token}"))
                    .body(Body::empty())
                    .unwrap(),
            )
            .await
            .unwrap();
        assert_eq!(response.status(), StatusCode::OK);
        let mut body = response.into_body();
        let first = body.frame().await.unwrap().unwrap().into_data().unwrap();
        assert!(String::from_utf8_lossy(&first).contains("event: resync"));
        bodies.push(body);
    }
    let worker = tokio::spawn(realtime::listen(pool.clone()));
    for body in &mut bodies {
        tokio::time::timeout(Duration::from_secs(4), body.frame())
            .await
            .unwrap()
            .unwrap()
            .unwrap();
    }
    let insert = "INSERT INTO security_alerts(occurred_at,source,event_type,rule_name,severity,action,evidence) VALUES(now(),'SURICATA','alert','sse-test',2,'ALERT','{}') RETURNING id";
    let mut tx = pool.begin().await.unwrap();
    sqlx::query(insert).execute(&mut *tx).await.unwrap();
    tx.rollback().await.unwrap();
    let mut tx = pool.begin().await.unwrap();
    let id: i64 = sqlx::query_scalar(insert)
        .fetch_one(&mut *tx)
        .await
        .unwrap();
    tx.commit().await.unwrap();
    let since = std::time::Instant::now();
    for body in &mut bodies {
        let frame = tokio::time::timeout(Duration::from_secs(1), body.frame())
            .await
            .unwrap()
            .unwrap()
            .unwrap()
            .into_data()
            .unwrap();
        let s = String::from_utf8_lossy(&frame);
        assert!(s.contains("event: alert.created") && s.contains(&format!("data: {id}\n")));
    }
    eprintln!("commit return to two SSE readers: {:?}", since.elapsed());
    let mut tx = pool.begin().await.unwrap();
    for _ in 0..4 {
        sqlx::query("SELECT pg_notify('ws_logs_updated', '')").execute(&mut *tx).await.unwrap();
    }
    tx.commit().await.unwrap();
    for body in &mut bodies {
        let data = tokio::time::timeout(Duration::from_secs(2), body.frame())
            .await.unwrap().unwrap().unwrap().into_data().unwrap();
        assert!(String::from_utf8_lossy(&data).contains("event: logs.updated"));
    }
    worker.abort();
}

#[sqlx::test(migrations = "./migrations")]
async fn p02_cohort_through_collector_registry_and_authenticated_metrics(pool: PgPool) {
    use serde_json::{Value, json};
    let temp = TempLog::new();
    let journal = temp.0.join("correlation.jsonl");
    let fixture =
        std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("deploy/aws-r48/test_pipeline.py");
    assert!(
        std::process::Command::new("python3")
            .arg("-B")
            .arg(fixture)
            .arg("--emit")
            .arg(&temp.0)
            .status()
            .unwrap()
            .success()
    );
    let st = state(pool.clone());
    for _ in 0..2 {
        ingest::scan(&st, "THREE_SOURCE", journal.to_str().unwrap())
            .await
            .unwrap();
    }
    std::fs::copy(&journal, temp.0.join("correlation.jsonl.1")).unwrap();
    ingest::scan(&st, "THREE_SOURCE", journal.to_str().unwrap())
        .await
        .unwrap();
    let app = router(st);
    let path = "/api/pipeline/window?from=2023-11-14T22:13:00Z&until=2023-11-14T22:15:00Z";
    assert_eq!(
        request(app.clone(), "GET", path, None, Value::Null).await.0,
        StatusCode::UNAUTHORIZED
    );
    let viewer = login(app.clone(), "viewer").await;
    let (status, v) = request(app.clone(), "GET", path, Some(&viewer), Value::Null).await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(v["requests"], 171);
    assert_eq!(v["terminal"], 171);
    assert_eq!(v["pending"], 0);
    assert_eq!(v["orphan_stages"], 0);
    assert_eq!(v["complete_input"], 166);
    assert_eq!(
        v["dispositions"],
        json!({"MATCHED":165,"AMBIGUOUS":1,"ERROR":1,"LATE":1,"MISSING":3})
    );
    assert_eq!(v["physical_inputs"], 682);
    assert_eq!(v["normalized_inputs"], 678);
    assert_eq!(v["input_by_source"]["edge"]["duplicate"], 1);
    for (table, expected) in [
        ("request_correlations", 166),
        ("correlation_revisions", 166),
        ("ingestion_errors", 0),
        ("firewall_actions", 0),
    ] {
        assert_eq!(
            sqlx::query_scalar::<_, i64>(&format!("SELECT count(*) FROM {table}"))
                .fetch_one(&pool)
                .await
                .unwrap(),
            expected
        );
    }
    let (status, r) = request(app, "GET", "/api/rules", Some(&viewer), Value::Null).await;
    assert_eq!(status, StatusCode::OK);
    let items = r.as_array().unwrap();
    assert_eq!(items.len(), 59);
    for item in items {
        let meta = &item["registry"];
        assert_eq!(meta["definition"]["code"], item["code"]);
        assert_eq!(meta["declared"], true);
        assert_eq!(meta["validated"], "UNVERIFIED");
        assert_eq!(meta["observed"], "NO_RETAINED_ALERT");
    }
    let projection:Value=sqlx::query_scalar("SELECT to_jsonb(v) FROM foundation_records_v2 v WHERE kind='correlation_result' AND processing_status='MATCHED' LIMIT 1").fetch_one(&pool).await.unwrap();
    assert_eq!(
        projection["payload"]["sources"],
        json!(["NGINX", "STUDENT_AUDIT", "SURICATA"])
    );
    assert_eq!(projection["assertion_class"], "VERIFIED_BINDING");
}

#[sqlx::test(migrations = "./migrations")]
async fn p02_beta_json_projection_and_reject_private_metadata(pool: PgPool) {
    use serde_json::{Value, json};
    let mut event = application_event("STUDENT_AUDIT", "2023-11-14T22:13:20Z", None);
    event.username = Some("private-fixture-only".into());
    event.flow = Some(events::FlowFeatures {
        bytes_to_server: Some(u64::MAX),
        ..Default::default()
    });
    let id = insert_application_event(&pool, event).await;
    let origin: (String, String) = sqlx::query_as(
        "SELECT processing_status,assertion_class FROM foundation_records_v2 WHERE record_id=$1",
    )
    .bind(format!("observed_event:{id}"))
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(origin, ("PROJECTED".into(), "DERIVED".into()));
    let row: Value =
        sqlx::query_scalar("SELECT to_jsonb(v) FROM foundation_records_v2 v WHERE record_id=$1")
            .bind(format!("normalized_event:{id}"))
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(row["payload"]["flow"]["bytes_to_server"], json!(u64::MAX));
    assert!(
        row["payload"]["flow"]
            .as_object()
            .unwrap()
            .contains_key("duration_seconds")
    );
    assert!(row["payload"]["flow"]["duration_seconds"].is_null());
    assert!(row["payload"]["query_features"].is_null());
    assert!(!row.to_string().contains("private-fixture-only"));
    let redacted: Value =
        sqlx::query_scalar("SELECT foundation_numeric_fields($1,ARRAY['bytes_to_client'])")
            .bind(json!({"private":"private-fixture-only","bytes_to_client":{"private":"secret"}}))
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(redacted, json!({}));
    let private = json!({"schema_version":"pipeline-1","kind":"batch","event_id":"c".repeat(32),"source":"edge",
                       "observed_at":Utc::now(),"counts":{"accepted":1},"headers":"private-fixture-only"});
    let mut tx = pool.begin().await.unwrap();
    pipeline::ingest(
        &mut tx,
        "fixture-key",
        &serde_json::to_vec(&private).unwrap(),
    )
    .await
    .unwrap();
    tx.commit().await.unwrap();
    let reason: String =
        sqlx::query_scalar("SELECT reason FROM ingestion_errors WHERE event_key='fixture-key'")
            .fetch_one(&pool)
            .await
            .unwrap();
    assert!(!reason.contains("private-fixture-only"));
    assert_eq!(
        sqlx::query_scalar::<_, i64>("SELECT count(*) FROM pipeline_journal")
            .fetch_one(&pool)
            .await
            .unwrap(),
        0
    );
}

#[sqlx::test(migrations = "./migrations")]
async fn p03_funnel_model_isolation_and_rbac(pool: PgPool) {
    use serde_json::{Value, json};
    let slots: Value = serde_json::from_str(include_str!(
        "../../ai-training/contracts/quality-freeze-r37/slots.json"
    ))
    .unwrap();
    let slot = &slots["slots"]["candidate"];
    let now = Utc::now().timestamp_nanos_opt().unwrap() - 2_000_000_000;
    let mut tx = pool.begin().await.unwrap();
    for i in 0..9 {
        let rid = format!("{i:032x}");
        let mut row = json!({"request_id":rid,"version":slot["version"],"model_sha256":slot["sha256"],"schema":slots["abi"],
            "dispatch_ns":now,"receipt_ns":now+1,"available_ns":now+2,"cutoff_ns":now+1_000_000_000i64,"guard_ns":1000000,"status":"SCORED","score":slot["threshold"],"threshold":slot["threshold"],"enforcement":false});
        sqlx::query("INSERT INTO normalized_events(event_key,schema_version,source,source_instance,source_event_id,occurred_at,observed_at,request_id,event_type,canonical) VALUES($1,'1.0','NGINX','fixture',$1,now(),now()-interval '5 seconds',$1,'http',$2)")
        .bind(&rid).bind(json!({"schema_version":"1.0","observation_leg":if i<7 {"signed"}else if i==7 {"direct"}else{"unknown"},"ai_projection":i<7})).execute(&mut *tx).await.unwrap();
        if i >= 7 {
            continue;
        }
        let marker = json!({"kind":"input-receipt-1","request_id":rid,"version":slot["version"],"model_sha256":slot["sha256"],"receipt_ns":now+1});
        https_research::ingest(&mut tx, "marker", &serde_json::to_vec(&marker).unwrap(), None)
            .await
            .unwrap();
        if i == 6 {
            continue;
        }
        if i == 1 {
            row["score"] = json!(1.0);
        }
        if i >= 2 {
            row["score"] = Value::Null;
            row["status"] = json!(["ABSTAIN", "CONFLICT", "INFERENCE_ERROR", "ABSTAIN"][i - 2]);
            if i == 5 {
                row["available_ns"] = json!(now + 1_000_000_000i64);
            }
        }
        for _ in 0..2 {
            https_research::ingest(&mut tx, "sample", &serde_json::to_vec(&row).unwrap(), None)
                .await
                .unwrap();
        }
        if i == 0 {
            let rollback = &slots["slots"]["rollback"];
            for (dst, src) in [
                ("version", "version"),
                ("model_sha256", "sha256"),
                ("threshold", "threshold"),
            ] {
                row[dst] = rollback[src].clone();
            }
            https_research::ingest(&mut tx, "shadow", &serde_json::to_vec(&row).unwrap(), None)
                .await
                .unwrap();
        }
    }
    tx.commit().await.unwrap();
    let app = router(state(pool.clone()));
    let path = "/api/ai/funnel";
    assert_eq!(
        request(app.clone(), "GET", path, None, Value::Null).await.0,
        StatusCode::UNAUTHORIZED
    );
    let viewer = login(app.clone(), "viewer").await;
    let (status, v) = request(app, "GET", path, Some(&viewer), Value::Null).await;
    assert_eq!(status, StatusCode::OK);
    for (k, n) in [
        ("total_requests", 9),
        ("eligible", 7),
        ("out_of_scope", 1),
        ("unknown_scope", 1),
        ("input_received", 7),
        ("explicit_input", 7),
        ("persisted", 6),
        ("available_through_api", 6),
        ("scored", 2),
        ("above_threshold", 1),
        ("below_or_equal", 1),
        ("abstain", 1),
        ("late", 1),
        ("conflict", 1),
        ("error", 1),
        ("missing", 1),
        ("input_without_result", 1),
    ] {
        assert_eq!(v[k], n, "{k}");
    }
    let rows: i64 = sqlx::query_scalar("SELECT count(*) FROM model_receipts")
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(rows, 7);
    assert_eq!(
        sqlx::query_scalar::<_, i64>(
            "SELECT count(*) FROM https_research_observations WHERE conflicted"
        )
        .fetch_one(&pool)
        .await
        .unwrap(),
        1
    );
}

#[sqlx::test(migrations = "./migrations")]
async fn p03_edge_metadata_to_alert_api(pool: PgPool) {
    use serde_json::{Value, json};
    let temp = TempLog::new();
    let codes = ["SQLI", "XSS", "PATH_TRAVERSAL", "COMMAND_INJECTION"];
    let mut lines = String::new();
    for i in 0..=codes.len() {
        let rid = format!("{:032x}", i + 1);
        let mut signals = json!({});
        if let Some(code) = codes.get(i) {
            signals[*code] = json!(true);
        }
        let line = json!({"timestamp":Utc::now(),"event_id":format!("r51-main-{rid}"),"request_id":rid,"http_method":"GET","uri_path":"/catalog","status":200,"client_ip":"192.0.2.8","observation_leg":"direct","rule_signals":signals});
        lines.push_str(&format!("{line}\n"));
    }
    std::fs::write(temp.file(), lines).unwrap();
    let mut st = state(pool.clone());
    Arc::make_mut(&mut st.ingestion).collect_all = true;
    ingest::scan(&st, "NGINX", temp.file().to_str().unwrap())
        .await
        .unwrap();
    let app = router(st);
    let viewer = login(app.clone(), "viewer").await;
    let (_, list) = request(
        app.clone(),
        "GET",
        "/api/alerts",
        Some(&viewer),
        Value::Null,
    )
    .await;
    let items = list.as_array().unwrap();
    assert_eq!(items.len(), 4);
    for code in codes {
        let item = items
            .iter()
            .find(|a| {
                a["rule_name"]
                    == format!(
                        "NGINX: {}",
                        match code {
                            "SQLI" => "SQL Injection",
                            "XSS" => "Cross-Site Scripting",
                            "PATH_TRAVERSAL" => "Path Traversal / LFI",
                            _ => "Command Injection",
                        }
                    )
            })
            .unwrap();
        let uri = format!("/api/alerts/{}", item["id"]);
        let (status, d) = request(app.clone(), "GET", &uri, Some(&viewer), Value::Null).await;
        assert_eq!(status, StatusCode::OK);
        assert_eq!(d["investigation"]["rule_code"], code);
        assert_eq!(d["investigation"]["network"]["status"], "OBSERVED");
        assert_eq!(d["investigation"]["normalized"]["uri_path"], "/catalog");
        assert!(d["investigation"]["network"]["verified_client_ip"].is_null());
    }
}

/// Check the viewer-facing contract against the same rows emitted by the detector fixtures.
pub(crate) async fn check_audit_details(pool: &PgPool, codes: &[&str]) {
    use serde_json::Value;
    let app = router(state(pool.clone()));
    let token = login(app.clone(), "viewer").await;
    for &code in codes {
        let id: i64 = sqlx::query_scalar(
            "SELECT id FROM security_alerts WHERE source='STUDENT_AUDIT' AND rule_code=$1 ORDER BY id LIMIT 1"
        ).bind(code).fetch_one(pool).await.unwrap();
        let (status, detail) = request(
            app.clone(),
            "GET",
            &format!("/api/alerts/{id}"),
            Some(&token),
            Value::Null,
        )
        .await;
        assert_eq!(status, StatusCode::OK);
        assert_eq!(detail["rule_id"], code);
        let view = &detail["investigation"];
        assert_eq!(view["rule_code"], code);
        assert_eq!(view["detection"]["rule_code"], code);
        assert!(view["detection"]["event_count"].as_u64().unwrap() > 0);
        assert!(view["network"]["verified_client_ip"].is_null());
        let group = &view["student_audit_group"];
        assert_eq!(group["prevention_eligible"], false);
        if let Some(trigger) = group["trigger"].as_object() {
            assert_eq!(trigger["request_id"], detail["link"]["request_id"]);
            assert_eq!(trigger["provenance"], "DETECTOR_ALERT_LINK_AND_UNIQUE_AUDIT_EVENT");
            for key in ["session_hmac", "user_id", "username", "cookie", "client_ip"] {
                assert!(!trigger.contains_key(key));
            }
        }
        if code == "APP-1012" {
            assert_eq!(group["subject_scope"], "ACTOR_GROUP");
            assert!(group["subject_ip"].is_null());
            assert!(detail["alert"]["src_ip"].is_null());
            assert_eq!(view["network"]["status"], "NOT_APPLICABLE");
            assert!(view["network"]["client_ip"].is_null());
            assert_eq!(detail["related"].as_array().unwrap().len(), 0);
            let (status, result) = request(
                app.clone(),
                "GET",
                "/api/alerts/search?search=APP-1012",
                Some(&token),
                Value::Null,
            )
            .await;
            assert_eq!(status, StatusCode::OK);
            assert_eq!(result["total"], 1);
            assert!(result["items"][0]["src_ip"].is_null());
            let overview: Value = sqlx::query_scalar(include_str!("overview.sql"))
                .bind(3600_i64)
                .bind(12_i64)
                .bind(None::<i64>)
                .bind(false)
                .fetch_one(pool)
                .await
                .unwrap();
            assert!(
                overview["source_ips"]
                    .as_array()
                    .unwrap()
                    .iter()
                    .all(|r| r["ip"] != "192.0.2.5")
            );
        } else {
            assert_eq!(group["subject_scope"], "IP_GROUP");
            let stored_address = detail["alert"]["src_ip"].as_str()
                .and_then(|value| value.parse::<std::net::IpAddr>().ok());
            if stored_address.is_some_and(|address| address.is_loopback()) {
                // The alert keeps the observed network address, while a
                // loopback group cannot be presented as an attributable client.
                assert_eq!(group["subject_status"], "UNAVAILABLE");
                assert!(group["subject_ip"].is_null());
                assert!(group["subject_provenance"].is_null());
            } else {
                assert_eq!(group["subject_status"], "OBSERVED");
                assert_eq!(group["subject_ip"], detail["alert"]["src_ip"]);
                assert_eq!(group["subject_provenance"], "STORED_ALERT_GROUP_ADDRESS");
            }
        }
    }
}

#[sqlx::test(migrations = "./migrations")]
async fn student_episode_updates_preserve_initial_request_link(pool: PgPool) {
    use std::fmt::Write;

    let log = TempLog::new();
    let mut st = state(pool.clone());
    Arc::make_mut(&mut st.ingestion).collect_all = true;
    let base = Utc::now() - chrono::Duration::seconds(30);
    let cases = [
        ("APP-1005", 15, true),
        ("APP-1018", 5, true),
        ("APP-1018", 5, false),
    ];
    let mut lines = String::new();
    for (group, (code, threshold, has_initial_request)) in cases.into_iter().enumerate() {
        for n in 1..=threshold + 1 {
            let mut event =
                events::CanonicalEvent::new("STUDENT_AUDIT", base + chrono::Duration::seconds(n));
            event.event_id = format!("episode-{group}-{n}");
            event.source_instance = format!("episode-fixture-{group}");
            event.request_id = (n != threshold || has_initial_request)
                .then(|| format!("{:016x}{n:016x}", group + 1));
            event.client_ip = Some("192.0.2.10".parse().unwrap());
            event.uri_path = Some("/catalog".into());
            event.http_method = Some("POST".into());
            event.status_code = Some(if code == "APP-1005" { 400 } else { 403 });
            event.outcome = "failure".into();
            event.redacted = true;
            if code == "APP-1018" {
                event.security = Some(events::SecuritySignals {
                    reasons: vec!["CSRF_INVALID".into()],
                    account_hmac: None,
                    object_hmac: None,
                    forbidden_fields: Vec::new(),
                });
            }
            writeln!(lines, "{}", serde_json::to_string(&event).unwrap()).unwrap();
        }
    }
    std::fs::write(log.file(), lines.repeat(2)).unwrap();
    ingest::scan(&st, "STUDENT_AUDIT", log.file().to_str().unwrap())
        .await
        .unwrap();

    let episodes: Vec<(String, i64, Option<String>, Option<String>)> = sqlx::query_as(
        "SELECT a.rule_code,(a.evidence::jsonb->>'event_count')::bigint,
                l.request_id,a.evidence::jsonb->>'request_id'
         FROM security_alerts a LEFT JOIN detector_alert_links l ON l.alert_id=a.id
         WHERE a.rule_code IN ('APP-1005','APP-1018')
         ORDER BY a.evidence::jsonb->>'source_instance'",
    )
    .fetch_all(&pool)
    .await
    .unwrap();
    let expected: Vec<_> = cases
        .into_iter()
        .enumerate()
        .map(|(group, (code, threshold, linked))| {
            let request = linked.then(|| format!("{:016x}{threshold:016x}", group + 1));
            (code.to_owned(), threshold + 1, request.clone(), request)
        })
        .collect();
    assert_eq!(episodes, expected);
    let events: i64 = sqlx::query_scalar("SELECT count(*) FROM normalized_events")
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(events, cases.into_iter().map(|(_, n, _)| n + 1).sum::<i64>());
    let actions: i64 = sqlx::query_scalar("SELECT count(*) FROM firewall_actions")
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(actions, 0);
    check_audit_details(&pool, &["APP-1005", "APP-1018"]).await;
}

#[sqlx::test(migrations = "./migrations")]
async fn student_benign_rule_panel_keeps_all_events_without_alerts(pool: PgPool) {
    use std::fmt::Write;

    let log = TempLog::new();
    let mut st = state(pool.clone());
    Arc::make_mut(&mut st.ingestion).collect_all = true;
    let cases = [
        ("GET", "/api/auth/csrf", 200),
        ("POST", "/api/auth/login", 204),
        ("GET", "/api/auth/me", 200),
        ("GET", "/api/classes", 200),
        ("GET", "/api/students", 200),
        ("POST", "/api/faculties", 201),
        ("POST", "/api/auth/logout", 204),
        ("GET", "/api/auth/me", 401), // Normal session bootstrap after logout.
    ];
    let base = Utc::now() - chrono::Duration::seconds(30);
    let mut lines = String::new();
    for (index, (method, path, status)) in cases.into_iter().enumerate() {
        let mut event = events::CanonicalEvent::new(
            "STUDENT_AUDIT",
            base + chrono::Duration::seconds(index as i64),
        );
        event.event_id = format!("benign-audit-{index}");
        event.source_instance = "benign-audit-panel".into();
        event.request_id = Some(format!("{:032x}", index + 1));
        event.client_ip = Some("192.0.2.10".parse().unwrap());
        event.uri_path = Some(path.into());
        event.http_method = Some(method.into());
        event.status_code = Some(status);
        event.outcome = if status < 400 { "success" } else { "failure" }.into();
        event.redacted = true;
        writeln!(lines, "{}", serde_json::to_string(&event).unwrap()).unwrap();
    }
    std::fs::write(log.file(), lines.repeat(2)).unwrap();
    ingest::scan(&st, "STUDENT_AUDIT", log.file().to_str().unwrap())
        .await
        .unwrap();
    let observed: (i64, i64, i64) = sqlx::query_as(
        "SELECT (SELECT count(*) FROM normalized_events WHERE source='STUDENT_AUDIT'),
                (SELECT count(*) FROM security_alerts), (SELECT count(*) FROM firewall_actions)",
    )
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(observed, (cases.len() as i64, 0, 0));
}

#[sqlx::test(migrations = "./migrations")]
async fn f2_nginx_classification_from_producer_journal(pool: PgPool) {
    use serde_json::Value;
    let temp = TempLog::new();
    let cohort = include_str!("../../release/v1/fixtures/benign-edge.jsonl");
    let rows: Vec<Value> = cohort
        .lines()
        .map(|line| serde_json::from_str(line).unwrap())
        .collect();
    assert_eq!(rows.len(), 4);
    assert!(rows.iter().all(|r| r.get("user_agent").is_none()));
    let mut st = state(pool.clone());
    Arc::make_mut(&mut st.ingestion).collect_all = true;
    std::fs::write(temp.file(), cohort.repeat(2)).unwrap();
    ingest::scan(&st, "NGINX", temp.file().to_str().unwrap())
        .await
        .unwrap();
    let count: i64 = sqlx::query_scalar("SELECT count(*) FROM normalized_events")
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(count, 4);
    let app = router(st);
    let viewer = login(app.clone(), "viewer").await;
    let (status, alerts) = request(
        app.clone(),
        "GET",
        "/api/alerts",
        Some(&viewer),
        Value::Null,
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    let alerts = alerts.as_array().unwrap();
    assert_eq!(alerts.len(), 1);
    let path = format!("/api/alerts/{}", alerts[0]["id"]);
    let (status, detail) = request(app, "GET", &path, Some(&viewer), Value::Null).await;
    assert_eq!(status, StatusCode::OK);
    let investigation = &detail["investigation"];
    assert_eq!(investigation["rule_code"], "SCANNER_UA");
    assert_eq!(detail["alert"]["category"], "Reconnaissance");
    assert_eq!(detail["alert"]["severity"], 3);
    assert_eq!(
        investigation["identity"]["request_id"],
        rows[1]["request_id"]
    );
    assert!(investigation["normalized"]["user_agent"].is_null());
    assert!(investigation["network"]["client_ip"].is_null());
    let actions: i64 = sqlx::query_scalar("SELECT count(*) FROM firewall_actions")
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(actions, 0);
}

#[sqlx::test(migrations = "./migrations")]
async fn final_fix_signed_request_socket_and_revocation(pool: PgPool) {
    use serde_json::{Value, json};
    let rid = "a".repeat(32);
    let sensor = "b".repeat(32);
    let flow = "18446744073709551615";
    let t = TempLog::new();
    let edge = json!({"timestamp":Utc::now(),"event_id":format!("r51-main-{rid}"),"request_id":rid,
        "http_method":"GET","uri_path":"/catalog","status":200,"client_ip":"192.0.2.7",
        "peer_ip":"192.0.2.9","src_port":"65432","dest_ip":"2001:db8::1","dest_port":"443",
        "http_version":"HTTP/1.1","observation_leg":"signed","dispatch":"1234.567","rule_signals":{"SCANNER_UA":true}});
    std::fs::write(t.file(), format!("{edge}\n{edge}\n")).unwrap();
    let mut st = state(pool.clone());
    Arc::make_mut(&mut st.ingestion).collect_all = true;
    ingest::scan(&st, "NGINX", t.file().to_str().unwrap())
        .await
        .unwrap();
    let audit_file = TempLog::new();
    let mut audit = events::CanonicalEvent::new("STUDENT_AUDIT", Utc::now());
    audit.source_instance = "aws-r47".into();
    audit.event_id = "student-event-1".into();
    audit.request_id = Some(rid.clone());
    audit.client_ip = Some("192.0.2.7".parse().unwrap());
    audit.peer_ip = Some("127.0.0.1".parse().unwrap());
    audit.uri_path = Some("/catalog".into());
    audit.http_method = Some("GET".into());
    audit.status_code = Some(200);
    audit.user_agent = Some("private-canary".into());
    std::fs::write(audit_file.file(), format!("{}\n", json!(audit))).unwrap();
    ingest::scan(&st, "STUDENT_AUDIT", audit_file.file().to_str().unwrap())
        .await
        .unwrap();
    let id: i64 = sqlx::query_scalar("SELECT id FROM security_alerts WHERE source='NGINX'")
        .fetch_one(&pool)
        .await
        .unwrap();
    let counts: (i64, i64) = sqlx::query_as(
        "SELECT (SELECT count(*) FROM normalized_events),(SELECT count(*) FROM security_alerts)",
    )
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(counts, (2, 1));
    let corr = json!({"schema_version":"three-source-1","status":"MATCHED","request_id":rid,"late_event":false,"basis":"EDGE_RESPONSE_ID_AND_HTTP_CONSISTENCY","sources":["NGINX","SURICATA","STUDENT_AUDIT"],"sensor_instance":sensor,"flow_id":flow,"tx_id":0,"proof_sha256":"c".repeat(64)});
    sqlx::query(
        "INSERT INTO request_correlations(request_id,observed_at,result) VALUES($1,now(),$2)",
    )
    .bind(&rid)
    .bind(corr)
    .execute(&pool)
    .await
    .unwrap();
    sqlx::query("INSERT INTO suricata_lua_shadow(generation,flow_id,tx_id,request_id,record_hash,proof_present,receipt_present) VALUES($1,$2,0,$3,'fixture',true,true)").bind(&sensor).bind(flow).bind(&rid).execute(&pool).await.unwrap();
    let app = router(st);
    let viewer = login(app.clone(), "viewer").await;
    let path = format!("/api/alerts/{id}");
    let read = || async {
        let (code, d) = request(app.clone(), "GET", &path, Some(&viewer), Value::Null).await;
        assert_eq!(code, StatusCode::OK);
        d
    };
    let (status, matches) = request(
        app.clone(),
        "GET",
        "/api/alerts/search?search=scanner_ua&source=NGINX",
        Some(&viewer),
        Value::Null,
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(matches["total"], 1);
    assert_eq!(matches["items"][0]["rule_code"], "SCANNER_UA");
    let detail = read().await;
    let net = &detail["investigation"]["network"];
    assert_eq!(net["verified_client_ip"], "192.0.2.7");
    assert_eq!(net["network_source_ip"], "192.0.2.9");
    assert_eq!(net["network_destination_ip"], "2001:db8::1");
    assert_eq!(net["source_port"], 65432);
    assert_eq!(net["destination_port"], 443);
    assert_eq!(net["protocol"], "TCP");
    let proof = &detail["linked_request_evidence"];
    assert_eq!(proof["audit"]["peer_ip"], "127.0.0.1");
    assert_eq!(proof["flow_id"], flow);
    assert!(!proof.to_string().contains("private-canary"));
    assert_eq!(proof["sensor_status"], "UNAVAILABLE");
    let mut sensor_state = state(pool.clone());
    let config = Arc::make_mut(&mut sensor_state.ingestion);
    config.collect_all = true;
    config.suricata_origin.generation_host = true;
    let mut eve = json!({"host":format!("ws-generation-{sensor}"),"timestamp":edge["timestamp"],
        "event_type":"http","flow_id":u64::MAX,"tx_id":1,"in_iface":"lo","src_ip":"127.0.0.2",
        "dest_ip":"127.0.0.3","src_port":45123,"dest_port":18080,"proto":"TCP",
        "http":{"http_method":"GET","url":"/catalog","status":200}});
    let sensor_log = TempLog::new();
    std::fs::write(sensor_log.file(), format!("{eve}\n")).unwrap();
    ingest::scan(
        &sensor_state,
        "SURICATA",
        sensor_log.file().to_str().unwrap(),
    )
    .await
    .unwrap();
    assert_eq!(
        read().await["linked_request_evidence"]["sensor_status"],
        "UNAVAILABLE"
    );
    let exact_log = TempLog::new();
    eve["tx_id"] = json!(0);
    std::fs::write(exact_log.file(), format!("{eve}\n")).unwrap();
    ingest::scan(
        &sensor_state,
        "SURICATA",
        exact_log.file().to_str().unwrap(),
    )
    .await
    .unwrap();
    let joined = read().await;
    assert_eq!(
        joined["linked_request_evidence"]["sensor_status"],
        "OBSERVED"
    );
    assert_eq!(
        joined["linked_request_evidence"]["sensor"]["network_source_ip"],
        "127.0.0.2"
    );
    assert_eq!(
        joined["investigation"]["network"]["network_source_ip"],
        "192.0.2.9"
    );

    // A second distinct EVE observation claiming the same transaction must revoke the binding.
    let duplicate_log = TempLog::new();
    eve["src_port"] = json!(45124);
    std::fs::write(duplicate_log.file(), format!("{eve}\n")).unwrap();
    ingest::scan(
        &sensor_state,
        "SURICATA",
        duplicate_log.file().to_str().unwrap(),
    )
    .await
    .unwrap();
    let ambiguous = read().await;
    assert_eq!(
        ambiguous["linked_request_evidence"]["sensor_status"],
        "CONFLICT"
    );
    assert!(ambiguous["linked_request_evidence"]["sensor"].is_null());
    assert!(ambiguous["investigation"]["network"]["verified_client_ip"].is_null());
    sqlx::query(
        "DELETE FROM normalized_events WHERE source='SURICATA' AND canonical->>'src_port'='45124'",
    )
    .execute(&pool)
    .await
    .unwrap();
    for sql in [
        "UPDATE suricata_lua_shadow SET mismatched=true",
        "UPDATE suricata_lua_shadow SET mismatched=false,tx_id=1",
        "UPDATE request_correlations SET result=jsonb_set(result,'{late_event}','true')",
    ] {
        sqlx::query(sql).execute(&pool).await.unwrap();
        if sql.contains("late_event") {
            sqlx::query("UPDATE suricata_lua_shadow SET tx_id=0")
                .execute(&pool)
                .await
                .unwrap();
        }
        let d = read().await;
        assert!(d["linked_request_evidence"].is_null());
        assert!(d["investigation"]["network"]["verified_client_ip"].is_null());
    }
    sqlx::query("UPDATE request_correlations SET result=jsonb_set(result,'{late_event}','false')")
        .execute(&pool)
        .await
        .unwrap();
    sqlx::query("UPDATE normalized_events SET canonical=jsonb_set(canonical,'{client_ip}',to_jsonb('192.0.2.99'::text)) WHERE source='STUDENT_AUDIT'").execute(&pool).await.unwrap();
    let conflict = read().await;
    assert_eq!(conflict["investigation"]["network"]["status"], "CONFLICT");
    assert!(conflict["investigation"]["network"]["verified_client_ip"].is_null());
    audit.event_id = "student-event-2".into();
    let other = TempLog::new();
    std::fs::write(other.file(), format!("{}\n", json!(audit))).unwrap();
    let mut st = state(pool.clone());
    Arc::make_mut(&mut st.ingestion).collect_all = true;
    ingest::scan(&st, "STUDENT_AUDIT", other.file().to_str().unwrap())
        .await
        .unwrap();
    assert!(read().await["linked_request_evidence"].is_null());
}

#[sqlx::test(migrations = "./migrations")]
async fn p04_offline_http_metadata_eve_to_detail(pool: PgPool) {
    use serde_json::Value;
    let log = TempLog::new();
    std::fs::write(log.file(), include_str!("../../release/v1/fixtures/http-metadata-alerts.eve")).unwrap();
    let mut st = state(pool.clone());
    Arc::make_mut(&mut st.ingestion).collect_all = true;
    ingest::scan(&st,"SURICATA",log.file().to_str().unwrap()).await.unwrap();
    let app = router(st);
    let token = login(app.clone(),"viewer").await;
    let rows: Vec<(i64,String,i16)> = sqlx::query_as("SELECT id,rule_code,severity FROM security_alerts ORDER BY rule_code")
        .fetch_all(&pool).await.unwrap();
    assert_eq!(rows.len(),2);
    for ((id,code,severity), (expected,priority)) in rows.into_iter().zip([("SID 1000007",3),("SID 1000018",2)]) {
        assert_eq!((code.as_str(),severity),(expected,priority));
        let (status,d) = request(app.clone(),"GET",&format!("/api/alerts/{id}"),Some(&token),Value::Null).await;
        assert_eq!(status,StatusCode::OK);
        assert_eq!(d["alert"]["rule_code"],code);
        assert_eq!(d["alert"]["severity"],priority);
        assert!(d["investigation"]["network"]["verified_client_ip"].is_null());
    }
}

#[sqlx::test(migrations = "./migrations")]
async fn p04_signed_evidence_is_revoked_for_duplicate_source_and_late_receipts(pool: PgPool) {
    let rid="a".repeat(32);
    let sensor="b".repeat(32);
    let now=Utc::now();
    for source in ["STUDENT_AUDIT","NGINX"] {
        let mut row=application_event(source,&now.to_rfc3339(),Some(&rid));
        row.event_type="http_request".into();
        row.source_instance="aws-r47".into();
        row.role=None;
        if source=="NGINX" {
            row.event_id=format!("r51-main-{rid}");
            row.ai_projection=true;
            row.observation_leg=Some("signed".into());
        }
        insert_application_event(&pool,row).await;
    }
    let result=serde_json::json!({"status":"MATCHED","late_event":false,"basis":"EDGE_RESPONSE_ID_AND_HTTP_CONSISTENCY","sensor_instance":sensor,"flow_id":"9007199254740995","tx_id":4});
    sqlx::query("INSERT INTO request_correlations(request_id,observed_at,result) VALUES($1,$2,$3)").bind(&rid).bind(now).bind(result).execute(&pool).await.unwrap();
    sqlx::query("INSERT INTO suricata_lua_shadow(generation,flow_id,tx_id,request_id,record_hash,proof_present,receipt_present) VALUES($1,'9007199254740995',4,$2,'fixture',true,true)").bind(&sensor).bind(&rid).execute(&pool).await.unwrap();
    let proof=investigation::binding_for(&pool,&rid).await.unwrap().unwrap();
    assert_eq!(proof["status"],"VERIFIED");
    assert_eq!(proof["flow_id"],"9007199254740995");
    assert!(proof["audit"].get("session_hmac").is_none());
    sqlx::query("UPDATE request_correlations SET result=jsonb_set(result,'{late_event}','true')").execute(&pool).await.unwrap();
    assert!(investigation::binding_for(&pool,&rid).await.unwrap().is_none());
    sqlx::query("UPDATE request_correlations SET result=jsonb_set(result,'{late_event}','false')").execute(&pool).await.unwrap();
    let mut duplicate=application_event("STUDENT_AUDIT",&now.to_rfc3339(),Some(&rid));
    duplicate.source_instance="aws-r47".into();
    insert_application_event(&pool,duplicate).await;
    assert!(investigation::binding_for(&pool,&rid).await.unwrap().is_none());
}

#[sqlx::test(migrations = "./migrations")]
async fn post_tls_alert_projects_only_the_exact_sensor_transaction(pool: PgPool) {
    let metadata = TempLog::new();
    let eve = TempLog::new();
    let mut st = state(pool.clone());
    let intake = Arc::make_mut(&mut st.ingestion);
    intake.collect_all = true;
    intake.suricata_origin.generation_host = true;
    intake.suricata_origin.post_proxy = true;
    let timestamp = Utc::now();
    let mut http = serde_json::json!({
        "timestamp":timestamp,"host":"ws-generation-0123456789abcdef0123456789abcdef",
        "producer":"ws-post-tls-http-v1","event_type":"http","app_proto":"http",
        "observation_leg":"DIRECT","in_iface":"lo","proto":"TCP","tx_id":0,
        "flow_id":18446744073709551614u64,"src_ip":"127.77.0.1","src_port":32104,
        "dest_ip":"127.0.0.1","dest_port":18081,
        "http":{"http_method":"GET","status":401,"query_present":true,
            "request_media_type":"OTHER_OR_ABSENT","response_media_type":"JSON",
            "request_id":"abcdef0123456789abcdef0123456789","url":"/private?token=CANARY_PRIVATE"}
    });
    let mut event = http.clone();
    let obj = event.as_object_mut().unwrap();
    for field in ["producer", "observation_leg", "http"] {
        obj.remove(field);
    }
    event["event_type"] = "alert".into();
    event["alert"] = serde_json::json!({"signature_id":1000021,"severity":2,"rev":1});
    std::fs::write(eve.file(), format!("{event}\n")).unwrap();
    let mut old = http.clone();
    old["host"] = "ws-generation-1123456789abcdef0123456789abcdef".into();
    old["http"]["status"] = 200.into();
    old["http"]["request_id"] = "0123456789abcdef0123456789abcdef".into();
    std::fs::write(metadata.file(), format!("{http}\n{old}\n")).unwrap();
    for _ in 0..2 {
        ingest::scan(&st, "SURICATA", eve.file().to_str().unwrap()).await.unwrap();
        ingest::scan(&st, "SURICATA_HTTP", metadata.file().to_str().unwrap()).await.unwrap();
    }
    let alert_id: i64 = sqlx::query_scalar("SELECT id FROM security_alerts").fetch_one(&pool).await.unwrap();
    let app = router(st.clone());
    let token = login(app.clone(), "viewer").await;
    let endpoint = format!("/api/alerts/{alert_id}");
    let (status, _) = request(app.clone(), "GET", &endpoint, None, serde_json::Value::Null).await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let (status, data) = request(app.clone(), "GET", &endpoint, Some(&token), serde_json::Value::Null).await;
    assert_eq!(status, StatusCode::OK);
    let local = &data["sensor_http_observation"];
    assert_eq!(local["status"],"OBSERVED");
    assert_eq!(local["cross_source_status"],"OUTSIDE_OBSERVATION_SCOPE");
    assert_eq!(local["status_code"],401);
    assert_eq!(local["flow_id"], "18446744073709551614");
    assert_eq!(local["transaction_id_text"],"0");
    assert_eq!(local["sensor_http"]["query_present"],true);
    assert_eq!(local["sensor_http"]["response_media_type"],"JSON");
    assert_eq!(data["investigation"]["normalized"]["sensor_rule_revision"],1);
    assert_eq!(data["investigation"]["network"]["status"],"UNVERIFIED");
    assert!(data["investigation"]["network"]["verified_client_ip"].is_null());
    assert!(data["linked_request_evidence"].is_null());
    assert!(data["request_analysis"].is_null());
    assert!(!data.to_string().contains("CANARY_PRIVATE"));
    assert!(!data.to_string().contains("abcdef0123456789abcdef0123456789"));

    assert_eq!(data["direct_request_evidence"]["reason"], "DIRECT_WITNESS_NOT_RETAINED");
    let (_, historical) = request(app.clone(), "GET", "/api/alerts", Some(&token), serde_json::Value::Null).await;
    assert_eq!(historical[0]["direct_attribution"]["reason"], "DIRECT_WITNESS_NOT_RETAINED");
    assert!(historical[0]["direct_attribution"]["client_ip"].is_null());
    let rid = http["http"]["request_id"].as_str().unwrap().to_owned();
    let digest = "b".repeat(64);
    let sensor = sqlx::query_scalar::<_, i64>(
        "SELECT id FROM normalized_events WHERE source='SURICATA' AND request_id=$1",
    ).bind(&rid).fetch_one(&pool).await.unwrap();
    sqlx::query("UPDATE normalized_events SET canonical=canonical || jsonb_build_object('direct_witness_digest',$1::text) WHERE id=$2")
        .bind(&digest).bind(sensor).execute(&pool).await.unwrap();
    let (_, missing_edge) = request(app.clone(), "GET", &endpoint, Some(&token), serde_json::Value::Null).await;
    assert_eq!(missing_edge["direct_request_evidence"]["reason"], "DIRECT_EDGE_MISSING");
    let edge_file = TempLog::new();
    let edge = serde_json::json!({
        "timestamp":timestamp,"event_id":format!("r51-main-{rid}"),"request_id":rid,
        "http_method":"GET","uri_path":"/api/students","status":401,
        "client_ip":"192.0.2.8","peer_ip":"192.0.2.8","src_port":43830,
        "dest_ip":"192.0.2.10","dest_port":443,"observation_leg":"direct",
        "direct_witness_digest":digest
    });
    std::fs::write(edge_file.file(), format!("{edge}\n{edge}\n")).unwrap();
    ingest::scan(&st, "NGINX", edge_file.file().to_str().unwrap()).await.unwrap();
    let (_, missing_audit) = request(app.clone(), "GET", &endpoint, Some(&token), serde_json::Value::Null).await;
    assert_eq!(missing_audit["direct_request_evidence"]["reason"], "DIRECT_AUDIT_MISSING");
    let audit_file = TempLog::new();
    let mut audit = events::CanonicalEvent::new("STUDENT_AUDIT", timestamp);
    audit.source_instance = "aws-r47".into();
    audit.event_id = "direct-audit".into();
    audit.request_id = Some(rid.clone());
    audit.client_ip = Some("192.0.2.8".parse().unwrap());
    audit.peer_ip = Some("127.0.0.1".parse().unwrap());
    audit.uri_path = Some("/api/students".into());
    audit.http_method = Some("GET".into());
    audit.status_code = Some(401);
    audit.user_agent = Some("CANARY_PRIVATE".into());
    std::fs::write(audit_file.file(), format!("{}\n", serde_json::json!(audit))).unwrap();
    ingest::scan(&st, "STUDENT_AUDIT", audit_file.file().to_str().unwrap()).await.unwrap();
    sqlx::query("INSERT INTO hybrid_incidents (request_id,evidence_fingerprint,policy_version,observed_at,decision) VALUES ($1,'test','test',now(),jsonb_build_object('policy_action','ALERT','policy_reason',jsonb_build_array('TEST'),'rule_risk_component',0.4,'private','CANARY_PRIVATE'))")
        .bind(&rid).execute(&pool).await.unwrap();
    let (_, verified) = request(app.clone(), "GET", &endpoint, Some(&token), serde_json::Value::Null).await;
    let proof = &verified["direct_request_evidence"];
    assert_eq!(proof["status"], "VERIFIED", "{proof}");
    assert_eq!(proof["tx_id"], "0");
    assert_eq!(proof["flow_id"], "18446744073709551614");
    assert_eq!(proof["client_ip"], "192.0.2.8");
    assert_eq!(proof["hybrid"]["policy_action"], "ALERT");
    assert_eq!(proof["prevention_eligible"], false);
    assert_eq!(proof["ai_status"], "OUTSIDE_SIGNED_SCOPE");
    assert!(verified["investigation"]["network"]["verified_client_ip"].is_null());
    assert!(verified["linked_request_evidence"].is_null());
    assert!(verified["request_analysis"].is_null());
    assert!(!verified.to_string().contains(&digest));
    assert!(!verified.to_string().contains("CANARY_PRIVATE"));
    let from = (timestamp - chrono::TimeDelta::hours(1)).format("%Y-%m-%dT%H:%M:%SZ");
    let to = (timestamp + chrono::TimeDelta::hours(1)).format("%Y-%m-%dT%H:%M:%SZ");
    let time = format!("from={from}&to={to}");
    let (_, list) = request(app.clone(), "GET", "/api/alerts", Some(&token), serde_json::Value::Null).await;
    assert_eq!(list[0]["direct_attribution"]["client_ip"], proof["client_ip"]);
    assert_eq!(list[0]["direct_attribution"]["scope"], "INVESTIGATION_ONLY");
    assert_eq!(list[0]["direct_attribution"]["prevention_eligible"], false);
    assert_ne!(list[0]["client_ip_verified"], true);
    assert!(!list.to_string().contains(&digest));
    assert!(!list.to_string().contains(&rid));
    assert!(!list.to_string().contains("CANARY_PRIVATE"));
    let mut pinned = String::new();
    for filters in ["client_ip=192.0.2.8", "search=192.0.2.8", "same_ip=192.0.2.8"] {
        let alerts = format!("/api/alerts/search?{time}&source=SURICATA&facets=true&{filters}");
        let logs = format!("/api/logs?{time}&source=SURICATA&{filters}");
        let (code, hits) = request(app.clone(), "GET", &alerts, Some(&token), serde_json::Value::Null).await;
        assert_eq!(code, StatusCode::OK, "{hits}");
        assert_eq!(hits["items"][0]["id"], alert_id, "{hits}");
        assert_eq!(hits["source_counts"]["SURICATA"], 1);
        assert_eq!(hits["total"], 1);
        if pinned.is_empty() {
            pinned = hits["snapshot"].as_str().unwrap().replace('+', "%2B");
        }
        let (code, hits) = request(app.clone(), "GET", &logs, Some(&token), serde_json::Value::Null).await;
        assert_eq!(code, StatusCode::OK, "{hits}");
        assert_eq!(hits["total"], 2, "{hits}");
        assert_eq!(hits["source_counts"]["SURICATA"], 2);
        assert!(hits["items"].as_array().unwrap().iter().all(|row|
            row["data"]["direct_attribution"]["client_ip"] == proof["client_ip"]
            && row["data"]["direct_attribution"]["prevention_eligible"] == false
        ));
        for row in hits["items"].as_array().unwrap() {
            let route = format!("/api/application-audit/{}", row["ref"].as_str().unwrap());
            let (_, detail) = request(app.clone(), "GET", &route, Some(&token), serde_json::Value::Null).await;
            assert_eq!(detail["direct_attribution"]["client_ip"], proof["client_ip"]);
        }
        assert!(!hits.to_string().contains(&digest));
        assert!(!hits.to_string().contains(&rid));
    }
    let loopback = format!("/api/alerts/search?{time}&source=SURICATA&client_ip=127.77.0.1");
    let (_, internal) = request(app.clone(), "GET", &loopback, Some(&token), serde_json::Value::Null).await;
    assert_eq!(internal["total"], 0);
    let omit = format!("/api/alerts/search?{time}&source=SURICATA&same_ip=192.0.2.8&omit=SURICATA:{alert_id}");
    let (_, excluded) = request(app.clone(), "GET", &omit, Some(&token), serde_json::Value::Null).await;
    assert_eq!(excluded["total"], 0);
    let (status, _) = request(app.clone(), "GET", "/api/logs", None, serde_json::Value::Null).await;
    assert_eq!(status, StatusCode::UNAUTHORIZED);
    let effects: i64 = sqlx::query_scalar("SELECT (SELECT count(*) FROM firewall_actions) + (SELECT count(*) FROM hybrid_proposals)")
        .fetch_one(&pool).await.unwrap();
    assert_eq!(effects, 0);

    for (field, invalid, original, reason) in [
        ("direct_witness_digest", "c".repeat(64), digest, "DIRECT_PROVENANCE_MISMATCH"),
        ("client_ip", "192.0.2.9".into(), "192.0.2.8".into(), "DIRECT_HTTP_OR_CLIENT_MISMATCH"),
    ] {
        for (value, expected) in [(invalid, reason), (original, "VERIFIED")] {
            sqlx::query("UPDATE normalized_events SET canonical=canonical || jsonb_build_object($1::text,$2::text) WHERE source='NGINX' AND request_id=$3")
                .bind(field).bind(value).bind(&rid).execute(&pool).await.unwrap();
            let (_, d) = request(app.clone(), "GET", &endpoint, Some(&token), serde_json::Value::Null).await;
            let proof = &d["direct_request_evidence"];
            assert!(proof["status"] == expected || proof["reason"] == expected, "{proof}");
        }
    }

    let mut duplicate = audit.clone();
    duplicate.event_id = "duplicate-student-request".into();
    std::fs::write(audit_file.file(), format!("{}\n", serde_json::json!(duplicate))).unwrap();
    ingest::scan(&st, "STUDENT_AUDIT", audit_file.file().to_str().unwrap()).await.unwrap();
    let (_, ambiguous) = request(app.clone(), "GET", &endpoint, Some(&token), serde_json::Value::Null).await;
    assert_eq!(ambiguous["direct_request_evidence"]["reason"], "DIRECT_NON_UNIQUE_SOURCE");
    let (_, list) = request(app.clone(), "GET", "/api/alerts", Some(&token), serde_json::Value::Null).await;
    assert_eq!(list[0]["direct_attribution"]["status"], "CONFLICT");
    assert!(list[0]["direct_attribution"]["client_ip"].is_null());
    for endpoint in ["/api/alerts/search", "/api/monitoring/logs"] {
        let route = format!("{endpoint}?{time}&source=SURICATA&client_ip=192.0.2.8&snapshot={pinned}");
        let (_, revoked) = request(app.clone(), "GET", &route, Some(&token), serde_json::Value::Null).await;
        assert_eq!(revoked["total"], 0, "{revoked}");
    }

    // Replay is idempotent, but conflicting observations for the exact identity fail closed.
    http["http"]["status"] = 200.into();
    use std::io::Write;
    writeln!(std::fs::OpenOptions::new().append(true).open(metadata.file()).unwrap(), "{http}").unwrap();
    ingest::scan(&st, "SURICATA_HTTP", metadata.file().to_str().unwrap()).await.unwrap();
    let (_, conflict) = request(app, "GET", &endpoint, Some(&token), serde_json::Value::Null).await;
    assert_eq!(conflict["sensor_http_observation"]["status"], "CONFLICT");
    assert!(conflict["investigation"]["network"]["verified_client_ip"].is_null());
}

/// Input is a temporary file of real alert rows from the offline sensor regression.
#[sqlx::test(migrations = "./migrations")]
#[ignore = "requires WS_OFFLINE_ENGINE_EVE from the isolated engine batch"]
async fn offline_engine_batch_to_viewer(pool: PgPool) {
    let raw = std::fs::read(std::env::var("WS_OFFLINE_ENGINE_EVE").expect("offline EVE path")).unwrap();
    let expected: BTreeMap<String, i16> = suricata_rule_catalog(&PolicyEngine::new(false, vec![], false))
        .iter().map(|r| (format!("SID {}", r.sid), r.severity as i16)).collect();
    let messages: Vec<serde_json::Value> = raw.split(|b| *b == b'\n').filter(|l| !l.is_empty())
        .map(|l| serde_json::from_slice(l).unwrap()).collect();
    assert_eq!(messages.len(), expected.len());
    let log = TempLog::new();
    std::fs::write(log.file(), raw).unwrap();
    let mut st = state(pool.clone());
    Arc::make_mut(&mut st.ingestion).collect_all = true;
    for _ in 0..2 {
        ingest::scan(&st, "SURICATA", log.file().to_str().unwrap()).await.unwrap();
    }
    let rows: Vec<(i64, String, i16)> = sqlx::query_as(
        "SELECT id,rule_code,severity FROM security_alerts WHERE source='SURICATA' ORDER BY rule_code"
    ).fetch_all(&pool).await.unwrap();
    let actual: BTreeMap<_,_> = rows.iter().map(|(_,code,sev)| (code.clone(),*sev)).collect();
    assert_eq!(actual, expected);
    assert_eq!(rows.len(), expected.len());
    let normalized: i64 = sqlx::query_scalar("SELECT count(*) FROM normalized_events WHERE source='SURICATA' AND event_type='alert'")
        .fetch_one(&pool).await.unwrap();
    assert_eq!(normalized as usize, messages.len());
    let app = router(st);
    let token = login(app.clone(), "viewer").await;
    for (id, code, priority) in rows {
        let (status, d) = request(app.clone(), "GET", &format!("/api/alerts/{id}"), Some(&token), serde_json::Value::Null).await;
        assert_eq!(status, StatusCode::OK);
        assert_eq!(d["alert"]["rule_code"],code);
        assert_eq!(d["alert"]["severity"],priority);
        assert!(d["investigation"]["network"]["verified_client_ip"].is_null());
    }
}

#[sqlx::test(migrations = "./migrations")]
#[ignore = "requires WS_POST_TLS_HTTP from test_post_tls.py"]
async fn post_tls_harness_metadata_survives_replay(pool: PgPool) {
    let raw = std::fs::read(std::env::var("WS_POST_TLS_HTTP").unwrap()).unwrap();
    let logs = TempLog::new();
    std::fs::write(logs.file(), raw).unwrap();
    let mut st = state(pool.clone());
    let ingestion = Arc::make_mut(&mut st.ingestion);
    ingestion.collect_all = true;
    ingestion.suricata_origin.generation_host = true;
    ingestion.suricata_origin.post_proxy = true;
    for _ in 0..2 {
        ingest::scan(&st, "SURICATA_HTTP", logs.file().to_str().unwrap()).await.unwrap();
    }
    let rows: Vec<(String, i64)> = sqlx::query_as(
        "SELECT canonical->>'observation_leg' AS leg, count(*) FROM normalized_events
         WHERE source='SURICATA' AND event_type='http_request' AND status_code=200
         AND client_ip IS NULL AND canonical->>'user_agent' IS NULL
         GROUP BY leg ORDER BY leg"
    ).fetch_all(&pool).await.unwrap();
    assert_eq!(rows, vec![("direct".into(),4), ("signed".into(),2)]);
    let alerts: i64 = sqlx::query_scalar("SELECT count(*) FROM security_alerts")
        .fetch_one(&pool).await.unwrap();
    assert_eq!(alerts, 0);
    let app = router(st);
    let endpoint = "/api/rules";
    let (status, _) = request(app.clone(), "GET", endpoint, None, serde_json::Value::Null).await;
    assert_eq!(status,StatusCode::UNAUTHORIZED);
    let token = login(app.clone(), "viewer").await;
    let (status, data) = request(app, "GET", endpoint, Some(&token), serde_json::Value::Null).await;
    assert_eq!(status, StatusCode::OK);
    assert!(!data.to_string().contains("PRIVATE_"));
}

#[sqlx::test(migrations = "./migrations")]
async fn missing_receipt_projection_preserves_terminal_reason(pool: PgPool) {
    let rid="a".repeat(32);
    let generation="b".repeat(32);
    for (id,stage,reason) in [("r","RECEIVED","SIGNED_EDGE"),("m","MISSING","MISSING_LUA")] {
        sqlx::query("INSERT INTO pipeline_journal(event_id,kind,request_id,stage,reason,cohort_at,observed_at) VALUES($1,'request',$2,$3,$4,now(),now())")
            .bind(id).bind(&rid).bind(stage).bind(reason).execute(&pool).await.unwrap();
    }
    let read = || async {
        sqlx::query_scalar::<_,serde_json::Value>(include_str!("pipeline_window.sql"))
            .bind(Utc::now()-chrono::Duration::hours(1)).bind(Utc::now()).bind(Utc::now()).fetch_one(&pool).await.unwrap()
    };
    assert_eq!(read().await["missing_lua_evidence"]["NO_RETAINED_LUA_RECORD"],1);
    sqlx::query("INSERT INTO suricata_lua_shadow(generation,flow_id,tx_id,request_id,record_hash,proof_present,receipt_present) VALUES($1,'19',0,$2,'digest',true,false)")
        .bind(&generation).bind(&rid).execute(&pool).await.unwrap();
    assert_eq!(read().await["missing_lua_evidence"]["MISSING_RESPONSE_RECEIPT_HTTP_UNVERIFIED"],1);
    sqlx::query("INSERT INTO normalized_events(event_key,schema_version,source,source_instance,source_event_id,occurred_at,observed_at,event_type,canonical) VALUES('native','1.0','SURICATA',$1,'native',now(),now(),'http_request',$2)")
        .bind(format!("suricata-{generation}")).bind(serde_json::json!({"schema_version":"1.0","flow_id":"19","suricata_origin":{"tx_id":0}})).execute(&pool).await.unwrap();
    let value=read().await;
    assert_eq!(value["missing_lua_evidence"]["HTTP_OBSERVED_RESPONSE_RECEIPT_MISSING"],1);
    assert_eq!(value["reasons"]["MISSING_LUA"],1);
    assert_eq!(value["dispositions"]["MISSING"],1);
    sqlx::query("UPDATE suricata_lua_shadow SET mismatched=true").execute(&pool).await.unwrap();
    assert_eq!(read().await["missing_lua_evidence"]["AMBIGUOUS_EVIDENCE"],1);
}

#[sqlx::test(migrations = "./migrations")]
#[ignore = "Requires the isolated native R37 fixture from scripts/v1/p09a_pipeline_fixture.py"]
async fn p09a_native_restarted_pipeline_and_funnel(pool: PgPool) {
    use serde_json::{Value, json};

    let root = PathBuf::from(std::env::var_os("P09A_PRIVATE_FIXTURE").expect("Native fixture required"));
    let mut state = state(pool.clone());
    Arc::make_mut(&mut state.ingestion).collect_all = true;
    for (source, path) in [
        ("NGINX", root.join("edge.jsonl")),
        ("HTTPS_RESEARCH", root.join("ai.jsonl")),
        ("THREE_SOURCE", root.join("proof/correlation.jsonl")),
    ] {
        let path = path.to_str().unwrap();
        for _ in 0..2 {
            ingest::scan(&state, source, path).await.unwrap();
        }
    }
    let app = router(state);
    assert_eq!(
        request(app.clone(), "GET", "/api/ai/funnel", None, Value::Null)
            .await
            .0,
        StatusCode::UNAUTHORIZED
    );
    let viewer = login(app.clone(), "viewer").await;
    let (status, result) = request(
        app.clone(),
        "GET",
        "/api/ai/funnel",
        Some(&viewer),
        Value::Null,
    )
    .await;
    assert_eq!(status, StatusCode::OK);
    for (key, count) in [
        ("total_requests", 304),
        ("edge_events", 304),
        ("eligible", 301),
        ("input_received", 301),
        ("outside_scope_direct", 1),
        ("outside_scope_non_api", 1),
        ("unknown_scope", 1),
        ("persisted", 301),
        ("scored", 300),
        ("abstain", 1),
        ("error", 0),
        ("late", 0),
        ("missing", 0),
        ("conflict", 0),
        ("pending", 0),
    ] {
        assert_eq!(result[key], count, "{key}");
    }
    assert_eq!(
        result["reasons"],
        json!([{
            "outcome":"ABSTAIN", "reason":"UNVALIDATED_DECODED_UNICODE", "requests":1
        }])
    );
    let signed_matches: Vec<(String,i64)> = sqlx::query_as(
        "SELECT request_id,(result->>'tx_id')::bigint FROM request_correlations WHERE result->>'status'='MATCHED' ORDER BY request_id"
    ).fetch_all(&pool).await.unwrap();
    assert_eq!(
        signed_matches,
        (0..8)
            .map(|i| (format!("{:032x}", i + 1), i))
            .collect::<Vec<_>>()
    );
    for table in ["model_receipts", "model_inputs"] {
        let n: i64 = sqlx::query_scalar(&format!("SELECT count(*) FROM {table}"))
            .fetch_one(&pool)
            .await
            .unwrap();
        assert_eq!(n, 301, "{table}");
    }
    let unexpected: i64 = sqlx::query_scalar(
        "SELECT count(*) FROM model_receipts WHERE observation ?| ARRAY['target','features','query_string']
         OR observation::text LIKE '%p09a-private-%' OR conflicted"
    ).fetch_one(&pool).await.unwrap();
    assert_eq!(unexpected, 0);
    let secret: i64 = sqlx::query_scalar(
        "SELECT count(*) FROM normalized_events WHERE canonical::text LIKE '%p09a-private-%'",
    )
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(secret, 0);
    let actions: i64 = sqlx::query_scalar("SELECT count(*) FROM firewall_actions")
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(actions, 0);

    // One current unresolved request, one mature unresolved request, and a
    // conflicting leg for an already observed request must stay distinct.
    for (id, leg, old) in [
        (400, "signed", false),
        (401, "signed", true),
        (1, "direct", true),
    ] {
        sqlx::query("INSERT INTO normalized_events(event_key,schema_version,source,source_instance,source_event_id,occurred_at,observed_at,request_id,event_type,canonical)
                      VALUES($1,'1.0','NGINX','fixture',$1,now(),now()-CASE WHEN $2 THEN interval '5 seconds' ELSE interval '0 seconds' END,$3,'http',$4)")
            .bind(format!("p09a-case-{id}")).bind(old).bind(format!("{id:032x}"))
            .bind(json!({"ai_projection":leg=="signed","observation_leg":leg}))
            .execute(&pool).await.unwrap();
    }
    let (status, amended) = request(app, "GET", "/api/ai/funnel", Some(&viewer), Value::Null).await;
    assert_eq!(status, StatusCode::OK);
    for (key, count) in [
        ("total_requests", 306),
        ("edge_events", 307),
        ("scope_conflict", 1),
        ("pending", 1),
        ("missing", 1),
        ("scored", 299),
    ] {
        assert_eq!(amended[key], count, "{key}");
    }
}

#[cfg(feature = "ai-v4")]
#[sqlx::test(migrations = "./migrations")]
async fn v4_reports_both_legs_as_advisory_and_rejects_old_schema(pool: PgPool) {
    use serde_json::{Value, json};
    let slot: Value = serde_json::from_str(include_str!(
        "../../ai-training/contracts/https-model-vnext-v4/release-lock.json"
    )).unwrap();
    let t = Utc::now() - chrono::Duration::seconds(1);
    let ns = t.timestamp_nanos_opt().unwrap();
    let mut rows = Vec::new();
    let edges = TempLog::new();
    let mut edge_lines = String::new();
    for (i, leg) in [(1,"signed"), (2,"direct"), (3,"edge_non_api"), (4,"direct")] {
        let rid = format!("{i:032x}");
        let result = json!({
            "request_id":rid,"version":slot["version"],"model_sha256":slot["sha256"],
            "schema":slot["abi"],"dispatch_ns":ns,"receipt_ns":ns+1,"available_ns":ns+2,
            "cutoff_ns":ns+1_000_000_000,"guard_ns":1_000_000,"status":"SCORED",
            "score":0.99,"threshold":slot["threshold"],"enforcement":false
        });
        rows.push(json!({"kind":"input-receipt-1","request_id":rid,"version":slot["version"],
            "model_sha256":slot["sha256"],"receipt_ns":ns+1}));
        rows.push(result);
        let at = if i == 4 { t - chrono::Duration::minutes(10) } else { t };
        edge_lines.push_str(&format!("{}\n",json!({"timestamp":at,"request_id":rid,
            "event_id":format!("r51-main-{rid}"),"uri_path":"/api/classes","http_method":"GET",
            "client_ip":"192.0.2.22","observation_leg":leg,"dispatch":"1000000000.001","status":200})));
    }
    let wrong = rows[1].as_object().unwrap().clone();
    let mut wrong = Value::Object(wrong);
    wrong["schema"] = json!("idps-uri100-raw-ascii-r26-v1");
    rows.push(wrong);
    let log = TempLog::new();
    std::fs::write(log.file(), rows.into_iter().map(|r|format!("{r}\n")).collect::<String>()).unwrap();
    std::fs::write(edges.file(),edge_lines).unwrap();
    let mut st=state(pool.clone());
    let conf = Arc::make_mut(&mut st.ingestion);
    conf.collect_all = true;
    conf.ai_v4_since = Some(t - chrono::Duration::seconds(2));
    ingest::process_file(&st,"NGINX",&edges.file()).await.unwrap();
    ingest::process_file(&st,"HTTPS_RESEARCH",&log.file()).await.unwrap();
    let app=router(st.clone());
    let viewer=login(app.clone(),"viewer").await;
    let (status, funnel)=request(app.clone(),"GET","/api/ai/funnel",Some(&viewer),Value::Null).await;
    assert_eq!(status,StatusCode::OK);
    assert_eq!(funnel["eligible"],2);
    assert_eq!(funnel["total_requests"],3);
    assert_eq!(funnel["scored"],2);
    assert_eq!(funnel["scope_conflict"],0);
    let (status, logs) = request(app.clone(),"GET","/api/monitoring/logs?source=AI",Some(&viewer),Value::Null).await;
    assert_eq!(status,StatusCode::OK);
    let rows = logs["items"].as_array().unwrap();
    assert!(!rows.is_empty());
    for row in rows {
        let key = row["ref"].as_str().unwrap();
        let id = u128::from_str_radix(key, 16).unwrap();
        assert_eq!(row["data"]["id_text"], id.to_string());
        assert_eq!(row["data"]["display_id"], format!("{:05}", id % 100_000));
    }
    let (status, alerts)=request(app.clone(),"GET","/api/alerts/search?source=AI",Some(&viewer),Value::Null).await;
    assert_eq!(status,StatusCode::OK);
    assert_eq!(alerts["total"],2);
    let rows = alerts["items"].as_array().unwrap();
    let direct = rows.iter().find(|row| row["ai_context"]["leg"] == "DIRECT").unwrap();
    let historic_id = direct["id"].as_i64().unwrap();
    assert_eq!(direct["ai_context"]["client_ip"], "192.0.2.22");
    assert_eq!(direct["ai_context"]["http_method"], "GET");
    assert_eq!(direct["ai_context"]["uri_path"], "/api/classes");
    assert_eq!(direct["ai_context"]["score"], 0.99);
    assert_eq!(direct["ai_context"]["threshold"], slot["threshold"]);
    assert_eq!(direct["ai_context"]["attribution"], "OBSERVED");
    assert_eq!(direct["ai_context"]["prevention_eligible"], false);
    assert!(direct["src_ip"].is_null() && direct["client_ip"].is_null());
    for url in ["/api/alerts/search", "/api/alerts/search?search=192.0.2.22"] {
        let (status, mixed) = request(app.clone(), "GET", url, Some(&viewer), Value::Null).await;
        assert_eq!(status, StatusCode::OK);
        let row = mixed["items"].as_array().unwrap().iter()
            .find(|row| row["id"] == historic_id).unwrap();
        assert_eq!(row["ai_context"], direct["ai_context"]);
        assert!(row["src_ip"].is_null() && row["client_ip"].is_null());
    }
    Arc::make_mut(&mut st.ingestion).ai_v4_since = Some(t + chrono::Duration::seconds(60));
    let old = router(st);
    let old_viewer = login(old.clone(), "viewer").await;
    let path = format!("/api/alerts/{historic_id}");
    let (_, detail) = request(old.clone(), "GET", &path, Some(&old_viewer), Value::Null).await;
    assert_eq!(detail["alert"]["ai_context"], direct["ai_context"]);
    assert_ne!(detail["investigation"]["network"]["status"], "VERIFIED");
    let now = Utc::now();
    let related_path = format!("/api/alerts/search?source=AI&same_ip=192.0.2.22&from={}&to={}&omit=AI:{historic_id}",
        (now-chrono::Duration::minutes(1)).format("%Y-%m-%dT%H:%M:%SZ"),
        (now+chrono::Duration::seconds(1)).format("%Y-%m-%dT%H:%M:%SZ"));
    let (_, related) = request(old.clone(), "GET", &related_path, Some(&old_viewer), Value::Null).await;
    assert_eq!(related["total"], 1);
    sqlx::query("UPDATE model_receipts SET conflicted=true WHERE request_id=$1")
        .bind(direct["ai_context"]["request_id"].as_str().unwrap()).execute(&pool).await.unwrap();
    let (_, unsafe_detail) = request(old, "GET", &path, Some(&old_viewer), Value::Null).await;
    assert!(unsafe_detail["alert"]["ai_context"].is_null());

    let (errors,actions):(i64,i64)=sqlx::query_as("SELECT (SELECT count(*) FROM ingestion_errors),(SELECT count(*) FROM firewall_actions)")
        .fetch_one(&pool).await.unwrap();
    assert_eq!((errors,actions),(1,0));
}

#[sqlx::test(migrations = "./migrations")]
async fn current_signed_ai_advisory_alerts_are_visible_idempotent_and_never_rules(pool: PgPool) {
    use serde_json::{Value, json};

    let slots: Value = serde_json::from_str(include_str!(
        "../../ai-training/contracts/quality-freeze-r37/slots.json"
    )).unwrap();
    let candidate = &slots["slots"]["candidate"];
    let threshold = candidate["threshold"].as_f64().unwrap();
    let immediately_above = f64::from_bits(threshold.to_bits() + 1);
    let timestamp = Utc::now() - chrono::Duration::seconds(2);
    let dispatch = timestamp.timestamp_nanos_opt().unwrap();
    let id = |n: u64| format!("{n:032x}");
    let edge = |n, leg: &str| json!({
        "timestamp":timestamp,"request_id":id(n),"event_id":format!("r51-main-{}", id(n)),
        "http_method":"GET","uri_path":"/api/students","status":200,"observation_leg":leg,"client_ip":"192.0.2.22",
        "dispatch":if n == 6 { "invalid" } else { "1000000000.000" },
    });
    let marker = |n, slot: &Value| json!({
        "kind":"input-receipt-1","request_id":id(n),"version":slot["version"],
        "model_sha256":slot["sha256"],"receipt_ns":dispatch+1,
    });
    let receipt = |n, slot: &Value, status: &str, score: Value| json!({
        "request_id":id(n),"version":slot["version"],"model_sha256":slot["sha256"],
        "schema":slots["abi"],"dispatch_ns":dispatch,"receipt_ns":dispatch+1,
        "available_ns":dispatch+2,"cutoff_ns":dispatch+1_000_000_000i64,"guard_ns":1_000_000,
        "status":status,"score":score,"threshold":slot["threshold"],"enforcement":false,
    });
    let write = |rows: Vec<Value>| {
        let log = TempLog::new();
        let text = rows.into_iter().map(|row| format!("{row}\n")).collect::<String>();
        std::fs::write(log.file(), text).unwrap();
        log
    };
    let mut st = state(pool.clone());
    Arc::make_mut(&mut st.ingestion).collect_all = true;
    let first_edges = write(vec![
        edge(1, "signed"), edge(2, "signed"), edge(4, "direct"), edge(5, "signed"),
        edge(6, "signed"), edge(7, "signed"), edge(8, "signed"), edge(9, "edge_non_api"),
        edge(10, "signed"), edge(11, "signed"),
    ]);
    ingest::process_file(&st, "NGINX", &first_edges.file()).await.unwrap();
    let mut journal = Vec::new();
    for n in 1..=11 {
        let slot = if n == 7 { &slots["slots"]["rollback"] } else { candidate };
        if n != 5 {
            journal.push(marker(n, slot));
        }
        let (status, score) = match n {
            1 => ("SCORED", json!(immediately_above)),
            2 => ("SCORED", candidate["threshold"].clone()),
            10 => ("ABSTAIN", Value::Null),
            11 => ("SCORED", json!(0.20)),
            _ => ("SCORED", json!(0.90)),
        };
        journal.push(receipt(n, slot, status, score));
    }
    for _ in 0..2 {
        // Distinct files simulate a durable journal replay after rotation.
        let log = write(journal.clone());
        ingest::process_file(&st, "HTTPS_RESEARCH", &log.file()).await.unwrap();
    }
    let late_edge = write(vec![edge(3, "signed")]);
    ingest::process_file(&st, "NGINX", &late_edge.file()).await.unwrap();
    let alerts = sqlx::query_as::<_, (i64, String)>(
        "SELECT a.id,l.request_id FROM security_alerts a JOIN detector_alert_links l ON a.id=l.alert_id
         WHERE a.source='AI' AND a.action='ALERT' ORDER BY l.request_id",
    ).fetch_all(&pool).await.unwrap();
    assert_eq!(alerts.iter().map(|(_, rid)| rid.clone()).collect::<Vec<_>>(), [id(1), id(3), id(8)]);
    let app = router(st.clone());
    let path = "/api/alerts/search?source=AI&facets=true";
    assert_eq!(request(app.clone(), "GET", path, None, Value::Null).await.0, StatusCode::UNAUTHORIZED);
    let viewer = login(app.clone(), "viewer").await;
    let (status, listed) = request(app.clone(), "GET", path, Some(&viewer), Value::Null).await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(listed["total"], 3);
    assert_eq!(listed["source_counts"]["AI"], 3);
    let detail_path = format!("/api/alerts/{}", alerts[0].0);
    let (status, detail) = request(app.clone(), "GET", &detail_path, Some(&viewer), Value::Null).await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(detail["link"]["request_id"], id(1));
    assert_eq!(detail["request_analysis"]["model_status"], "SCORED");
    assert_eq!(detail["investigation"]["detection"]["authority"], "ADVISORY");
    assert_eq!(detail["investigation"]["detection"]["operator"], ">");
    assert_eq!(detail["investigation"]["detection"]["score"].as_f64(), Some(immediately_above));
    assert_eq!(detail["investigation"]["detection"]["enforcement"], false);
    assert!(detail["investigation"]["network"]["verified_client_ip"].is_null());
    assert!(detail["alert"]["src_ip"].is_null());
    assert!(detail["alert"]["client_ip"].is_null());
    let listed_alert = listed["items"].as_array().unwrap().iter()
        .find(|item| item["id"] == alerts[0].0).unwrap();
    assert_eq!(detail["alert"]["ai_context"], listed_alert["ai_context"]);
    assert_eq!(detail["alert"]["ai_context"]["client_ip"], "192.0.2.22");
    assert_eq!(detail["alert"]["ai_context"]["leg"], "SIGNED");
    assert_eq!(detail["alert"]["ai_context"]["prevention_eligible"], false);
    let mut without_context = detail.clone();
    without_context["alert"].as_object_mut().unwrap().remove("ai_context");
    assert!(!without_context.to_string().contains("192.0.2.22"));
    let detector: Value = sqlx::query_scalar(include_str!("detector_view.sql"))
        .bind(id(1)).bind(1).bind(false).fetch_one(&pool).await.unwrap();
    assert_eq!(detector["rules"], json!([]));
    let hybrid = hybrid::evaluate(&detector, &hybrid::Config::default(), false, None, 0, 0, true);
    assert_eq!(hybrid["policy_action"], "ALERT");
    assert_eq!(hybrid["rule_risk_component"], 0);
    assert_eq!(hybrid["automatic_block"], false);

    let mut notifications = sqlx::postgres::PgListener::connect_with(&pool).await.unwrap();
    notifications.listen("ws_alert_created").await.unwrap();
    let conflict = write(vec![receipt(3, candidate, "CONFLICT", Value::Null)]);
    ingest::process_file(&st, "HTTPS_RESEARCH", &conflict.file()).await.unwrap();
    let update = tokio::time::timeout(std::time::Duration::from_secs(3), notifications.recv())
        .await.unwrap().unwrap();
    assert_eq!(update.payload(), "resync");
    let conflicting_edge = write(vec![edge(8, "direct")]);
    st.sensor_id = "second-fixture-edge".into();
    ingest::process_file(&st, "NGINX", &conflicting_edge.file()).await.unwrap();
    let (_, listed) = request(app.clone(), "GET", path, Some(&viewer), Value::Null).await;
    assert_eq!(listed["total"], 1);
    let (_, withdrawn) = request(app, "GET", &format!("/api/alerts/{}", alerts[1].0), Some(&viewer), Value::Null).await;
    assert_eq!(withdrawn["alert"]["action"], "WITHDRAWN");
    assert_eq!(withdrawn["request_analysis"]["model_status"], "CONFLICT");
    let (all, withdrawn, actions, proposals): (i64, i64, i64, i64) = sqlx::query_as(
        "SELECT (SELECT count(*) FROM security_alerts WHERE source='AI'),
                (SELECT count(*) FROM security_alerts WHERE source='AI' AND action='WITHDRAWN'),
                (SELECT count(*) FROM firewall_actions), (SELECT count(*) FROM hybrid_proposals)",
    ).fetch_one(&pool).await.unwrap();
    assert_eq!((all, withdrawn, actions, proposals), (3, 2, 0, 0));
}

#[sqlx::test(migrations = "./migrations")]
async fn p10_funnel_counts_conflicting_declared_leg_without_ai_marker(pool: PgPool) {
    use serde_json::{Value, json};

    for (index, rid, leg, marker) in [
        (1, "fixture-conflict", "signed", false),
        (2, "fixture-conflict", "direct", false),
        (3, "fixture-valid-direct", "direct", false),
        (4, "fixture-no-marker", "signed", false),
    ] {
        sqlx::query("INSERT INTO normalized_events(event_key,schema_version,source,source_instance,
                     source_event_id,occurred_at,observed_at,request_id,event_type,canonical)
                     VALUES($1,'1.0','NGINX','fixture',$1,now(),now(),$2,'http_request',$3)")
            .bind(format!("p10-case-{index}"))
            .bind(rid)
            .bind(json!({"schema_version":"1.0","ai_projection":marker,"observation_leg":leg}))
            .execute(&pool).await.unwrap();
    }
    let app = router(state(pool));
    let viewer = login(app.clone(), "viewer").await;
    let (status, report) = request(app, "GET", "/api/ai/funnel", Some(&viewer), Value::Null).await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(report["observed"], 3);
    assert_eq!(report["eligible"], 0);
    assert_eq!(report["scope_conflict"], 1);
    assert_eq!(report["outside_scope_direct"], 1);
    assert_eq!(report["unknown_scope"], 1);
    assert_eq!(report["reasons"], json!([
        {"outcome":"CONFLICT","reason":"CONFLICTING_EDGE_SCOPE","requests":1}
    ]));
}

#[sqlx::test(migrations = "./migrations")]
async fn overview_counts_completed_blocks_and_audit_matches(pool: PgPool) {
    sqlx::query("INSERT INTO firewall_actions(id,ip,actor,source,action,reason,status,created_at,completed_at)
      SELECT id,'192.0.2.1',actor,src,op,'control',result,now()-interval '10 days',now()-age
      FROM (VALUES (30,'system','AUTO_PUBLIC','BLOCK','SUCCESS',interval '9 days'),
       (32,'system','AUTO_PUBLIC','BLOCK','SUCCESS',interval '70 minutes'),
       (33,'system','AUTO_PUBLIC','BLOCK','SUCCESS',interval '1 minute'),
       (34,'admin','API','BLOCK','SUCCESS',interval '1 minute'),
       (35,'system','AUTO_PEER_TEST','BLOCK','SUCCESS',interval '1 minute'),
       (36,'system','AUTO_PUBLIC','UNBLOCK','SUCCESS',interval '1 minute'),
       (37,'system','AUTO_PUBLIC','BLOCK','ERROR',interval '1 minute'),
       (38,'system','AUTO_PUBLIC','BLOCK','PENDING',NULL)) t(id,actor,src,op,result,age)")
      .execute(&pool).await.unwrap();
    let app = router(state(pool));
    let token = login(app.clone(), "admin").await;
    for (range, expected) in [("1h", 1), ("24h", 2), ("7d", 2), ("30d", 3)] {
        let (code, report) = request(app.clone(), "GET", &format!("/api/stats?range={range}"),
            Some(&token), serde_json::Value::Null).await;
        assert_eq!(code, StatusCode::OK);
        assert_eq!(report["blocked_attacks"], expected);
        let path = format!("/api/audit?from={}&to={}",
            urlencoding::encode(report["from"].as_str().unwrap()),
            urlencoding::encode(report["to"].as_str().unwrap()));
        let (code, rows) = request(app.clone(), "GET", &path, Some(&token), serde_json::Value::Null).await;
        assert_eq!(code, StatusCode::OK);
        assert_eq!(rows.as_array().unwrap().len(), expected);
        if range == "7d" {
            assert_eq!(rows[0]["id"], 33);
            assert_eq!(rows[1]["id"], 32);
        }
    }
}

#[sqlx::test(migrations = "./migrations")]
async fn blocked_action_origin_is_bound_to_lease_and_preserves_advisory(pool: PgPool) {
    sqlx::raw_sql("
      INSERT INTO security_alerts(id,occurred_at,source,event_type,signature,rule_name,severity,action,evidence)
      VALUES (823,now(),'SURICATA','alert','SID 1000008','SURICATA: SID 1000008',1,'ALERT','{}'),
             (812,now(),'NGINX','alert','SQLI','NGINX: SQL Injection',1,'ALERT','{}');
      INSERT INTO firewall_actions(ip,actor,source,action,reason,status,completed_at,expires_at,event_id,manual_alert_id)
      VALUES ('192.0.2.1','system','AUTO_PUBLIC','BLOCK',repeat('f',32),'SUCCESS',now(),now()+interval '300s',823,NULL),
             ('192.0.2.2','admin','API','BLOCK','review','SUCCESS',now(),now()+interval '301s',NULL,812),
             ('192.0.2.3','admin','API','BLOCK','manual','SUCCESS',now(),now()+interval '302s',NULL,NULL);
      INSERT INTO blocked_ips(ip,reason,active,expires_at) SELECT ip,reason,true,expires_at FROM firewall_actions;
      INSERT INTO firewall_actions(ip,actor,source,action,reason,status,completed_at,expires_at)
      VALUES ('192.0.2.1','admin','API','BLOCK','wrong lease','SUCCESS',now(),now()+interval '999s');
    ").execute(&pool).await.unwrap();
    let app = router(state(pool.clone()));
    let token = login(app.clone(), "admin").await;
    let (code, result) = request(app.clone(), "GET", "/api/blocked-ips", Some(&token), serde_json::Value::Null).await;
    assert_eq!(code, StatusCode::OK);
    let rows = result["database"].as_array().unwrap();
    let row = |ip: &str| rows.iter().find(|r| r["ip"] == ip).unwrap();
    assert_eq!(row("192.0.2.1")["alert_id"], 823);
    assert_eq!(row("192.0.2.1")["block_origin"], "AUTO_POLICY");
    assert_eq!(row("192.0.2.1")["reason_display"], "SURICATA: SID 1000008");
    assert_eq!(row("192.0.2.2")["alert_source"], "NGINX");
    assert_eq!(row("192.0.2.2")["block_origin"], "MANUAL");
    assert_eq!(row("192.0.2.3")["alert_source"], "MANUAL");
    assert!(row("192.0.2.3")["alert_id"].is_null());
    let (_, audit) = request(app, "GET", "/api/audit?event_id=812", Some(&token), serde_json::Value::Null).await;
    assert_eq!(audit[0]["alert_id"], 812);
    assert_eq!(audit[0]["rule_code"], "SQLI");
    assert!(audit[0]["event_id"].is_null());
    let detail = serde_json::json!({"alert":{"source":"NGINX","src_ip":"192.0.2.2"}});
    assert!(manual_reference_matches(&detail, "192.0.2.2".parse().unwrap()));
    assert!(!manual_reference_matches(&detail, "192.0.2.3".parse().unwrap()));
}
