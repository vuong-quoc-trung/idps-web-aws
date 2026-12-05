//! Metadata for authenticated investigation views. No action target is inferred here.
use chrono::{DateTime, Utc};
use serde_json::{Value, json};
use std::net::IpAddr;

fn ip(value: &Value) -> Option<IpAddr> {
    value.as_str()?.parse().ok()
}
fn observed_client(value: &Value) -> Option<IpAddr> {
    ip(value).filter(|a| {
        let addr = match a {
            IpAddr::V6(v) => v.to_ipv4_mapped().map(IpAddr::V4).unwrap_or(*a),
            _ => *a,
        };
        !addr.is_loopback() && !addr.is_unspecified() && !addr.is_multicast()
    })
}
/// Project exact request metadata from retained evidence for both existing
/// and new advisory alerts. Authorization fields on the alert stay untouched.
pub(crate) async fn ai_alert_context(
    conn: &mut sqlx::PgConnection,
    ids: &[i64],
) -> sqlx::Result<std::collections::HashMap<i64, Value>> {
    if ids.is_empty() {
        return Ok(Default::default());
    }
    let rows: Vec<Value> = sqlx::query_scalar(include_str!("ai_alert_context.sql"))
        .bind(ids)
        .fetch_all(conn)
        .await?;
    Ok(rows.into_iter().filter_map(|row| {
        let evidence = crate::https_research::alert_evidence(row["evidence"].as_str()?)?;
        let edge = crate::events::canonical_evidence(row["edge"].clone()).ok()?;
        let r = &row["receipt"];
        let rid = &row["request_id"];
        let leg = edge["observation_leg"].as_str()?;
        if &edge["request_id"] != rid || &evidence["request_id"] != rid || &r["request_id"] != rid
            || r["model_sha256"] != evidence["model_sha256"] || r["version"] != evidence["model_version"]
            || r["score"] != evidence["score"] || r["threshold"] != evidence["threshold"]
            || (leg == "signed" && edge["ai_projection"] != true)
        {
            return None;
        }
        let client = observed_client(&edge["client_ip"]);
        Some((row["id"].as_i64()?, json!({
            "request_id":rid, "scope":"INVESTIGATION_ONLY", "prevention_eligible":false,
            "client_ip":client, "attribution":if client.is_some() { "OBSERVED" } else { "UNAVAILABLE" },
            "basis":"NGINX_MAIN_REQUEST", "http_method":edge["http_method"], "uri_path":edge["uri_path"],
            "score":evidence["score"], "threshold":evidence["threshold"], "operator":evidence["operator"],
            "model_id":evidence["model_version"], "leg":leg.to_ascii_uppercase(),
        })))
    }).collect())
}

pub(crate) async fn ai_alert_ip_matches(
    conn: &mut sqlx::PgConnection,
    requested: [Option<IpAddr>; 3],
    from: Option<DateTime<Utc>>,
    to: Option<DateTime<Utc>>,
) -> sqlx::Result<[Vec<i64>; 3]> {
    let ips: Vec<_> = requested.iter().flatten().map(IpAddr::to_string).collect();
    if ips.is_empty() {
        return Ok(Default::default());
    }
    let ids: Vec<i64> = sqlx::query_scalar(
        "SELECT DISTINCT a.id FROM normalized_events n
        JOIN detector_alert_links l ON l.request_id=n.request_id
        JOIN security_alerts a ON a.id=l.alert_id
        WHERE n.client_ip=ANY($1::text[]::inet[]) AND n.source='NGINX'
          AND a.source='AI' AND a.action='ALERT'
          AND ($2::timestamptz IS NULL OR a.occurred_at >= $2)
          AND ($3::timestamptz IS NULL OR a.occurred_at < $3)",
    ).bind(ips).bind(from).bind(to).fetch_all(&mut *conn).await?;
    let contexts = ai_alert_context(conn, &ids).await?;
    Ok(requested.map(|want| contexts.iter().filter_map(|(&id, context)| {
        (want.is_some() && want == observed_client(&context["client_ip"])).then_some(id)
    }).collect()))
}

/// Both observations are already bound to a current signed transaction by the
/// SQL query. Reapply the canonical display boundary before exposing a projection.
pub static ALERT_DETAIL: std::sync::LazyLock<String> = std::sync::LazyLock::new(|| {
    direct_query(&detail_query(include_str!("alert_detail.sql")))
});

