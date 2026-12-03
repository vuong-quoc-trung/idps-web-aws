// Read-only operational probes. Never invoke sudo, SSH, restart or sensor reload.
use crate::*;
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
static SAMPLE: OnceLock<RwLock<Value>> = OnceLock::new();
fn sample() -> &'static RwLock<Value> {
    SAMPLE.get_or_init(|| RwLock::new(json!({})))
}
pub async fn snapshot() -> Value {
    let mut probe = sample().read().await.clone();
    if probe["suricata_loaded_rules_verified"] == true
        && !current_load(
            &probe["suricata_load_evidence"],
            &probe["suricata"],
            probe["suricata_rules_file"]["matches_build"].as_bool(),
            Utc::now().timestamp(),
        )
    {
        probe["suricata_loaded_rules_verified"] = json!(false);
        probe
            .as_object_mut()
            .unwrap()
            .remove("suricata_load_evidence");
    }
    probe
}
pub fn aws_staging() -> bool {
    env::var("WS_OPERATIONS_PROFILE").as_deref() == Ok("aws-staging")
}

const AWS_UNITS: [(&str, &str); 6] = [
    ("nginx", "nginx.service"),
    ("student", "websentinel-r47-student.service"),
    ("postgresql", "postgresql@18-main.service"),
    ("suricata", "websentinel-r48-sensor.service"),
    ("correlator", "websentinel-r48-correlator.service"),
    ("ai", "websentinel-r47-scorer.service"),
];

async fn aws_services() -> Value {
    let probes = futures_util::future::join_all(
        AWS_UNITS
            .iter()
            .map(|(key, unit)| async { (key.to_string(), service(unit).await) }),
    )
    .await;
    Value::Object(probes.into_iter().collect())
}

async fn service(unit: &str) -> Value {
    let mut command = tokio::process::Command::new("systemctl");
    command
        .args([
            "show",
            unit,
            "--property=LoadState,ActiveState,SubState,WatchdogTimestampMonotonic,InvocationID,MainPID",
        ])
        .kill_on_drop(true);
    match tokio::time::timeout(std::time::Duration::from_secs(2), command.output()).await {
        Ok(Ok(output)) if output.status.success() => {
            let text = String::from_utf8_lossy(&output.stdout);
            let field = |key: &str| {
                text.lines()
                    .find_map(|line| line.strip_prefix(key))
                    .unwrap_or("unknown")
                    .to_owned()
            };
            let watchdog_us = field("WatchdogTimestampMonotonic=").parse::<u64>().ok();
            let uptime = tokio::fs::read_to_string("/proc/uptime").await.ok();
            let watchdog_age_seconds = uptime
                .as_deref()
                .and_then(|s| s.split_whitespace().next()?.parse::<f64>().ok())
                .zip(watchdog_us.filter(|t| *t > 0))
                .map(|(up, stamp)| (up - stamp as f64 / 1_000_000.0).max(0.0));
            json!({"load":field("LoadState="),"active":field("ActiveState="),"sub":field("SubState="),
                "invocation":field("InvocationID="),"pid":field("MainPID=").parse::<u32>().ok(),
                "watchdog_age_seconds":watchdog_age_seconds})
        }
        _ => json!({"load":"unknown","active":"unknown","sub":"unknown"}),
    }
}
async fn native_mode() -> &'static str {
    let bytes = match tokio::fs::read("/etc/ws-native/approval.json").await {
        Ok(bytes) => bytes,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return "OFF",
        Err(_) => return "UNVERIFIED",
    };
    let Ok(policy) = serde_json::from_slice::<Value>(&bytes) else {
        return "UNVERIFIED";
    };
    let Some(start) = policy["start"].as_i64() else {
        return "UNVERIFIED";
    };
    let now = Utc::now().timestamp();
    let Some(actions) = policy["actions"].as_object() else {
        return "UNVERIFIED";
    };
    if actions.is_empty() || start > now {
        return "OFF";
    }
    let mode = match policy.get("mode").and_then(Value::as_str).unwrap_or("LAB") {
        "LAB" => match policy["end"].as_i64() {
            Some(end) if end > start && end.saturating_sub(start) <= 600 => {
                if now >= end {
                    return "OFF";
                }
                "LAB"
            }
            _ => return "UNVERIFIED",
        },
        "CONTINUOUS" => {
            if service("ws-native-continuous.service").await["active"] != "active" {
                return "UNVERIFIED";
            }
            "CONTINUOUS"
        }
        _ => return "UNVERIFIED",
    };
    match service("ws-native-worker.timer").await["active"].as_str() {
        Some("active") => mode,
        Some("inactive") => "OFF",
        _ => "UNVERIFIED",
    }
}

