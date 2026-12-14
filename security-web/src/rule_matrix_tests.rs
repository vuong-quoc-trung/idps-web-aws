//! Run only inside scripts/v1/verify_public_rules.py. Sensor classifications
//! come from the offline engine suite. The host attestation and signed
//! transaction proofs are local fixtures, never production credentials.
use crate::*;
use integration_tests::TempLog;
use serde_json::{Value, json};

async fn feed(st: &AppState, source: &str, row: Value) -> Result<()> {
    let log = TempLog::new();
    std::fs::write(log.file(), format!("{row}\n"))?;
    ingest::scan(st, source, log.file().to_str().unwrap()).await?;
    let errors: i64 = sqlx::query_scalar("SELECT count(*) FROM ingestion_errors")
        .fetch_one(&st.pool)
        .await?;
    assert_eq!(errors, 0, "collector rejected {source}");
    Ok(())
}

async fn isolated(pool: PgPool) -> Result<AppState> {
    assert_eq!(
        std::fs::read_link("/proc/self/ns/net")?.to_str().unwrap(),
        env::var("WS_TEST_NS")?
    );
    assert_ne!(
        env::var("WS_PARENT_NS")?,
        std::fs::read_link("/proc/self/ns/net")?.to_str().unwrap()
    );
    assert!(std::path::Path::new("/run/ws-matrix/sensors.json").exists());
    let mut st = integration_tests::state(pool);
    let cfg = Arc::make_mut(&mut st.ingestion);
    cfg.collect_all = true;
    cfg.suricata_origin.generation_host = true;
    cfg.suricata_origin.post_proxy = true;
    st.safety = Arc::new(network::Safety {
        mode: env::var("ENFORCEMENT_MODE")?,
        ..network::Safety::test()
    });
    assert!(aws_firewall::available());
    let peer = "8.8.4.4".parse().unwrap();
    let mut headers = axum::http::HeaderMap::new();
    headers.insert("x-ws-admin-peer", "8.8.4.4".parse()?);
    let login = auth::login(
        State(st.clone()),
        Some(axum::Extension(axum::extract::ConnectInfo(
            "127.0.0.1:8080".parse()?,
        ))),
        headers,
        Json(serde_json::from_value(
            json!({"username":"admin","password":"test-password-long"}),
        )?),
    )
    .await;
    assert_eq!(login.status(), StatusCode::OK);
    assert_eq!(
        st.auth.public_block_veto(peer).await,
        Some("ACTIVE_ADMIN_IP")
    );
    for ip in [
        "127.0.0.1",
        "172.31.1.2",
        "192.0.2.1",
        "198.51.100.1",
        "203.0.113.1",
    ] {
        assert!(firewall::validate(&st, ip).is_err());
    }
    Ok(st)
}

async fn execute(st: &AppState) -> Result<()> {
    assert!(
        firewall::process_one(st, |op, ip, ttl| async move {
            aws_firewall::run(&op, Some(ip), ttl).await?;
            Ok(())
        })
        .await?
    );
    let status: (String, Option<String>) =
        sqlx::query_as("SELECT status,details FROM firewall_actions ORDER BY id DESC LIMIT 1")
            .fetch_one(&st.pool)
            .await?;
    assert_eq!(status, ("SUCCESS".into(), None));
    Ok(())
}

#[sqlx::test(migrations = "./migrations")]
#[ignore = "private mount, netns, Postgres and nft only"]
async fn manual_matrix(pool: PgPool) -> Result<()> {
    let st = isolated(pool).await?;
    let peer = "8.8.4.5".parse()?;
    for op in ["BLOCK", "UNBLOCK"] {
        firewall::admit_manual(&st).await?;
        firewall::enqueue(&st.pool, peer, op, "tester", "isolated", None).await?;
        execute(&st).await?;
        let ips = firewall::parse_set(&aws_firewall::run("list-json", None, None).await?)?;
        assert_eq!(ips.contains(&peer.to_string()), op == "BLOCK");
    }
    Ok(())
}

