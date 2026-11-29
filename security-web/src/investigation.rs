//! Metadata for authenticated investigation views. No action target is inferred here.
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
pub fn network(detail: &Value, normalized: Option<&Value>) -> Value {
    let a = &detail["alert"];
    let n = normalized.unwrap_or(&Value::Null);
    let sensor = a["source"] == "SURICATA";
    let actor_group = a["source"] == "STUDENT_AUDIT" && a["rule_code"] == "APP-1012";
    let origin = &n["suricata_origin"];
    let context = detail["link"]["basis"] == "FLOW_CONTEXT";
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
        && !context
        && a["client_ip_verified"] == true
        && origin["client_ip_verified"] == true
        && origin["tx_id"].is_number()
        && detail["link"]["tx_id"] == origin["tx_id"]
    {
        observed_client(&a["client_ip"])
    } else {
        None
    };
    let bound = unique.and_then(|row| observed_client(&row["client_ip"]));
    let conflict = native.zip(bound).is_some_and(|(a, b)| a != b);
    let verified = if context || conflict || !sensor {
        None
    } else {
        native.or(bound)
    };
    let observed = if sensor || actor_group {
        None
    } else {
        observed_client(&a["src_ip"])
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
            if bound.is_some() {
                "SIGNED_REQUEST_TRANSACTION"
            } else {
                "TRUSTED_SENSOR_TRANSACTION"
            },
        )
    } else if observed.is_some() {
        ("OBSERVED", "SOURCE_REPORTED_ADDRESS")
    } else {
        ("UNAVAILABLE", "INSUFFICIENT_EVIDENCE")
    };
    let network = ip(&a["network_src_ip"]).or_else(|| ip(&origin["network_src_ip"]));
    json!({"client_ip":verified.or(observed),"verified_client_ip":verified,"network_source_ip":network,
      "network_destination_ip":a["dest_ip"],"source_port":n["src_port"],"destination_port":n["dest_port"],
      "protocol":a["proto"],"interface":origin["interface"],"peer_ip":n["peer_ip"],
      "proxy_ip":if native.is_some() && origin["post_proxy"]==true {network}else{None},"observation_point":a["source"],
      "status":status,"basis":basis})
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