pub fn direct_query(query: &str) -> String {
    include_str!("direct_binding.sql")
        .replace("/*ALERT_DETAIL*/", query)
        .replace("/*SENSOR_HTTP_CANDIDATES*/", include_str!("sensor_http_candidates.sql"))
}
pub static AI_LOOKUP: std::sync::LazyLock<String> =
    std::sync::LazyLock::new(|| detail_query(include_str!("ai_lookup.sql")));

fn detail_query(template: &'static str) -> String {
    template.replace(
        "/*SIGNED_REQUEST_BINDING*/",
        include_str!("request_binding.sql"),
    )
}

pub async fn binding_for(pool: &sqlx::PgPool, rid: &str) -> sqlx::Result<Option<Value>> {
    static SQL: std::sync::LazyLock<String> = std::sync::LazyLock::new(|| {
        detail_query(
            "SELECT b.value FROM (SELECT $1::text AS rid) scope CROSS JOIN LATERAL (/*SIGNED_REQUEST_BINDING*/) b(value)",
        )
    });
    Ok(sqlx::query_scalar::<_, Value>(&SQL)
        .bind(rid)
        .fetch_optional(pool)
        .await?
        .and_then(request_evidence))
}

fn project_request_source(raw: &Value, rid: &Value, source: &str) -> Option<Value> {
        let row = crate::events::canonical_evidence(raw.clone()).ok()?;
        if &row["request_id"] != rid || row["source"] != source {
            return None;
        }
        let mut projection = json!({});
        for field in [
            "source",
            "source_instance",
            "event_id",
            "timestamp",
            "client_ip",
            "peer_ip",
            "dest_ip",
            "src_port",
            "dest_port",
            "transport",
            "http_method",
            "uri_path",
            "status_code",
            "latency_ms",
            "request_bytes",
            "response_bytes",
            "outcome",
            "role",
        ] {
            projection[field] = row[field].clone();
        }
        Some(projection)
}

pub fn request_evidence(binding: Value) -> Option<Value> {
    let edge = project_request_source(&binding["edge"], &binding["request_id"], "NGINX")?;
    let audit = project_request_source(&binding["audit"], &binding["request_id"], "STUDENT_AUDIT")?;
    let sensor = binding.get("sensor").cloned().and_then(|v| crate::events::canonical_evidence(v).ok())
        .filter(|v| v["source"]=="SURICATA" && v["event_type"]=="http_request" && v["flow_id"]==binding["flow_id"])
        .map(|v| json!({
            "source":"SURICATA","source_instance":v["source_instance"],"event_id":v["event_id"],
            "timestamp":v["timestamp"],"network_source_ip":v["suricata_origin"]["network_src_ip"],
            "network_destination_ip":v["dest_ip"],"source_port":v["src_port"],"destination_port":v["dest_port"],
            "interface":v["suricata_origin"]["interface"],"protocol":v["transport"]
        }));
    let ambiguous_sensor = binding["sensor_count"].as_u64().is_some_and(|n| n > 1);
    let keys = ["client_ip", "http_method", "uri_path", "status_code"];
    let status = if ambiguous_sensor
        || keys
            .iter()
            .any(|k| !edge[*k].is_null() && !audit[*k].is_null() && edge[*k] != audit[*k])
    {
        "CONFLICT"
    } else if observed_client(&edge["client_ip"]).is_none()
        || keys
            .iter()
            .any(|k| edge[*k].is_null() || audit[*k].is_null())
    {
        "UNVERIFIED"
    } else {
        "VERIFIED"
    };
    let links = |key: &str| {
        if status == "VERIFIED" {
            binding[key].as_array().cloned().unwrap_or_default()
        } else {
            Vec::new()
        }
    };
    Some(json!({"status":status,
        "basis":"SIGNED_REQUEST_TRANSACTION","scope":"REQUEST","request_id":binding["request_id"],
        "sensor_instance":binding["sensor_instance"],"flow_id":binding["flow_id"],
        "tx_id":binding["tx_id"],"sensor_status":if ambiguous_sensor {"CONFLICT"}else if sensor.is_some() {"OBSERVED"}else{"UNAVAILABLE"},
        "rules":links("rules"),"execution_history":links("history"),"sensor":sensor,"proof_digest":binding["proof_digest"],"edge":edge,"audit":audit}))
}