#[sqlx::test(migrations = "./migrations")]
#[ignore = "private mount, netns, Postgres and nft only"]
async fn public_matrix(pool: PgPool) -> Result<()> {
    let st = isolated(pool).await?;
    let inputs: Value = serde_json::from_slice(&std::fs::read("/run/ws-matrix/sensors.json")?)?;
    let mut serial = 0_i64;
    for code in ["SQLI", "COMMAND_INJECTION", "SID 1000002", "SID 1000008"] {
        let sensor = code.starts_with("SID ");
        let source = if sensor { "SURICATA" } else { "NGINX" };
        assert_eq!(public_auto::risk(source, code), Some(90));
        for leg in ["direct", "signed"] {
            serial += 1;
            let ip = format!("8.8.8.{}", serial + 10);
            let rid = format!("{serial:032x}");
            let generation = "b".repeat(32);
            let now = Utc::now().to_rfc3339();
            let signed = leg == "signed";
            let path = if signed {
                "/api/classes"
            } else {
                "/api/students"
            };
            let digest = "c".repeat(64);
            let flags = if sensor {
                json!({})
            } else {
                inputs["flags"][code].clone()
            };
            feed(
                &st,
                "NGINX",
                json!({"timestamp":now,"client_ip":ip,"peer_ip":ip,
                "request_id":rid,"event_id":format!("r51-main-{rid}"),"observation_leg":leg,
                "dispatch":if signed {format!("{}.{:03}",Utc::now().timestamp(),0)} else {String::new()},
                "direct_witness_digest":if signed {""} else {&digest},
                "http_method":"GET","uri_path":path,"status":200,"rule_signals":flags}),
            )
            .await?;
            if sensor {
                let mut row = json!({"timestamp":now,"event_type":"alert","proto":"TCP","app_proto":"http",
                    "in_iface":"lo","flow_id":serial,"tx_id":0,"host":format!("ws-generation-{generation}"),
                    "src_ip":"127.77.0.1","src_port":41100,
                    "dest_ip":if signed {"127.77.0.2"}else{"127.0.0.1"},
                    "dest_port":if signed {18080}else{18081},"alert":inputs["sensors"][&code[4..]]});
                feed(&st, "SURICATA", row.clone()).await?;
                public_auto::recheck(&st).await?;
                let count: i64 = sqlx::query_scalar("SELECT count(*) FROM firewall_actions")
                    .fetch_one(&st.pool)
                    .await?;
                assert_eq!(count, serial - 1);
                tokio::time::sleep(std::time::Duration::from_millis(300)).await;
                row.as_object_mut().unwrap().remove("alert");
                row["event_type"] = json!("http");
                row["producer"] = json!("ws-post-tls-http-v1");
                row["observation_leg"] = json!(leg.to_uppercase());
                row["http"] = json!({"http_method":"GET","request_id":rid,"status":200,"direct_witness_digest":digest});
                feed(&st, "SURICATA_HTTP", row).await?;
                if signed {
                    let mut event = events::CanonicalEvent::new("STUDENT_AUDIT", Utc::now());
                    event.event_id = format!("audit-{rid}");
                    event.request_id = Some(rid.clone());
                    event.client_ip = Some(ip.parse()?);
                    event.http_method = Some("GET".into());
                    event.uri_path = Some(path.into());
                    event.status_code = Some(200);
                    event.role = Some("ANONYMOUS".into());
                    event.outcome = "success".into();
                    feed(&st, "STUDENT_AUDIT", serde_json::to_value(event)?).await?;
                    sqlx::query("INSERT INTO request_correlations(request_id,observed_at,result) VALUES($1,now(),$2)")
                        .bind(&rid).bind(json!({"status":"MATCHED","late_event":false,"sensor_instance":generation,
                            "flow_id":serial.to_string(),"tx_id":0,"basis":"EDGE_RESPONSE_ID_AND_HTTP_CONSISTENCY"}))
                        .execute(&st.pool).await?;
                    sqlx::query("INSERT INTO suricata_lua_shadow(generation,flow_id,tx_id,request_id,record_hash,proof_present,receipt_present)
                        VALUES($1,$2,0,$3,'fixture',true,true)").bind(&generation).bind(serial.to_string())
                        .bind(&rid).execute(&st.pool).await?;
                }
            }
            let alerts: i64 = sqlx::query_scalar("SELECT count(*) FROM security_alerts")
                .fetch_one(&st.pool)
                .await?;
            assert_eq!(alerts, serial, "{leg} {code}");
            for _ in 0..2 {
                public_auto::recheck(&st).await?;
            }
            let jobs: Vec<(String, String, i32)> = sqlx::query_as(
                "SELECT a.source,a.rule_code,extract(epoch FROM f.expires_at-f.created_at)::int
                 FROM firewall_actions f JOIN security_alerts a ON f.event_id=a.id
                 WHERE f.reason=$1 AND f.ip=$2::inet AND f.source='AUTO_PUBLIC' AND f.status='PENDING'")
                 .bind(&rid).bind(&ip).fetch_all(&st.pool).await?;
            assert_eq!(
                jobs,
                vec![(source.into(), code.into(), 300)],
                "{leg} {code}"
            );
            execute(&st).await?;
            let ips = firewall::parse_set(&aws_firewall::run("list-json", None, None).await?)?;
            assert!(ips.contains(&ip));
            assert_eq!(ips.len(), serial as usize);
            println!("{leg} {code} single alert, authorized once, lease 300s, kernel readback OK");
        }
    }

    std::fs::write("/run/ws-matrix/ready", b"ready")?;
    tokio::time::sleep(std::time::Duration::from_secs(301)).await;
    ingest::prune(&st).await?;
    let leases: (i64, i64) = sqlx::query_as(
        "SELECT count(*),count(*) FILTER (WHERE active OR unblocked_at IS NULL) FROM blocked_ips",
    )
    .fetch_one(&st.pool)
    .await?;
    assert_eq!(leases, (8, 0));
    assert!(firewall::parse_set(&aws_firewall::run("list-json", None, None).await?)?.is_empty());
    Ok(())
}

#[sqlx::test(migrations = "./migrations")]
async fn redacted_edge_only_signal(pool: PgPool) -> Result<()> {
    let mut st = integration_tests::state(pool);
    Arc::make_mut(&mut st.ingestion).collect_all = true;
    let rid = "d".repeat(32);
    let mut row = match std::env::var("WS_POST_TLS_EDGE_FLAG") {
        Ok(path) => serde_json::from_slice(&std::fs::read(path)?)?,
        Err(_) => json!({
            "request_id":rid,"event_id":format!("r51-main-{rid}"),
            "timestamp":Utc::now(),"client_ip":"192.0.2.4","peer_ip":"192.0.2.4",
            "uri_path":"/[REDACTED_PATH]","status":200,"observation_leg":"edge_non_api",
            "rule_signals":{"SENSITIVE_PATH_PROBE":1}
        }),
    };
    for _ in 0..2 {
        feed(&st, "NGINX", row.clone()).await?;
    }
    let codes: Vec<String> = sqlx::query_scalar("SELECT rule_code FROM security_alerts")
        .fetch_all(&st.pool)
        .await?;
    assert_eq!(codes, ["SENSITIVE_PATH_PROBE"]);
    assert!(public_auto::risk("NGINX", &codes[0]).is_none());
    let counts:(i64,i64)=sqlx::query_as(
       "SELECT (SELECT count(*) FROM normalized_events WHERE canonical->>'observation_leg'='edge_non_api'),(SELECT count(*) FROM firewall_actions)"
    ).fetch_one(&st.pool).await?;
    assert_eq!(counts, (1, 0));
    for leg in ["direct", "signed"] {
        row["observation_leg"] = json!(leg);
        assert!(
            events::parse("NGINX", &row.to_string())?
                .detections
                .is_empty()
        );
    }
    Ok(())
}

// Compare the actual generated database codes, including counters and replay,
// against the inventory embedded in the API. No HTTP traffic is generated.
#[sqlx::test(migrations = "./migrations")]
async fn nginx_inventory_through_collector(pool: PgPool) -> Result<()> {
    let mut st = integration_tests::state(pool);
    Arc::make_mut(&mut st.ingestion).collect_all = true;
    let inventory: Value = serde_json::from_str(include_str!("../config/rule-inventory-v1.json"))?;
    let mut expected: Vec<&str> = inventory["records"]
        .as_array()
        .unwrap()
        .iter()
        .filter(|r| r["source"] == "NGINX")
        .map(|r| r["code"].as_str().unwrap())
        .collect();
    expected.sort_unstable();
    assert_eq!(expected.len(), 13);
    // Unknown paths intentionally collapse to one redacted marker. Only
    // distinct, preserved route labels can support enumeration evidence.
    let paths = [
        "auth/login",
        "auth/logout",
        "auth/me",
        "auth/csrf",
        "me/completion",
        "profile-options",
        "classes",
        "majors",
        "faculties",
        "training-programs",
        "access-logs",
        "users",
        "students",
        "me/academic",
        "me/profile",
        "me/academic/classmates",
        "me/addresses",
        "me/emergency-contacts",
        "me/family-members",
        "me/post-graduation-contacts",
    ];
    let mut lines = String::new();
    for (i, code) in expected.iter().enumerate() {
        let (count, status, method, bytes) = match *code {
            "HTTP_REQUEST_BURST" => (120, 200, "GET", 0),
            "HTTP_REJECTION_BURST" => (10, 413, "GET", 0),
            "GATEWAY_ERROR_BURST" => (10, 502, "GET", 0),
            "LARGE_RESPONSE_BURST" => (30, 200, "GET", 350000),
            "PATH_ENUMERATION_BURST" => (20, 404, "GET", 0),
            "AUTH_BRUTE_FORCE" => (10, 401, "POST", 0),
            "UNEXPECTED_HTTP_METHOD" => (1, 405, "PROPFIND", 0),
            _ => (1, 200, "GET", 0),
        };
        for n in 0..count {
            let rid = format!("{:032x}", i * 1000 + n + 1);
            let (path, leg) = match *code {
                "SENSITIVE_PATH_PROBE" => ("/[REDACTED_PATH]".into(), "edge_non_api"),
                "AUTH_BRUTE_FORCE" => ("/api/auth/login".into(), "signed"),
                "PATH_ENUMERATION_BURST" => (format!("/api/{}", paths[n]), "direct"),
                _ => ("/api/students".into(), "direct"),
            };
            let signals = if count == 1 && method == "GET" {
                json!({(*code):1})
            } else {
                json!({})
            };
            let ip = format!("192.0.2.{}", i + 10);
            let row = json!({
                "event_id":format!("r51-main-{rid}"),"request_id":rid,
                "timestamp":Utc::now(),"client_ip":ip,"peer_ip":ip,"observation_leg":leg,
                "uri_path":path,"status":status,"http_method":method,"response_bytes":bytes,
                "rule_signals":signals
            });
            lines.push_str(&format!("{row}\n"));
        }
    }
    let log = TempLog::new();
    std::fs::write(log.file(), lines.repeat(2))?;
    ingest::scan(&st, "NGINX", log.file().to_str().unwrap()).await?;
    let codes: Vec<String> = sqlx::query_scalar(
        "SELECT rule_code FROM security_alerts WHERE source='NGINX' ORDER BY rule_code",
    )
    .fetch_all(&st.pool)
    .await?;
    assert_eq!(codes, expected);
    Ok(())
}