fn validation() -> &'static Value {
    static DATA: OnceLock<Value> = OnceLock::new();
    DATA.get_or_init(|| {
        serde_json::from_str(include_str!("../config/suricata-validation-v1.json"))
            .expect("verified sensor matrix")
    })
}

fn build_rules_hash() -> &'static str {
    static HASH: OnceLock<String> = OnceLock::new();
    HASH.get_or_init(|| {
        format!(
            "{:x}",
            Sha256::digest(include_bytes!("../suricata/pbl4.rules"))
        )
    })
}

const DISABLED_POST_TLS: &str = "DISABLED_BY_POST_TLS_ARCHITECTURE";

fn post_tls_rules_hash() -> &'static str {
    static HASH: OnceLock<String> = OnceLock::new();
    HASH.get_or_init(|| {
        let rules = include_str!("../suricata/pbl4.rules");
        let retired = rules
            .lines()
            .find(|line| line.starts_with("alert tcp ") && line.ends_with("sid:1000001; rev:5;)"))
            .expect("reviewed retired rule");
        format!(
            "{:x}",
            Sha256::digest(rules.replacen(retired, &format!("# {DISABLED_POST_TLS} {retired}"), 1))
        )
    })
}

fn current_load(receipt: &Value, sensor: &Value, matches: Option<bool>, now: i64) -> bool {
    let Some(sample) = receipt["sample_epoch"].as_i64() else {
        return false;
    };
    matches == Some(true)
        && sensor["active"] == "active"
        && sensor["sub"] == "running"
        && receipt["status"] == "LOADED"
        && receipt["pid"].as_u64().is_some_and(|v| v > 0)
        && receipt["pid"] == sensor["pid"]
        && receipt["invocation"]
            .as_str()
            .is_some_and(|v| v.len() == 32)
        && receipt["invocation"] == sensor["invocation"]
        && (receipt["rules_sha256"] == build_rules_hash()
            || receipt["rules_sha256"] == post_tls_rules_hash())
        && (0..=105).contains(&now.saturating_sub(sample))
}