/// This read-only extension never writes an alert link, a correlator outcome,
/// a prevention target or a model input. Keep it separate from signed evidence.
pub fn direct_evidence(detail: &Value) -> Option<Value> {
    let local = &detail["sensor_http_observation"];
    if local["status"] != "OBSERVED" || local["observation_leg"] != "direct" {
        return None;
    }
    let state = |status, reason| json!({
        "status":status,"reason":reason,
        "scope":"INVESTIGATION_ONLY","prevention_eligible":false,
    });
    let sensor = &detail["sensor_http_candidates"][0];
    let Some(digest) = sensor["direct_witness_digest"].as_str() else {
        return Some(state("UNVERIFIED", "DIRECT_WITNESS_NOT_RETAINED"));
    };
    let candidate = &detail["direct_candidates"];
    if candidate["sensor_count"].as_u64().is_some_and(|count| count > 1)
        || ["edge","audit"].iter().any(|key| candidate[*key].as_array().is_some_and(|rows| rows.len() > 1))
    {
        return Some(state("CONFLICT", "DIRECT_NON_UNIQUE_SOURCE"));
    }
    let [edge] = candidate["edge"].as_array().map(Vec::as_slice).unwrap_or_default() else {
        return Some(state("MISSING", "DIRECT_EDGE_MISSING"));
    };
    let [audit] = candidate["audit"].as_array().map(Vec::as_slice).unwrap_or_default() else {
        return Some(state("MISSING", "DIRECT_AUDIT_MISSING"));
    };
    let rid = &sensor["request_id"];
    let id = rid.as_str()?;
    if candidate["sensor_count"] != 1
        || edge["event_id"] != format!("r51-main-{id}")
        || edge["observation_leg"] != "direct"
        || edge["ai_projection"] == true
        || audit["source_instance"] != "aws-r47"
        || audit["peer_ip"] != "127.0.0.1"
        || edge["direct_witness_digest"] != digest
        || sensor["suricata_origin"]["network_src_ip"] != "127.77.0.1"
        || sensor["dest_ip"] != "127.0.0.1" || sensor["dest_port"] != 18081
    {
        return Some(state("CONFLICT", "DIRECT_PROVENANCE_MISMATCH"));
    }
    let (Some(edge), Some(audit)) = (
        project_request_source(edge,rid,"NGINX"),
        project_request_source(audit,rid,"STUDENT_AUDIT")
    ) else {
        return Some(state("UNVERIFIED", "INVALID_DIRECT_SOURCE"));
    };
    let Some(client) = observed_client(&edge["client_ip"]).filter(|addr| match addr {
        IpAddr::V4(addr) => !addr.is_link_local() && !addr.is_broadcast(),
        IpAddr::V6(addr) => addr.to_ipv4_mapped().map_or_else(
            || !addr.is_unicast_link_local(), |v4| !v4.is_link_local() && !v4.is_broadcast()
        ),
    }) else {
        return Some(state("MISSING", "DIRECT_CLIENT_IP_MISSING"));
    };
    if audit["client_ip"] != edge["client_ip"]
        || ["http_method","status_code"].iter().any(|key| {
            sensor[*key].is_null() || sensor[*key] != edge[*key] || sensor[*key] != audit[*key]
        })
    {
        return Some(state("CONFLICT", "DIRECT_HTTP_OR_CLIENT_MISMATCH"));
    }
    Some(json!({
        "status":"VERIFIED","basis":"DIRECT_EDGE_WITNESS_AND_AUDIT",
        "scope":"INVESTIGATION_ONLY","prevention_eligible":false,"request_id":rid,
        "client_ip":client,"edge":edge,"audit":audit,
        "flow_id":local["flow_id"],"tx_id":local["transaction_id_text"],
        "hybrid":candidate["hybrid"],"ai_status":"OUTSIDE_SIGNED_SCOPE",
    }))
}

/// Expose an exact observation within one sensor. This is separate from signed request proof.
pub fn sensor_http(detail: &Value, native: Option<&Value>) -> Option<Value> {
    let link = &detail["link"];
    if detail["alert"]["source"] != "SURICATA" || link["basis"] != "SENSOR_TRANSACTION" {
        return None;
    }
    let state = |status, reason| json!({"status":status,"reason":reason,"scope":"SENSOR_ONLY"});
    let Some(rows) = detail["sensor_http_candidates"].as_array() else {
        return Some(state("MISSING", "NO_SENSOR_HTTP_IN_LOOKUP_WINDOW"));
    };
    let [row] = rows.as_slice() else {
        return Some(state("CONFLICT", "MULTIPLE_SENSOR_HTTP_RECORDS"));
    };
    let (Some(alert), Ok(http)) = (native, crate::events::canonical_evidence(row.clone())) else {
        return Some(state("UNVERIFIED", "INVALID_SENSOR_EVIDENCE"));
    };
    let identity = |record: &Value| {
        record["source_instance"] == detail["sensor_source_instance"]
            && record["flow_id"] == link["flow_id"]
            && record["suricata_origin"]["tx_id"] == link["tx_id"]
            && record["suricata_origin"]["post_proxy"] == true
            && record["suricata_origin"]["interface"] == "lo"
            && record["transport"] == "TCP"
    };
    let socket = |record: &Value| [
        record["suricata_origin"]["network_src_ip"].clone(),record["src_port"].clone(),
        record["dest_ip"].clone(),record["dest_port"].clone(),
    ];
    let observed = socket(&http);
    let [src, sp, dst, dp] = socket(alert);
    if !identity(alert) || !identity(&http) || http["source"] != "SURICATA"
        || http["event_type"] != "http_request"
        || observed.iter().any(Value::is_null)
        || (observed != [src.clone(),sp.clone(),dst.clone(),dp.clone()] && observed != [dst,dp,src,sp])
    {
        return Some(state("CONFLICT", "DISAGREEING_SENSOR_IDENTITY"));
    }
    let leg = match http["observation_leg"].as_str() {
        Some(leg @ ("direct" | "signed")) => leg,
        _ => return Some(state("UNVERIFIED", "SENSOR_OBSERVATION_LEG_UNRECORDED")),
    };
    let (scope, reason) = if leg == "direct" {
        ("OUTSIDE_OBSERVATION_SCOPE", "DIRECT_LEG_HAS_NO_SIGNED_PROOF")
    } else if detail["linked_request_evidence"]["status"] == "VERIFIED" {
        ("VERIFIED", "SIGNED_REQUEST_TRANSACTION")
    } else if detail["linked_request_evidence"]["status"] == "CONFLICT"
        || detail["lua_shadow"]["status"] == "MISMATCHED"
    {
        ("CONFLICT", "DISAGREEING_CLIENT_EVIDENCE")
    } else {
        ("UNVERIFIED", "SIGNED_PROOF_REQUIRED")
    };
    Some(json!({
        "status":"OBSERVED","basis":"SENSOR_TRANSACTION","scope":"SENSOR_ONLY",
        "provenance":"POST_TLS_HTTP_SIDECAR","observation_leg":leg,"cross_source_status":scope,
        "cross_source_reason":reason,
        "source_instance":http["source_instance"],"event_id":http["event_id"],
        "flow_id":link["flow_id"],"transaction_id_text":link["transaction_id_text"],
        "http_method":http["http_method"],"status_code":http["status_code"],
        "uri_path":if leg=="signed" {&http["uri_path"]}else{&Value::Null},
        "uri_status":if leg=="direct" {"REDACTED_BY_POLICY"} else if http["uri_path"].is_null() {"MISSING"} else {"OBSERVED"},
        "sensor_http":http["sensor_http"],
        "metadata_status":if http["sensor_http"].is_null() {"NOT_RETAINED_IN_LEGACY_NORMALIZATION"} else {"OBSERVED"}
    }))
}