pub async fn monitor() {
    let cloud = aws_staging();
    let path = env::var("SURICATA_RULES_DEPLOYED_PATH").unwrap_or_else(|_| {
        if cloud {
            "/opt/websentinel-r48/runtime/pbl4.rules"
        } else {
            "/var/lib/suricata/rules/pbl4.rules"
        }
        .into()
    });
    loop {
        let services = if cloud {
            let units = aws_services().await;
            json!({"profile":"aws-staging","services":units,"suricata":units["suricata"]})
        } else {
            let (receiver, sensor) = tokio::join!(
                service("pbl4-audit-receiver.service"),
                service(if firewall::native_status() {
                    "ws-native-sensor.service"
                } else {
                    "suricata.service"
                })
            );
            json!({"profile":"local","receiver":receiver,"suricata":sensor,
                "sender":{"active":"unknown","reason":"Remote sender is not probed from Security host"}})
        };
        // Bound the read even if the configured path unexpectedly points to a large file.
        use tokio::io::AsyncReadExt;
        let file = tokio::time::timeout(std::time::Duration::from_secs(2), async {
            let file = tokio::fs::File::open(&path).await?;
            let mut bytes = Vec::new();
            file.take(2 * 1024 * 1024 + 1)
                .read_to_end(&mut bytes)
                .await?;
            Ok::<_, std::io::Error>(bytes)
        })
        .await;
        let matches = match file {
            Ok(Ok(bytes)) if bytes.len() <= 2 * 1024 * 1024 => {
                let digest = format!("{:x}", Sha256::digest(bytes));
                Some(digest == build_rules_hash() || digest == post_tls_rules_hash())
            }
            _ => None,
        };
        let mut report = services;
        report["native_authorization"] = json!(if !cloud && firewall::native_status() {
            Some(native_mode().await)
        } else {
            None
        });
        report["sampled_at"] = json!(Utc::now());
        report["suricata_rules_file"] = json!({"path":path,"matches_build":matches});
        let receipt: Value = if cloud {
            tokio::fs::read("/run/websentinel-sensor-status/load.json")
                .await
                .ok()
                .and_then(|data| serde_json::from_slice(&data).ok())
                .unwrap_or(Value::Null)
        } else {
            Value::Null
        };
        let loaded = current_load(
            &receipt,
            &report["suricata"],
            matches,
            Utc::now().timestamp(),
        );
        report["suricata_loaded_rules_verified"] = json!(loaded);
        if loaded {
            report["suricata_load_evidence"] = receipt;
        }
        *sample().write().await = report;
        tokio::time::sleep(std::time::Duration::from_secs(15)).await;
    }
}
pub async fn annotate_rules(state: &AppState, rules: &mut [Value]) {
    // Latest persisted alert per exact code. Legacy records lacking a reliable code
    // remain unclassified rather than guessing from human-readable names.
    let evidence=sqlx::query_as::<_,(String,String,i64,DateTime<Utc>,DateTime<Utc>)>(
        "SELECT DISTINCT ON(source,rule_code) source,rule_code,id,occurred_at,created_at FROM security_alerts WHERE rule_code IS NOT NULL ORDER BY source,rule_code,created_at DESC,id DESC"
    ).fetch_all(&state.pool).await;
    let probe = snapshot().await;
    static REGISTRY: OnceLock<Value> = OnceLock::new();
    let inventory = REGISTRY.get_or_init(|| {
        serde_json::from_str(include_str!("../config/rule-inventory-v1.json"))
            .expect("validated rule inventory")
    });
    for rule in rules {
        let source = rule["source"].as_str().unwrap_or_default().to_owned();
        let code = rule["code"].as_str().unwrap_or_default();
        let last = evidence
            .as_ref()
            .ok()
            .and_then(|rows| rows.iter().find(|r| r.0 == source && r.1 == code));
        let observation = last.map(|r| json!({"alert_id":r.2,"occurred_at":r.3,"ingested_at":r.4}));
        let entry = inventory["records"].as_array().and_then(|items| {
            items
                .iter()
                .find(|r| r["source"] == source && r["code"] == code)
        });
        let is_sensor = source == "SURICATA";
        let receipt = &probe["suricata_load_evidence"];
        let post_tls = receipt["rules_sha256"] == post_tls_rules_hash();
        let current =
            is_sensor && entry.is_some() && probe["suricata_loaded_rules_verified"] == true;
        let sid_value = rule["sid"].as_u64();
        let disabled = current
            && post_tls
            && sid_value == Some(1000001)
            && receipt["active_sids"].as_array().is_some_and(|sids| {
                sids.len() == 26 && !sids.iter().any(|sid| sid.as_u64() == sid_value)
            });
        let loaded = current
            && !disabled
            && (!post_tls
                || receipt["active_sids"]
                    .as_array()
                    .is_some_and(|sids| sids.iter().any(|sid| sid.as_u64() == sid_value)));
        let sid = rule["sid"].to_string();
        let validated = &validation()["records"][&sid];
        let has_test = is_sensor
            && validation()["rules_sha256"] == build_rules_hash()
            && validated["severity"] == rule["severity"]
            && entry
                .and_then(|e| e["revision"].as_str())
                .and_then(|s| s.parse::<u64>().ok())
                .is_some_and(|r| Some(r) == validated["revision"].as_u64());
        static SCOPE: OnceLock<Value> = OnceLock::new();
        let post_tls_scope = SCOPE.get_or_init(|| {
            serde_json::from_str(include_str!("../../contracts/observation-scope-v1.json"))
                .expect("validated observation scope")
        });
        let configured_scope = &post_tls_scope["post_tls"];
        let new_scope = &configured_scope["rules"][&sid];
        let scope_attested = loaded
            && post_tls
            && [
                "profile_config_sha256",
                "nginx_main_sha256",
                "reviewed_gateway_sha256",
            ]
            .iter()
            .filter_map(|key| configured_scope[*key].as_str().map(|value| (*key, value)))
            .count()
                == 3
            && configured_scope["profile_config_sha256"] == receipt["config_sha256"]
            && configured_scope["nginx_main_sha256"] == receipt["nginx_main_sha256"]
            && configured_scope["reviewed_gateway_sha256"] == receipt["reviewed_gateway_sha256"];
        let sensor_scope = if disabled {
            "NOT_APPLICABLE"
        } else if scope_attested {
            new_scope["sensor"].as_str().unwrap_or("UNVERIFIED")
        } else if loaded
            && !post_tls
            && has_test
            && validation()["reviewed_gateway_sha256"]
                == probe["suricata_load_evidence"]["reviewed_gateway_sha256"]
            && validation()["profile_config_sha256"]
                == probe["suricata_load_evidence"]["config_sha256"]
        {
            validated["sensor"].as_str().unwrap_or("UNVERIFIED")
        } else {
            "UNVERIFIED"
        };
        rule["registry"] = json!({
            "schema_version":"registry-1", "definition":entry,
            "declared":entry.is_some(),
            "compiled":if source=="SURICATA" {"EXTERNAL"} else {"COMPILED"},
            "loaded":if loaded {"LOADED"} else if disabled {"NOT_LOADED"} else if is_sensor {"UNVERIFIED"} else {"BUILT_IN"},
            "enabled":if disabled {DISABLED_POST_TLS} else if loaded {"ENABLED_IN_RUNTIME"} else if is_sensor {"UNVERIFIED"} else {"ENABLED_IN_BUILD"},
            "applicable":if is_sensor {sensor_scope} else {"CONDITIONAL_ON_SOURCE_FIELDS_AND_PROFILE"},
            "system_coverage":if scope_attested {&new_scope["coverage"]} else {&Value::Null},
            "scope_limit":if scope_attested {&new_scope["limit"]} else {&Value::Null},
            "engine_validation":if has_test {&validated["engine"]} else {&Value::Null},
            "pipeline_validation":if has_test {&validated["pipeline"]} else {&Value::Null},
            "observed":if last.is_some() {"OBSERVED"} else if evidence.is_ok() {"NO_RETAINED_ALERT"} else {"UNVERIFIED"},
            "validated":"UNVERIFIED", "disabled":if disabled {json!(true)} else if source=="SURICATA" {Value::Null} else {json!(false)},
            "evidence_scope":"current build and retained local alerts", "last_observation":observation
        });
        rule["verification"] = json!({
            "catalog":true,
            "implementation":if source=="SURICATA" {"EXTERNAL_SENSOR"} else {"RUNNING_BACKEND"},
            "deployment":if disabled {DISABLED_POST_TLS} else if loaded {"LOADED_CURRENT_INVOCATION"} else if is_sensor {"UNVERIFIED"} else {"BUILT_IN"},
            "deployed_file_matches_build":if source=="SURICATA" {probe["suricata_rules_file"]["matches_build"].clone()} else {Value::Null},
            "evidence_available":evidence.is_ok(),
            "last_alert":observation,
            "tested_current_deployment":false
        });
    }
}

#[cfg(test)]
mod receipt_tests {
    use super::*;
    #[test]
    fn load_is_scoped_to_recent_live_invocation_and_build() {
        let invocation = "1".repeat(32);
        let sensor = json!({"active":"active","sub":"running","pid":42,"invocation":invocation});
        let receipt = json!({"sample_epoch":200,"invocation":invocation,"pid":42,
                              "status":"LOADED","rules_sha256":build_rules_hash()});
        assert!(current_load(&receipt, &sensor, Some(true), 201));
        for now in [150, 306] {
            assert!(!current_load(&receipt, &sensor, Some(true), now));
        }
        assert!(!current_load(&receipt, &sensor, Some(false), 201));
        for (field, value) in [
            ("invocation", json!("2".repeat(32))),
            ("pid", json!(7)),
            ("rules_sha256", json!("other")),
            ("status", json!("UNVERIFIED")),
        ] {
            let mut changed = receipt.clone();
            changed[field] = value;
            assert!(!current_load(&changed, &sensor, Some(true), 201));
        }
        assert!(!current_load(&Value::Null, &sensor, Some(true), 201));
    }
}