/// Keep the persisted episode subject separate from the request that opened it.
pub fn student_audit_group(
    detail: &Value,
    detection: Option<&Value>,
    linked: Option<&Value>,
    network: &Value,
) -> Option<Value> {
    let alert = &detail["alert"];
    let evidence = detection?;
    let code = alert["rule_code"].as_str()?;
    if alert["source"] != "STUDENT_AUDIT" || evidence["rule_code"] != code
        || !crate::application_detection::RULES.iter().any(|rule| rule.code == code)
        || network["canonical_scope"] != "TRIGGER_REQUEST"
    {
        return None;
    }

    let actor = code == "APP-1012";
    let subject_ip = if !actor && network["status"] == "OBSERVED"
        && network["basis"] == "SOURCE_REPORTED_ADDRESS"
    {
        observed_client(&alert["src_ip"]).filter(|candidate| {
            ip(&network["observed_client_ip"]) == Some(*candidate)
                && ip(&network["peer_ip"]) != Some(*candidate)
                && ip(&network["proxy_ip"]) != Some(*candidate)
        })
    } else {
        None
    };

    let link = &detail["link"];
    let request_id = link["request_id"].as_str().filter(|_| link["basis"] == "REQUEST_ID");
    let trigger = linked.filter(|row| {
        request_id.is_some() && row["request_id"].as_str() == request_id
            && row["source"] == "STUDENT_AUDIT" && row["event_type"] == "http_request"
    }).map(|row| json!({
        "request_id": row["request_id"], "event_id": row["event_id"],
        "timestamp": row["timestamp"], "source_instance": row["source_instance"],
        "http_method": row["http_method"], "uri_path": row["uri_path"],
        "status_code": row["status_code"], "role": row["role"], "outcome": row["outcome"],
        "provenance": "DETECTOR_ALERT_LINK_AND_UNIQUE_AUDIT_EVENT",
    }));
    Some(json!({
        "subject_scope": if actor {"ACTOR_GROUP"} else {"IP_GROUP"},
        "subject_ip": subject_ip,
        "subject_status": if subject_ip.is_some() {"OBSERVED"} else {"UNAVAILABLE"},
        "subject_provenance": if subject_ip.is_some() {Some("STORED_ALERT_GROUP_ADDRESS")} else {None},
        "prevention_eligible": false,
        "trigger_reason": if trigger.is_some() {None}
            else if request_id.is_some() {Some("NO_UNIQUE_AUDIT_TRIGGER_EVENT")}
            else {Some("NO_TRIGGER_REQUEST_LINK")},
        "trigger": trigger,
    }))
}

#[cfg(test)]
#[test]
fn student_group_subject_is_independent_of_trigger_and_proxy_addresses() {
    let alert = json!({"alert":{"source":"STUDENT_AUDIT","rule_code":"APP-1005","src_ip":"192.0.2.10"},
        "link":{"basis":"REQUEST_ID","request_id":"fixture-id"}});
    let detection = json!({"rule_code":"APP-1005","window_seconds":60});
    let trigger = json!({"request_id":"fixture-id","source":"STUDENT_AUDIT","event_type":"http_request",
        "client_ip":"192.0.2.99","peer_ip":"127.0.0.1","role":"STAFF"});
    let mut network = json!({"canonical_scope":"TRIGGER_REQUEST","status":"OBSERVED",
        "basis":"SOURCE_REPORTED_ADDRESS","observed_client_ip":"192.0.2.10"});
    let projected = student_audit_group(&alert, Some(&detection), Some(&trigger), &network).unwrap();
    assert_eq!(projected["subject_ip"], "192.0.2.10");
    assert_eq!(projected["trigger"]["role"], "STAFF");
    assert!(projected["trigger"]["client_ip"].is_null());
    assert_eq!(projected["prevention_eligible"], false);
    network["peer_ip"] = json!("192.0.2.10");
    let projected = student_audit_group(&alert, Some(&detection), Some(&trigger), &network).unwrap();
    assert!(projected["subject_ip"].is_null());
    let mut missing = alert;
    missing["alert"]["src_ip"] = Value::Null;
    network["peer_ip"] = Value::Null;
    let projected = student_audit_group(&missing, Some(&detection), Some(&trigger), &network).unwrap();
    assert!(projected["subject_ip"].is_null());
}

pub fn network(detail: &Value, normalized: Option<&Value>) -> Value {
    let a = &detail["alert"];
    let n = normalized.unwrap_or(&Value::Null);
    let sensor = a["source"] == "SURICATA";
    let actor_group = a["source"] == "STUDENT_AUDIT" && a["rule_code"] == "APP-1012";
    let origin = &n["suricata_origin"];
    let context = detail["link"]["basis"] == "FLOW_CONTEXT";
    let direct_sensor = sensor && detail["sensor_http_observation"]["observation_leg"] == "direct";
    let mut exact = detail["suricata_http"]
        .as_array()
        .into_iter()
        .flatten()
        .filter(|row| {
            row["basis"] == "SENSOR_TRANSACTION" && row["correlation_status"] == "MATCHED"
        });
    let tx = exact.next();
    let unique = tx.filter(|_| exact.next().is_none());
    let native = if sensor
        && detail["link"]["basis"] == "SENSOR_TRANSACTION"
        && a["client_ip_verified"] == true
        && origin["client_ip_verified"] == true
        && origin["tx_id"].is_number()
        && detail["link"]["tx_id"] == origin["tx_id"]
    {
        observed_client(&a["client_ip"])
    } else {
        None
    };
    let proof = &detail["linked_request_evidence"];
    let single_event = a["source"] == "NGINX" || a["source"] == "STUDENT_AUDIT";
    let stored = a["evidence"]
        .as_str()
        .and_then(|raw| serde_json::from_str::<Value>(raw).ok());
    let canonical = stored.as_ref().is_some_and(|v| {
        v["schema_version"] == "1.0" && v["event_id"].is_string() && v["event_id"] == n["event_id"]
    });
    let aggregate = stored
        .as_ref()
        .is_some_and(|v| !v["event_count"].is_null() || !v["window_seconds"].is_null());
    let event_bound = canonical
        && single_event
        && n["schema_version"] == "1.0"
        && n["request_id"].is_string()
        && n["request_id"] == proof["request_id"]
        && n["event_id"]
            == proof[if a["source"] == "NGINX" {
                "edge"
            } else {
                "audit"
            }]["event_id"];
    let observed = if sensor || actor_group {
        None
    } else {
        observed_client(&a["src_ip"])
    };
    let request_ip = if event_bound && proof["status"] == "VERIFIED" {
        observed_client(&proof["edge"]["client_ip"])
    } else {
        None
    };
    let sensor_tx = sensor && detail["link"]["basis"] == "SENSOR_TRANSACTION";
    let signed_client = if sensor_tx && proof["status"] == "VERIFIED" {
        observed_client(&proof["edge"]["client_ip"])
    } else {
        None
    };
    let legacy_client = unique.and_then(|row| observed_client(&row["client_ip"]));
    let bound = signed_client;
    let conflict = native
        .zip(bound.or(legacy_client))
        .is_some_and(|(a, b)| a != b)
        || bound.zip(legacy_client).is_some_and(|(a, b)| a != b)
        || (sensor_tx && proof["status"] == "CONFLICT")
        || (event_bound && proof["status"] == "CONFLICT")
        || observed.zip(request_ip).is_some_and(|(a, b)| a != b)
        || detail["request_analysis"]["correlation"]["status"] == "AMBIGUOUS"
        || detail["lua_shadow"]["status"] == "MISMATCHED";
    let verified = if context || conflict || actor_group || direct_sensor {
        None
    } else if sensor {
        native.or(bound)
    } else {
        request_ip.filter(|ip| Some(*ip) == observed)
    };
    let (status, basis) = if actor_group {
        ("NOT_APPLICABLE", "ACTOR_GROUP")
    } else if conflict {
        ("CONFLICT", "DISAGREEING_CLIENT_EVIDENCE")
    } else if context {
        ("NOT_APPLICABLE", "FLOW_CONTEXT")
    } else if verified.is_some() {
        (
            "VERIFIED",
            if bound.is_some() || request_ip.is_some() {
                "SIGNED_REQUEST_TRANSACTION"
            } else {
                "TRUSTED_SENSOR_TRANSACTION"
            },
        )
    } else if observed.is_some() {
        ("OBSERVED", "SOURCE_REPORTED_ADDRESS")
    } else if direct_sensor {
        ("UNVERIFIED", "DIRECT_LEG_HAS_NO_SIGNED_PROOF")
    } else {
        ("UNAVAILABLE", "INSUFFICIENT_EVIDENCE")
    };
    let peer = ip(&n["peer_ip"]);
    let network = ip(&a["network_src_ip"])
        .or_else(|| ip(&origin["network_src_ip"]))
        .or_else(|| {
            if matches!(a["source"].as_str(), Some("NGINX" | "STUDENT_AUDIT")) && !aggregate {
                peer
            } else {
                None
            }
        });
    let mut result = json!({"client_ip":verified.or(observed),"observed_client_ip":observed,
      "verified_client_ip":verified,"network_source_ip":network,"network_destination_ip":a.get("dest_ip").filter(|v|!v.is_null()).unwrap_or(&n["dest_ip"]),
      "source_port":n["src_port"],"destination_port":n["dest_port"],"protocol":a["proto"],
      "interface":origin["interface"],"peer_ip":peer,
      "proxy_ip":if native.is_some() && !conflict && origin["post_proxy"]==true {network}else{None},
      "observation_point":a["source"],"status":status,"basis":basis,
      "canonical_scope":if aggregate {"TRIGGER_REQUEST"}else{"ALERT_EVENT"}});
    let mut states = json!({});
    for key in [
        "client_ip",
        "observed_client_ip",
        "verified_client_ip",
        "network_source_ip",
        "network_destination_ip",
        "source_port",
        "destination_port",
        "protocol",
        "interface",
        "peer_ip",
        "proxy_ip",
    ] {
        let client = matches!(
            key,
            "client_ip" | "verified_client_ip" | "observed_client_ip"
        );
        let (state, reason) = if key == "verified_client_ip" && conflict {
            ("CONFLICT", basis)
        } else if !result[key].is_null() {
            if client && verified.is_some() && key != "observed_client_ip" {
                ("VERIFIED", basis)
            } else {
                ("OBSERVED", "SOURCE_RECORD")
            }
        } else if (client && (context || actor_group)) || (sensor && key == "peer_ip") {
            ("NOT_APPLICABLE", "OUTSIDE_OBSERVATION_ROLE")
        } else if key == "verified_client_ip" {
            (
                "UNVERIFIED",
                if aggregate {
                    "AGGREGATE_SUBJECT"
                } else if direct_sensor {
                    "DIRECT_LEG_HAS_NO_SIGNED_PROOF"
                } else {
                    "NO_EXACT_CLIENT_PROOF"
                },
            )
        } else if key == "proxy_ip" {
            (
                if context {
                    "NOT_APPLICABLE"
                } else {
                    "UNAVAILABLE"
                },
                "NO_PROXY_ROLE_EVIDENCE",
            )
        } else if !n.is_null()
            && !sensor
            && matches!(
                key,
                "interface"
                    | "network_source_ip"
                    | "network_destination_ip"
                    | "source_port"
                    | "destination_port"
                    | "peer_ip"
            )
        {
            ("NOT_COLLECTED", "ABSENT_IN_SOURCE_CONTRACT_OR_RECORD")
        } else {
            ("UNAVAILABLE", "NO_RETAINED_VALUE")
        };
        states[key] = json!({"status":state,"reason":reason});
    }
    result["fields"] = states;
    result
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn p03_flow_context_and_internal_peers_stay_unattributed() {
        let mut d = json!({"alert":{"source":"SURICATA","client_ip_verified":true,"client_ip":"192.0.2.3","network_src_ip":"127.0.0.1"},"link":{"basis":"FLOW_CONTEXT","tx_id":1},"suricata_http":[{"basis":"FLOW_CONTEXT","client_ip":"192.0.2.3","correlation_status":"MATCHED"}]});
        assert_eq!(network(&d, None)["status"], "NOT_APPLICABLE");
        d["link"]["basis"] = json!("SENSOR_TRANSACTION");
        d["suricata_http"][0]["basis"] = json!("SENSOR_TRANSACTION");
        assert!(network(&d, None)["verified_client_ip"].is_null());
        d["linked_request_evidence"] =
            json!({"status":"VERIFIED","edge":{"client_ip":"192.0.2.3"}});
        assert_eq!(network(&d, None)["verified_client_ip"], "192.0.2.3");
        d["suricata_http"][0]["client_ip"] = json!("192.0.2.4");
        let native = json!({"suricata_origin":{"tx_id":1,"client_ip_verified":true}});
        assert_eq!(network(&d, Some(&native))["status"], "CONFLICT");
        for addr in ["127.0.0.1", "::1", "::ffff:127.0.0.1"] {
            let local = json!({"alert":{"source":"STUDENT_AUDIT","src_ip":addr}});
            assert!(network(&local, None)["client_ip"].is_null());
        }
    }
}
