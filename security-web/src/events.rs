//! Canonical Event Schema 1.0. The matching language-neutral contract lives in contracts/.
use crate::detection::{self, Detection};
use crate::*;
use serde_json::Value;

pub const SCHEMA_VERSION: &str = "1.0";
pub const MAX_TARGET_CHARS: usize = 8192;

#[derive(Clone, Debug, Default, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct FlowFeatures {
    pub duration_seconds: Option<f64>,
    pub bytes_to_server: Option<u64>,
    pub bytes_to_client: Option<u64>,
    pub packets_to_server: Option<u64>,
    pub packets_to_client: Option<u64>,
    pub state: Option<String>,
}

#[derive(Clone, Debug, Default, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct QueryFeatures {
    pub length: u64,
    pub parameter_count: u64,
    pub percent_count: u64,
    pub quote_count: u64,
    pub operator_count: u64,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct SecuritySignals {
    pub reasons: Vec<String>,
    pub account_hmac: Option<String>,
    pub object_hmac: Option<String>,
    pub forbidden_fields: Vec<String>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(rename_all = "SCREAMING_SNAKE_CASE")]
pub enum SensorMedia {
    Json,
    Form,
    Multipart,
    Xml,
    OtherOrAbsent,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct SensorHttp {
    pub query_present: Option<bool>,
    pub request_media_type: Option<SensorMedia>,
    pub response_media_type: Option<SensorMedia>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct CanonicalEvent {
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub suricata_origin: Option<crate::suricata_origin::Origin>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub sensor_http: Option<SensorHttp>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub sensor_rule_revision: Option<u32>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub direct_witness_digest: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub security: Option<SecuritySignals>,
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    pub ai_projection: bool,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub observation_leg: Option<String>,
    pub schema_version: String,
    pub event_id: String,
    pub source: String,
    pub source_instance: String,
    pub timestamp: DateTime<Utc>,
    pub request_id: Option<String>,
    #[serde(default)]
    pub client_ip: Option<IpAddr>,
    #[serde(default)]
    pub peer_ip: Option<IpAddr>,
    pub user_id: Option<String>,
    pub username: Option<String>,
    pub role: Option<String>,
    pub session_hmac: Option<String>,
    pub http_method: Option<String>,
    pub uri_path: Option<String>,
    pub query_string: Option<String>,
    pub status_code: Option<u16>,
    pub latency_ms: Option<f64>,
    pub user_agent: Option<String>,
    pub event_type: String,
    pub outcome: String,
    #[serde(default)]
    pub dest_ip: Option<IpAddr>,
    #[serde(default)]
    pub src_port: Option<u16>,
    #[serde(default)]
    pub dest_port: Option<u16>,
    #[serde(default)]
    pub transport: Option<String>,
    #[serde(default)]
    pub flow_id: Option<String>,
    #[serde(default)]
    pub request_bytes: Option<u64>,
    #[serde(default)]
    pub response_bytes: Option<u64>,
    #[serde(default)]
    pub flow: Option<FlowFeatures>,
    #[serde(default)]
    pub query_features: Option<QueryFeatures>,
    pub redacted: bool,
    pub truncated: bool,
}

impl CanonicalEvent {
    pub fn new(source: &str, timestamp: DateTime<Utc>) -> Self {
        Self {
            suricata_origin: None,
            sensor_http: None,
            sensor_rule_revision: None,
            direct_witness_digest: None,
            security: None,
            ai_projection: false,
            observation_leg: None,
            schema_version: SCHEMA_VERSION.into(),
            event_id: String::new(),
            source: source.into(),
            source_instance: "local".into(),
            timestamp,
            request_id: None,
            client_ip: None,
            peer_ip: None,
            user_id: None,
            username: None,
            role: None,
            session_hmac: None,
            http_method: None,
            uri_path: None,
            query_string: None,
            status_code: None,
            latency_ms: None,
            user_agent: None,
            event_type: "http_request".into(),
            outcome: "unknown".into(),
            dest_ip: None,
            src_port: None,
            dest_port: None,
            transport: None,
            flow_id: None,
            request_bytes: None,
            response_bytes: None,
            flow: None,
            query_features: None,
            redacted: false,
            truncated: false,
        }
    }

    pub fn validate(&self) -> Result<()> {
        anyhow::ensure!(
            self.schema_version == SCHEMA_VERSION,
            "Unsupported schema version"
        );
        anyhow::ensure!(
            matches!(self.source.as_str(), "STUDENT_AUDIT" | "NGINX" | "SURICATA"),
            "Invalid source"
        );
        anyhow::ensure!(
            self.suricata_origin.is_none() || self.source == "SURICATA",
            "Suricata origin is source-specific"
        );
        anyhow::ensure!(
            self.direct_witness_digest.as_deref().is_none_or(|digest| {
                valid_direct_digest(digest)
                    && matches!(self.source.as_str(), "NGINX" | "SURICATA")
                    && self.event_type == "http_request"
                    && self.observation_leg.as_deref() == Some("direct")
                    && self.request_id.is_some()
                    && !self.ai_projection
            }),
            "Invalid direct witness scope"
        );
        anyhow::ensure!(
            (self.sensor_http.is_none()
                || (self.source == "SURICATA" && self.event_type == "http_request"
                    && self.observation_leg.is_some()))
                && (self.sensor_rule_revision.is_none()
                    || (self.source == "SURICATA" && self.event_type == "alert")),
            "Invalid sensor metadata scope"
        );
        for id in [&self.event_id, &self.source_instance] {
            anyhow::ensure!(
                !id.is_empty()
                    && id.len() <= 128
                    && id
                        .bytes()
                        .all(|b| b.is_ascii_alphanumeric() || b"._:-".contains(&b)),
                "Invalid event identity"
            );
        }
        anyhow::ensure!(
            self.observation_leg
                .as_deref()
                .is_none_or(|x| match x {
                    "signed" | "direct" => matches!(self.source.as_str(), "NGINX" | "SURICATA"),
                    "edge_non_api" => self.source == "NGINX"
                        && self.event_type == "http_request" && !self.ai_projection,
                    _ => false,
                }),
            "Invalid observation leg"
        );
        if let Some(id) = &self.request_id {
            anyhow::ensure!(valid_request_id(id), "Invalid request ID");
        }
        if let Some(security) = &self.security {
            anyhow::ensure!(
                self.source == "STUDENT_AUDIT" && self.event_type == "http_request",
                "Security signals require Student audit"
            );
            anyhow::ensure!(
                security
                    .reasons
                    .iter()
                    .collect::<std::collections::HashSet<_>>()
                    .len()
                    == security.reasons.len()
                    && !security.reasons.is_empty()
                    && security.reasons.len() <= 10
                    && security.reasons.iter().all(|r| matches!(
                        r.as_str(),
                        "LOGIN_FAILED"
                            | "OBJECT_ACCESS_DENIED"
                            | "MASS_ASSIGNMENT"
                            | "PRIVILEGE_DENIED"
                            | "INVALID_SESSION"
                            | "SESSION_REVOKED"
                            | "WORKFLOW_DENIED"
                            | "RATE_LIMITED"
                            | "CSRF_INVALID"
                            | "RECOVERY_TOKEN_INVALID"
                    )),
                "Invalid security reason"
            );
            anyhow::ensure!(
                security
                    .forbidden_fields
                    .iter()
                    .collect::<std::collections::HashSet<_>>()
                    .len()
                    == security.forbidden_fields.len()
                    && security.forbidden_fields.len() <= 7
                    && security.forbidden_fields.iter().all(|f| matches!(
                        f.as_str(),
                        "role"
                            | "isAdmin"
                            | "ownerId"
                            | "userId"
                            | "studentId"
                            | "authorities"
                            | "permissions"
                    )),
                "Invalid forbidden field"
            );
        }
        for value in [
            self.user_id.as_deref(),
            self.username.as_deref(),
            self.session_hmac.as_deref(),
            self.security
                .as_ref()
                .and_then(|s| s.account_hmac.as_deref()),
            self.security
                .as_ref()
                .and_then(|s| s.object_hmac.as_deref()),
        ]
        .into_iter()
        .flatten()
        {
            anyhow::ensure!(valid_hmac(value), "Identity must be an HMAC pseudonym");
        }
        anyhow::ensure!(
            self.role
                .as_deref()
                .is_none_or(|r| matches!(r, "ADMIN" | "STAFF" | "STUDENT" | "ANONYMOUS")),
            "Invalid role"
        );
        anyhow::ensure!(
            self.status_code.is_none_or(|s| (100..=599).contains(&s)),
            "Invalid HTTP status"
        );
        anyhow::ensure!(
            self.latency_ms.is_none_or(|n| n.is_finite() && n >= 0.0),
            "Invalid latency"
        );
        anyhow::ensure!(
            matches!(self.outcome.as_str(), "success" | "failure" | "unknown"),
            "Invalid outcome"
        );
        anyhow::ensure!(
            matches!(
                self.event_type.as_str(),
                "http_request" | "flow" | "alert" | "dns" | "tls" | "other"
            ),
            "Invalid event type"
        );
        if let Some(flow) = &self.flow {
            anyhow::ensure!(
                flow.duration_seconds
                    .is_none_or(|n| n.is_finite() && n >= 0.0),
                "Invalid flow duration"
            );
        }
        Ok(())
    }

    /// Reapply the privacy boundary when displaying stored observations. This
    /// protects against legacy/manual rows without exposing arbitrary JSON.
    pub fn display_view(mut self) -> Result<Self> {
        self.validate()?;
        self.direct_witness_digest = None;
        if self.source == "SURICATA" && self.observation_leg.as_deref() == Some("direct") {
            self.request_id = None;
        }
        let target = self.uri_path.as_ref().map(|path| match &self.query_string {
            Some(query) => format!("{path}?{query}"),
            None => path.clone(),
        });
        if target.is_none() && self.query_string.is_some() {
            self.query_string = Some("[REDACTED]".into());
            self.redacted = true;
        }
        self.sanitize(target.as_deref());
        Ok(self)
    }

    fn sanitize(&mut self, target: Option<&str>) {
        if let Some(target) = target {
            self.truncated |= target.chars().count() > MAX_TARGET_CHARS;
            let (path, query, redacted) = detection::redact_target(target);
            self.uri_path = Some(path);
            self.query_string = query;
            self.redacted |= redacted;
        }
        if let Some(ua) = &self.user_agent {
            let clean = detection::redact_text(ua, 1024);
            self.truncated |= ua.chars().count() > 1024;
            self.redacted |= &clean != ua;
            self.user_agent = Some(clean);
        }
        if let Some(method) = &self.http_method {
            let safe = if matches!(
                method.as_str(),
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
            ) {
                method.clone()
            } else {
                "OTHER".into()
            };
            self.redacted |= safe != *method;
            self.http_method = Some(safe);
        }
        if let Some(flow) = &mut self.flow {
            flow.state = flow.state.as_ref().map(|s| {
                if matches!(s.as_str(), "new" | "established" | "closed" | "bypassed") {
                    s.clone()
                } else {
                    "unknown".into()
                }
            });
        }
        self.transport = self.transport.as_ref().map(|s| {
            if matches!(
                s.as_str(),
                "HTTP" | "HTTP2" | "TCP" | "UDP" | "ICMP" | "ICMPv6" | "SCTP" | "TLS"
            ) {
                s.clone()
            } else {
                "UNKNOWN".into()
            }
        });
        self.flow_id = self
            .flow_id
            .as_ref()
            .filter(|s| {
                s.len() <= 128
                    && s.bytes()
                        .all(|b| b.is_ascii_alphanumeric() || b"._:-".contains(&b))
            })
            .cloned();
    }
}

pub fn valid_request_id(id: &str) -> bool {
    !id.is_empty()
        && id.len() <= 128
        && id
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b"._:-".contains(&b))
}

fn valid_direct_digest(value: &str) -> bool {
    value.len() == 64
        && value.bytes().all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c))
}

pub struct NativeAlert {
    pub signature: String,
    pub category: Option<String>,
    pub severity: i16,
    pub sid: Option<u32>,
}

pub struct ParsedEvent {
    pub canonical: CanonicalEvent,
    pub detections: Vec<Detection>,
    pub native_alert: Option<NativeAlert>,
    pub sensor_tx_id: Option<i64>,
}

/// Validate the stored event and reapply display redaction without filling in absent keys.
pub fn canonical_evidence(mut stored: Value) -> Result<Value> {
    let event: CanonicalEvent = serde_json::from_value(stored.clone())?;
    let safe = serde_json::to_value(event.display_view()?)?;
    redact_canonical_values(&mut stored, &safe);
    let object = stored.as_object_mut().context("Canonical object required")?;
    object.remove("session_hmac");
    object.remove("direct_witness_digest");
    // Mixed-interface AWS acquisition used the capture profile flag on both legs.
    // Correct the investigation copy only when a pinned physical interface proves ingress.
    if operations::aws_staging()
        && let Ok(device) = env::var("AWS_MANUAL_WEB_INTERFACE")
    {
        project_ingress(&mut stored, &device);
    }
    Ok(stored)
}

fn project_ingress(row: &mut Value, device: &str) {
    if row["source"] == "SURICATA"
        && !device.is_empty()
        && device != "lo"
        && row["suricata_origin"]["interface"] == device
        && row["suricata_origin"]["post_proxy"] == true
    {
        row["suricata_origin"]["post_proxy"] = false.into();
    }
}

fn redact_canonical_values(stored: &mut Value, safe: &Value) {
    if let (Value::Object(stored), Value::Object(safe)) = (&mut *stored, safe) {
        for (key, value) in stored {
            if let Some(redacted) = safe.get(key) {
                redact_canonical_values(value, redacted);
            }
        }
    } else {
        *stored = safe.clone();
    }
}

pub fn alert_evidence(raw: &str, source: &str) -> Option<Value> {
    if source == "AI" {
        return crate::https_research::alert_evidence(raw);
    }
    if source == "AI_SHADOW" {
        return crate::ai_shadow::alert_evidence(raw);
    }
    let mut stored: Value = serde_json::from_str(raw).ok()?;
    if stored.get("schema_version").is_some() && stored["source"] == source {
        return canonical_evidence(stored).ok();
    }
    // Only generated detector summaries are eligible. Older untyped payloads
    // cannot be safely republished as raw evidence.
    let code = stored["rule_code"].as_str()?;
    let trusted = match source {
        "STUDENT_AUDIT" | "APPLICATION" => crate::application_detection::RULES
            .iter()
            .any(|rule| rule.code == code),
        "NGINX" => crate::nginx_detection::RULES
            .iter()
            .any(|rule| rule.0 == code),
        _ => false,
    };
    if !trusted {
        return None;
    }
    redact_detection_values("", &mut stored);
    Some(stored)
}

fn redact_detection_values(key: &str, value: &mut Value) {
    match value {
        Value::Object(fields) => {
            fields.retain(|name, child| {
                let key: String = name
                    .bytes()
                    .filter(u8::is_ascii_alphanumeric)
                    .map(|c| char::from(c.to_ascii_lowercase()))
                    .collect();
                if [
                    "password",
                    "passwd",
                    "credential",
                    "secret",
                    "token",
                    "authorization",
                    "cookie",
                    "apikey",
                    "sessionid",
                    "sessionkey",
                    "sessionhmac",
                ]
                .iter()
                .any(|pattern| key.contains(pattern))
                    || matches!(
                        key.as_str(),
                        "raw"
                            | "rawevidence"
                            | "rawrequest"
                            | "rawresponse"
                            | "payload"
                            | "body"
                            | "requestbody"
                            | "responsebody"
                            | "headers"
                            | "requestheaders"
                            | "responseheaders"
                            | "rawheaders"
                    )
                {
                    return false;
                }
                redact_detection_values(name, child);
                true
            });
        }
        Value::Array(items) => {
            for item in items {
                redact_detection_values(key, item);
            }
        }
        Value::String(s) => {
            if matches!(key, "subject" | "subject_hmac_or_ip") && valid_hmac(s) {
                *value = Value::Null;
            } else if matches!(key, "uri_path" | "group_endpoint" | "endpoints")
                && s.starts_with('/')
            {
                *s = detection::redact_target(s).0;
            } else if matches!(key, "subject_hmac_or_ip" | "subject")
                && s != "proxy"
                && s.parse::<IpAddr>().is_err()
                && !valid_hmac(s)
            {
                *value = Value::Null;
            } else if matches!(
                key,
                "user_id" | "username" | "session_hmac" | "account_hmac" | "object_hmac"
            ) && !valid_hmac(s)
            {
                *value = Value::Null;
            } else if !matches!(
                key,
                "uri_path"
                    | "group_endpoint"
                    | "endpoints"
                    | "subject_hmac_or_ip"
                    | "subject"
                    | "user_id"
                    | "username"
                    | "session_hmac"
                    | "account_hmac"
                    | "object_hmac"
                    | "query_string"
                    | "user_agent"
                    | "source"
                    | "source_instance"
                    | "request_id"
                    | "rule_code"
                    | "first_seen"
                    | "last_seen"
                    | "action_mode"
                    | "security_reasons"
                    | "http_methods"
                    | "http_method"
                    | "reason"
                    | "role"
                    | "outcome"
                    | "scope"
                    | "subject_kind"
                    | "grouping"
                    | "roles"
                    | "methods"
                    | "statuses"
                    | "forbidden_fields"
                    | "recommended_action"
                    | "severity_reason"
                    | "rule_name"
                    | "last_request_id"
            ) {
                *value = Value::Null;
            } else if key == "query_string" {
                *s = "[REDACTED]".into();
            } else if key == "user_agent" {
                *s = detection::redact_text(s, 1024);
            }
        }
        _ => {}
    }
}

fn valid_hmac(value: &str) -> bool {
    value.strip_prefix("hmac-sha256:").is_some_and(|id| {
        id.len() == 64
            && id
                .bytes()
                .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
    })
}

fn text(value: &Value, key: &str) -> Option<String> {
    value.get(key)?.as_str().map(str::to_owned)
}
fn ip(value: &Value, key: &str) -> Result<Option<IpAddr>> {
    value
        .get(key)
        .filter(|v| !v.is_null())
        .map(|v| {
            v.as_str()
                .context("IP must be text")?
                .parse()
                .context("Invalid IP")
        })
        .transpose()
}
fn socket_port(value: &Value) -> Result<Option<u16>> {
    if value.is_null() || value == "" || value == "-" {
        return Ok(None);
    }
    let port = value
        .as_u64()
        .or_else(|| value.as_str()?.parse().ok())
        .context("Invalid socket port")?;
    Ok(Some(u16::try_from(port)?))
}

fn status(value: &Value) -> Result<Option<u16>> {
    let raw = value.get("status_code").or_else(|| value.get("status"));
    raw.filter(|v| !v.is_null())
        .map(|v| {
            let n = v
                .as_u64()
                .or_else(|| v.as_str()?.parse().ok())
                .context("Invalid HTTP status")?;
            anyhow::ensure!((100..=599).contains(&n), "Invalid HTTP status");
            Ok(n as u16)
        })
        .transpose()
}
fn outcome(status: Option<u16>) -> String {
    match status {
        Some(s) if s >= 400 => "failure",
        Some(_) => "success",
        None => "unknown",
    }
    .into()
}
fn timestamp(raw: &str) -> Result<DateTime<Utc>> {
    DateTime::parse_from_rfc3339(raw)
        .or_else(|_| DateTime::parse_from_str(raw, "%Y-%m-%dT%H:%M:%S%.f%z"))
        .map(|t| t.with_timezone(&Utc))
        .context("Invalid timestamp")
}
fn query_features(target: &str) -> Option<QueryFeatures> {
    let query = target
        .split_once('?')?
        .1
        .split('#')
        .next()
        .unwrap_or_default();
    Some(QueryFeatures {
        length: query.len() as u64,
        parameter_count: query.split(['&', ';']).filter(|p| !p.is_empty()).count() as u64,
        percent_count: query.bytes().filter(|b| *b == b'%').count() as u64,
        quote_count: query.bytes().filter(|b| b"'\"".contains(b)).count() as u64,
        operator_count: query.bytes().filter(|b| b";|&`$".contains(b)).count() as u64,
    })
}

#[cfg(test)]
pub fn parse(source: &str, line: &str) -> Result<ParsedEvent> {
    parse_with_origin(source, line, &crate::suricata_origin::Policy::default())
}

pub fn parse_with_origin(
    source: &str,
    line: &str,
    policy: &crate::suricata_origin::Policy,
) -> Result<ParsedEvent> {
    let mut event;
    let mut detect_request = source != "SURICATA";
    let mut target;
    let mut native_alert = None;
    let mut signals = None;
    let mut sensor_tx_id = None;
    match source {
        "STUDENT_AUDIT" => {
            event = serde_json::from_str::<CanonicalEvent>(line)
                .context("Invalid student audit JSONL")?;
            anyhow::ensure!(event.source == source, "Student source mismatch");
            event.validate()?;
            target = event
                .uri_path
                .as_ref()
                .map(|path| match &event.query_string {
                    Some(q) => format!("{path}?{q}"),
                    None => path.clone(),
                });
        }
        "NGINX" if line.trim_start().starts_with('{') => {
            let value: Value = serde_json::from_str(line).context("Invalid Nginx JSON")?;
            event = CanonicalEvent::new(
                source,
                timestamp(
                    value["timestamp"]
                        .as_str()
                        .context("Missing Nginx timestamp")?,
                )?,
            );
            event.client_ip = ip(&value, "client_ip")?;
            event.peer_ip = ip(&value, "peer_ip")?;
            event.dest_ip = ip(&value, "dest_ip")?;
            event.src_port = socket_port(&value["src_port"])?;
            event.dest_port = socket_port(&value["dest_port"])?;
            event.request_id = text(&value, "request_id").filter(|s| valid_request_id(s));
            // R51 logs exactly one main-request observation. A physical replay
            // after rotation must preserve its identity even at another offset.
            if let Some(id) = event.request_id.as_deref().filter(|id| {
                id.len() == 32
                    && id
                        .bytes()
                        .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
            }) {
                let stable = format!("r51-main-{id}");
                if value["event_id"].as_str() == Some(stable.as_str()) {
                    event.event_id = stable;
                    event.observation_leg = value["observation_leg"]
                        .as_str()
                        .filter(|v| matches!(*v, "direct" | "signed" | "edge_non_api"))
                        .map(str::to_owned);
                    if event.observation_leg.as_deref() == Some("direct") {
                        event.direct_witness_digest = text(&value, "direct_witness_digest")
                            .filter(|digest| valid_direct_digest(digest));
                    }
                    event.ai_projection = value["observation_leg"] == "signed"
                        && value["dispatch"].as_str().is_some_and(|stamp| {
                            stamp.split_once('.').is_some_and(|(seconds, millis)| {
                                (1..=12).contains(&seconds.len())
                                    && millis.len() == 3
                                    && seconds
                                        .bytes()
                                        .chain(millis.bytes())
                                        .all(|c| c.is_ascii_digit())
                            })
                        });
                }
            }
            event.http_method = text(&value, "http_method");
            let path = text(&value, "uri_path").context("Missing Nginx path")?;
            target = Some(match text(&value, "query_string") {
                Some(q) => format!("{path}?{q}"),
                None => path,
            });
            event.status_code = status(&value)?;
            event.latency_ms = value["latency_ms"]
                .as_f64()
                .or_else(|| value["latency_seconds"].as_f64().map(|n| n * 1000.0));
            event.user_agent = text(&value, "user_agent");
            event.transport = Some(
                match value["http_version"].as_str() {
                    Some("HTTP/1.0" | "HTTP/1.1" | "HTTP/2.0") => "TCP",
                    Some("HTTP/3.0") => "UDP",
                    _ => "HTTP",
                }
                .into(),
            );
            event.request_bytes = value["request_bytes"].as_u64();
            event.response_bytes = value["response_bytes"].as_u64();
            signals = value.get("rule_signals").cloned();
        }
        "NGINX" => {
            static COMBINED: OnceLock<Regex> = OnceLock::new();
            let caps = COMBINED.get_or_init(|| Regex::new(r#"^(\S+) \S+ \S+ \[([^\]]+)\] "([A-Z]+) ([^"]+) HTTP/[0-9.]+" (\d{3}) (\d+|-) "(?:[^"\\]|\\.)*" "((?:[^"\\]|\\.)*)"$"#).expect("combined regex")).captures(line).context("Malformed Nginx combined log")?;
            event = CanonicalEvent::new(
                source,
                DateTime::parse_from_str(&caps[2], "%d/%b/%Y:%H:%M:%S %z")?.with_timezone(&Utc),
            );
            event.client_ip = Some(caps[1].parse().context("Invalid Nginx IP")?);
            event.http_method = Some(caps[3].into());
            target = Some(caps[4].into());
            event.status_code = Some(caps[5].parse()?);
            event.response_bytes = caps[6].parse().ok();
            event.user_agent = Some(caps[7].into());
            event.transport = Some("HTTP".into());
        }
        "SURICATA" => {
            let value: Value = serde_json::from_str(line).context("Invalid Suricata JSON")?;
            event = CanonicalEvent::new(
                source,
                timestamp(
                    value["timestamp"]
                        .as_str()
                        .context("Missing EVE timestamp")?,
                )?,
            );
            if value["adapter_version"].as_str() == Some("suricata-shadow-1") {
                let instance = value["sensor_instance"]
                    .as_str()
                    .context("Missing sensor generation")?;
                let id = value["sensor_event_id"]
                    .as_str()
                    .context("Missing sensor event identity")?;
                anyhow::ensure!(
                    instance.len() == 32
                        && id.len() == 64
                        && instance
                            .bytes()
                            .chain(id.bytes())
                            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)),
                    "Invalid sensor identity"
                );
                sensor_tx_id = value["tx_id"].as_u64().and_then(|n| i64::try_from(n).ok());
                event.source_instance = format!("suricata-{}", instance);
                event.event_id = id.into();
            }
            // Top-level host is Suricata sensor-name, not HTTP Host.
            // Opt-in only for a reviewed generation launcher; no current-file lookup.
            if policy.generation_host
                && value.get("adapter_version").is_none()
                && let Some(generation) = value["host"]
                    .as_str()
                    .and_then(|h| h.strip_prefix("ws-generation-"))
                    .filter(|g| {
                        g.len() == 32
                            && g.bytes()
                                .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
                    })
            {
                use sha2::{Digest, Sha256};
                event.source_instance = format!("suricata-{generation}");
                event.event_id = format!("{:x}", Sha256::digest(serde_json::to_vec(&value)?));
                sensor_tx_id = value["tx_id"].as_u64().and_then(|n| i64::try_from(n).ok());
            }
            event.event_type = match value["event_type"]
                .as_str()
                .context("Missing EVE event_type")?
            {
                "http" => "http_request",
                "alert" => "alert",
                "flow" => "flow",
                "dns" => "dns",
                "tls" => "tls",
                _ => "other",
            }
            .into();
            event.client_ip = ip(&value, "src_ip")?;
            let (client, origin) = policy.resolve(&value, event.client_ip);
            event.client_ip = client;
            event.suricata_origin = Some(origin);
            event.dest_ip = ip(&value, "dest_ip")?;
            event.src_port = value["src_port"].as_u64().map(u16::try_from).transpose()?;
            event.dest_port = value["dest_port"].as_u64().map(u16::try_from).transpose()?;
            event.transport = text(&value, "proto");
            event.flow_id = value
                .get("flow_id")
                .filter(|v| v.is_number())
                .map(Value::to_string);
            if let Some(http) = value.get("http") {
                target = text(http, "url");
                event.http_method = text(http, "http_method");
                event.user_agent = text(http, "http_user_agent");
                event.status_code = status(http)?;
                event.response_bytes = http["length"].as_u64();
                event.request_id = http["request_id"]
                    .as_str()
                    .filter(|s| valid_request_id(s))
                    .map(str::to_owned);
                if value["producer"] == "ws-post-tls-http-v1" {
                    event.observation_leg = match (
                        value["observation_leg"].as_str(),
                        value["dest_ip"].as_str(),
                        value["dest_port"].as_u64(),
                        value["src_ip"].as_str(),
                        value["in_iface"].as_str(),
                    ) {
                        (
                            Some("SIGNED"),
                            Some("127.77.0.2"),
                            Some(18080),
                            Some("127.77.0.1"),
                            Some("lo"),
                        ) => {
                            event.request_id = None;
                            Some("signed".to_owned())
                        }
                        (
                            Some("DIRECT"),
                            Some("127.0.0.1"),
                            Some(18081),
                            Some("127.77.0.1"),
                            Some("lo"),
                        ) => {
                            target = None;
                            event.direct_witness_digest = text(http, "direct_witness_digest")
                                .filter(|digest| valid_direct_digest(digest) && event.request_id.is_some());
                            Some("direct".to_owned())
                        }
                        _ => bail!("Unexpected Post-TLS observation point"),
                    };
                    event.user_agent = None;
                    let media = |field: &str| serde_json::from_value(http[field].clone()).ok();
                    event.sensor_http = Some(SensorHttp {
                        query_present: http["query_present"].as_bool(),
                        request_media_type: media("request_media_type"),
                        response_media_type: media("response_media_type"),
                    });
                }
            } else {
                target = None;
            }
            // EVE alert records already have a native SID. Other EVE records may
            // repeat a request URI while describing a response (notably fileinfo).
            // Only HTTP transaction records may feed the supplemental URI rules.
            detect_request = value["event_type"] == "http"
                && value["producer"] != "ws-post-tls-http-v1"
                && value["proto"] == "TCP"
                && suricata_origin::http_context(&value)
                && value["flow_id"].as_u64().is_some()
                && value["tx_id"].as_u64().is_some()
                && event.http_method.as_deref().is_some_and(|m| !m.is_empty())
                && target.as_deref().is_some_and(|u| !u.is_empty())
                && value.get("direction").is_none_or(|d| d == "to_server")
                && (!policy.post_proxy
                    || (ip(&value, "src_ip")? == Some(policy.proxy_ip)
                        && event.dest_ip == Some(policy.server_ip)
                        && value["dest_port"].as_u64() == Some(policy.server_port)
                        && value["in_iface"].as_str() == Some(policy.interface.as_str())));
            if let Some(flow) = value.get("flow") {
                event.flow = Some(FlowFeatures {
                    duration_seconds: flow["age"].as_f64(),
                    bytes_to_server: flow["bytes_toserver"].as_u64(),
                    bytes_to_client: flow["bytes_toclient"].as_u64(),
                    packets_to_server: flow["pkts_toserver"].as_u64(),
                    packets_to_client: flow["pkts_toclient"].as_u64(),
                    state: text(flow, "state"),
                });
            }
            if event.event_type == "alert" {
                let alert = value
                    .get("alert")
                    .filter(|v| v.is_object())
                    .context("Missing EVE alert")?;
                let sid = alert["signature_id"]
                    .as_u64()
                    .map(u32::try_from)
                    .transpose()?;
                event.sensor_rule_revision = alert["rev"].as_u64().and_then(|rev| u32::try_from(rev).ok());
                let (name, category) = match sid {
                    Some(1000001) => ("TCP SYN Burst Threshold", "Reconnaissance"),
                    Some(1000002) => (
                        "SQL Injection Boolean or Union Attempt",
                        "Web Application Attack",
                    ),
                    Some(1000003) => ("Cross-Site Scripting Attempt", "Web Application Attack"),
                    Some(1000004) => ("Path Traversal or LFI Attempt", "Web Application Attack"),
                    Some(1000005) => ("Command Injection Attempt", "Web Application Attack"),
                    Some(1000006) => ("Sensitive File Probe", "Reconnaissance"),
                    Some(1000007) => ("Automated Scanner User-Agent", "Reconnaissance"),
                    Some(1000008) => (
                        "SQL Injection Time/Blind or Error Attempt",
                        "Web Application Attack",
                    ),
                    Some(1000009) => ("Repeated Authentication Failures", "Authentication Abuse"),
                    Some(1000010) => ("HTTP Request Flood Threshold", "Denial of Service"),
                    Some(1000011) => ("Suspicious Web Shell File Upload", "Malicious File Upload"),
                    Some(1000012) => (
                        "Possible SSRF to Internal or Metadata Target",
                        "Server-Side Request Forgery",
                    ),
                    Some(1000013) => (
                        "SQL Injection Time/Blind Request Body",
                        "Web Application Attack",
                    ),
                    Some(1000014) => (
                        "Possible SSRF Request Body to Internal or Metadata Target",
                        "Server-Side Request Forgery",
                    ),
                    Some(1000015) => (
                        "Possible HTTP Request Smuggling CL TE",
                        "HTTP Request Smuggling",
                    ),
                    Some(1000016) => (
                        "Possible XML External Entity Declaration",
                        "XML External Entity",
                    ),
                    Some(1000017) => (
                        "Possible Host Header Injection Invalid Authority",
                        "Host Header Injection",
                    ),
                    Some(1000018) => (
                        "Dangerous HTTP Method or WebDAV Observation",
                        "HTTP Method Policy",
                    ),
                    Some(1000019) => ("JNDI Injection Attempt", "JNDI Injection"),
                    Some(1000020) => (
                        "CRLF HTTP Header Injection Attempt",
                        "HTTP Header Injection",
                    ),
                    Some(1000021) => (
                        "Possible Server Side Template Injection",
                        "Template Injection",
                    ),
                    Some(1000022) => ("Possible NoSQL Operator Injection", "NoSQL Injection"),
                    Some(1000023) => (
                        "Possible HTTP Request Smuggling Duplicate Content Length",
                        "HTTP Request Smuggling",
                    ),
                    Some(1000024) => (
                        "Shellshock Style HTTP Header Injection",
                        "Web Application Attack",
                    ),
                    Some(1000025) => (
                        "SQL Injection Boolean or Union Request Body Attempt",
                        "Web Application Attack",
                    ),
                    Some(1000026) => ("XSS Request Body Attempt", "Web Application Attack"),
                    Some(1000027) => (
                        "Command Injection Request Body Attempt",
                        "Web Application Attack",
                    ),
                    _ => ("Suricata Alert", "Sensor Alert"),
                };
                native_alert = Some(NativeAlert {
                    signature: format!("SID {}: {name}", sid.unwrap_or(0)),
                    category: Some(category.into()),
                    severity: alert["severity"].as_u64().unwrap_or(3).clamp(1, 5) as i16,
                    sid,
                });
            }
        }
        _ => bail!("Unsupported source"),
    }
    let mut detections = if detect_request {
        detection::detect(
            target.as_deref().unwrap_or_default(),
            event.user_agent.as_deref(),
        )
    } else {
        Vec::new()
    };
    if source == "NGINX" && crate::nginx_detection::unexpected_method(event.http_method.as_deref())
    {
        detections.push(Detection {
            rule_id: "UNEXPECTED_HTTP_METHOD",
            name: "Unexpected HTTP Method",
            category: "Proxy Policy",
            severity: 2,
        });
    }
    if source == "NGINX"
        && (crate::nginx_detection::sensitive_path(target.as_deref().unwrap_or_default())
            || (event.observation_leg.as_deref() == Some("edge_non_api")
                && signals.as_ref().is_some_and(|s| s["SENSITIVE_PATH_PROBE"] == 1)))
    {
        detections.push(Detection {
            rule_id: "SENSITIVE_PATH_PROBE",
            name: "Sensitive Path Probe",
            category: "Proxy Policy",
            severity: 2,
        });
    }
    if let Some(signals) = signals {
        // These are derived by the trusted Nginx log_format/maps, never HTTP headers.
        for (id, name, severity, category) in [
            ("SQLI", "SQL Injection", 1, "Web Application Attack"),
            ("XSS", "Cross-Site Scripting", 2, "Web Application Attack"),
            (
                "PATH_TRAVERSAL",
                "Path Traversal / LFI",
                2,
                "Web Application Attack",
            ),
            (
                "COMMAND_INJECTION",
                "Command Injection",
                1,
                "Web Application Attack",
            ),
            (
                "SCANNER_UA",
                "Automated Scanner User-Agent",
                3,
                "Reconnaissance",
            ),
        ] {
            if (signals[id].as_bool() == Some(true) || signals[id].as_u64() == Some(1))
                && !detections.iter().any(|d| d.rule_id == id)
            {
                detections.push(Detection {
                    rule_id: id,
                    name,
                    category,
                    severity,
                });
            }
        }
    }
    // Hints, labels and arbitrary EVE attributes never become model input or stored raw payload.
    if event.source != "STUDENT_AUDIT" {
        event.outcome = outcome(event.status_code);
    }
    if event.source != "STUDENT_AUDIT" && event.query_features.is_none() {
        event.query_features = target.as_deref().and_then(query_features);
    }
    event.sanitize(target.as_deref());
    Ok(ParsedEvent {
        sensor_tx_id,
        canonical: event,
        detections,
        native_alert,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn post_tls_http_metadata_keeps_scope_without_attribution_or_uri_detection() {
        let policy = suricata_origin::Policy {
            post_proxy: true,
            generation_host: true,
            ..Default::default()
        };
        let projected = serde_json::json!({
            "timestamp":"2026-12-03T12:00:00.123456+00:00",
            "host":"ws-generation-0123456789abcdef0123456789abcdef",
            "producer":"ws-post-tls-http-v1","event_type":"http","app_proto":"http",
            "observation_leg":"DIRECT","in_iface":"lo","proto":"TCP","tx_id":0,
            "flow_id":18446744073709551614u64,"src_ip":"127.77.0.1","src_port":41234,
            "dest_ip":"127.0.0.1","dest_port":18081,
            "http":{"http_method":"POST","status":200,"request_id":"12345678901234567890123456789012",
                "url":"/private?token=NOT_FOR_STORAGE","http_user_agent":"NOT_FOR_STORAGE","xff":"192.0.2.10"}
        });
        let result = parse_with_origin("SURICATA", &projected.to_string(), &policy).unwrap();
        result.canonical.validate().unwrap();
        assert_eq!(result.canonical.observation_leg.as_deref(), Some("direct"));
        assert_eq!(
            result.canonical.flow_id.as_deref(),
            Some("18446744073709551614")
        );
        assert_eq!(result.sensor_tx_id, Some(0));
        assert!(result.canonical.client_ip.is_none());
        assert!(result.canonical.uri_path.is_none());
        assert!(result.detections.is_empty());
        assert!(
            !serde_json::to_string(&result.canonical)
                .unwrap()
                .contains("NOT_FOR_STORAGE")
        );
        let mut wrong = projected;
        wrong["dest_port"] = serde_json::json!(18080);
        assert!(parse_with_origin("SURICATA", &wrong.to_string(), &policy).is_err());
    }

    #[test]
    fn alert_evidence_projection_keeps_provenance_and_hides_sensitive_input() {
        let evidence = serde_json::json!({
            "rule_code": "APP-1012", "uri_path": "/api/students/123?token=private",
            "request_id": null, "action_mode": "ALERT_ONLY", "user_id": "private",
            "security_reasons": ["OBJECT_ACCESS_DENIED"],
            "extensions": {"status_codes":[403, null], "cookie": "private", "annotation":"private",
                           "nested":[{"accessToken":"private", "ok":true}]},
        });
        let view = alert_evidence(&evidence.to_string(), "STUDENT_AUDIT").unwrap();
        assert_eq!(view["uri_path"], "/api/students/[id]");
        assert!(
            view.as_object().unwrap().contains_key("request_id") && view["request_id"].is_null()
        );
        assert_eq!(
            view["extensions"]["status_codes"],
            serde_json::json!([403, null])
        );
        assert_eq!(
            view["extensions"]["nested"],
            serde_json::json!([{"ok":true}])
        );
        assert_eq!(view["security_reasons"], evidence["security_reasons"]);
        assert!(!view.to_string().contains("private"));
        assert!(alert_evidence("unstructured legacy content", "STUDENT_AUDIT").is_none());

        let mut normalized =
            serde_json::to_value(CanonicalEvent::new("SURICATA", Utc::now())).unwrap();
        normalized["event_id"] = "sensor-event".into();
        normalized["suricata_origin"] = serde_json::json!({
            "network_src_ip":"127.77.0.1","client_ip_verified":false,"post_proxy":true,"tx_id":0,"interface":"lo"
        });
        normalized["flow"] = serde_json::json!({"bytes_to_server":42, "bytes_to_client":null});
        normalized["flow_id"] = "18446744073709551615".into();
        normalized["session_hmac"] = format!("hmac-sha256:{}", "a".repeat(64)).into();
        let view = canonical_evidence(normalized.clone()).unwrap();
        assert_eq!(view["suricata_origin"]["interface"], "lo");
        assert_eq!(view["flow"], normalized["flow"]);
        assert_eq!(view["flow_id"], normalized["flow_id"]);
        assert!(view.get("session_hmac").is_none());
        assert!(normalized["session_hmac"].is_string());
        let mut projected = view.clone();
        project_ingress(&mut projected, "eth0");
        assert_eq!(projected["suricata_origin"]["post_proxy"], true);
        projected["suricata_origin"]["interface"] = "eth0".into();
        project_ingress(&mut projected, "eth0");
        assert_eq!(projected["suricata_origin"]["post_proxy"], false);
        assert_eq!(projected["suricata_origin"]["client_ip_verified"], false);
        assert!(view.as_object().unwrap().contains_key("client_ip") && view["client_ip"].is_null());
    }

    #[test]
    fn native_generation_is_opt_in_per_record_not_current_epoch() {
        let mut policy = crate::suricata_origin::Policy::default();
        let mut v = serde_json::json!({"timestamp":"2026-11-17T00:00:00Z","event_type":"alert",
            "src_ip":"127.77.0.1","dest_ip":"127.77.0.2","proto":"TCP","flow_id":123,"tx_id":0,
            "host":format!("ws-generation-{}","a".repeat(32)),
            "alert":{"signature_id":1000003,"severity":2},
            "http":{"hostname":"attacker-host","http_method":"GET","url":"/"}});
        let untagged = parse_with_origin("SURICATA", &v.to_string(), &policy).unwrap();
        assert_eq!(untagged.canonical.source_instance, "local");
        policy.generation_host = true;
        let first = parse_with_origin("SURICATA", &v.to_string(), &policy).unwrap();
        assert_eq!(
            first.canonical.source_instance,
            format!("suricata-{}", "a".repeat(32))
        );
        assert_eq!(first.sensor_tx_id, Some(0));
        v["host"] = serde_json::json!(format!("ws-generation-{}", "b".repeat(32)));
        let second = parse_with_origin("SURICATA", &v.to_string(), &policy).unwrap();
        assert_ne!(
            first.canonical.source_instance,
            second.canonical.source_instance
        );
        assert_ne!(first.canonical.event_id, second.canonical.event_id);
        v.as_object_mut().unwrap().remove("host");
        let stale = parse_with_origin("SURICATA", &v.to_string(), &policy).unwrap();
        assert_eq!(stale.canonical.source_instance, "local");
        assert!(stale.canonical.client_ip.is_none());
        assert!(!first.canonical.suricata_origin.unwrap().client_ip_verified);
    }

    #[test]
    fn sensitive_proxy_paths_have_named_alerts() {
        for path in [
            "/.env",
            "/.git/config",
            "/actuator/env",
            "/actuator/heapdump",
        ] {
            let raw = serde_json::json!({"timestamp":"2026-11-06T00:00:00Z", "client_ip":"192.0.2.1", "http_method":"GET", "uri_path":path, "status":403}).to_string();
            let parsed = parse("NGINX", &raw).unwrap();
            assert!(
                parsed
                    .detections
                    .iter()
                    .any(|d| d.rule_id == "SENSITIVE_PATH_PROBE")
            );
        }
    }
    #[test]
    fn eve_response_metadata_never_creates_request_alerts() {
        let policy = || crate::suricata_origin::Policy {
            post_proxy: true,
            trusted_edge: true,
            ..Default::default()
        };
        let eve = |tx: u64, client: &str| {
            serde_json::json!({
                "timestamp":"2026-11-15T00:00:00Z", "event_type":"alert",
                "src_ip":"192.168.20.1", "dest_ip":"192.168.20.10",
                "dest_port":80, "proto":"TCP", "app_proto":"http",
                "in_iface":"vmnet3", "flow_id":123, "tx_id":tx,
                "alert":{"signature_id":1000003,"severity":2,"xff":client},
                "http":{"http_method":"GET"}
            })
        };
        for (uri, rule) in [
            ("/api/probe?q=%3Cscript%3Ealert(1)%3C/script%3E", "XSS"),
            ("/api/probe?q=1%27%20union%20select%201", "SQLI"),
            ("/../../etc/passwd", "PATH_TRAVERSAL"),
        ] {
            let mut v = eve(0, "192.168.10.1");
            v["http"]["url"] = serde_json::json!(uri);
            v["http"]["xff"] = serde_json::json!("192.168.10.1");
            let parse =
                |v: &Value| parse_with_origin("SURICATA", &v.to_string(), &policy()).unwrap();
            let native = parse(&v);
            assert_eq!(native.native_alert.as_ref().unwrap().sid, Some(1000003));
            assert_eq!(native.canonical.flow_id.as_deref(), Some("123"));
            assert_eq!(
                native.canonical.suricata_origin.as_ref().unwrap().tx_id,
                Some(0)
            );
            assert!(native.detections.is_empty());
            assert!(native.canonical.suricata_origin.unwrap().client_ip_verified);
            v["event_type"] = serde_json::json!("http");
            assert!(parse(&v).detections.iter().any(|d| d.rule_id == rule));
            let mut without_protocol = v.clone();
            without_protocol
                .as_object_mut()
                .unwrap()
                .remove("app_proto");
            assert!(
                parse(&without_protocol)
                    .detections
                    .iter()
                    .any(|d| d.rule_id == rule)
            );
            without_protocol["app_proto"] = serde_json::json!("tls");
            assert!(parse(&without_protocol).detections.is_empty());
            for field in ["tx_id", "flow_id", "proto", "in_iface"] {
                let mut incomplete = v.clone();
                incomplete.as_object_mut().unwrap().remove(field);
                assert!(parse(&incomplete).detections.is_empty(), "missing {field}");
            }
            v["direction"] = serde_json::json!("to_client");
            assert!(parse(&v).detections.is_empty());
            v.as_object_mut().unwrap().remove("direction");
            for kind in ["fileinfo", "flow", "tls"] {
                v["event_type"] = serde_json::json!(kind);
                let parsed = parse(&v);
                assert!(parsed.detections.is_empty(), "{kind}: {rule}");
                assert!(parsed.native_alert.is_none());
                assert_eq!(parsed.canonical.flow_id.as_deref(), Some("123"));
                assert!(parsed.canonical.uri_path.is_some());
            }
            v["event_type"] = serde_json::json!("http");
            v["src_ip"] = serde_json::json!("192.168.20.10");
            v["dest_ip"] = serde_json::json!("192.168.20.1");
            assert!(parse(&v).detections.is_empty());
        }
    }

    #[test]
    fn custom_http_methods_never_persist_arbitrary_header_text() {
        let parsed = parse("NGINX", r#"{"timestamp":"2026-10-26T00:00:00Z","http_method":"CANARY_SECRET","uri_path":"/api/faculties","status":405}"#).unwrap();
        assert_eq!(parsed.canonical.http_method.as_deref(), Some("OTHER"));
        assert!(parsed.canonical.redacted);
        assert!(
            !serde_json::to_string(&parsed.canonical)
                .unwrap()
                .contains("CANARY_SECRET")
        );
    }

    #[test]
    fn normal_http_and_flow_preserve_features_without_invented_labels() {
        let http = parse("NGINX", r#"{"timestamp":"2026-10-26T03:00:00+07:00","client_ip":"2001:db8::1","request_id":"a123","http_method":"GET","uri_path":"/api/students","query_string":"page=1&token=private-canary","status":200,"latency_seconds":0.125,"response_bytes":42,"user_agent":"Mozilla/5.0"}"#).unwrap();
        assert_eq!(
            http.canonical.timestamp.to_rfc3339(),
            "2026-10-25T20:00:00+00:00"
        );
        assert_eq!(http.canonical.latency_ms, Some(125.0));
        assert_eq!(http.canonical.outcome, "success");
        assert!(http.detections.is_empty());
        assert!(
            !serde_json::to_string(&http.canonical)
                .unwrap()
                .contains("private-canary")
        );
        let flow = parse("SURICATA", r#"{"timestamp":"2026-10-26T00:00:00.000000+0000","event_type":"flow","src_ip":"192.0.2.1","dest_ip":"192.0.2.2","src_port":12345,"dest_port":443,"proto":"TCP","flow_id":1234567890123456789,"flow":{"age":12,"bytes_toserver":100,"bytes_toclient":200,"pkts_toserver":2,"pkts_toclient":3,"state":"closed"},"payload":"discard-this-secret"}"#).unwrap();
        assert_eq!(flow.canonical.flow.unwrap().bytes_to_server, Some(100));
        assert_eq!(
            flow.canonical.flow_id.as_deref(),
            Some("1234567890123456789")
        );
        assert_eq!(flow.canonical.outcome, "unknown");
        assert!(flow.native_alert.is_none());
    }

    #[test]
    fn accepts_combined_and_redacts_alert_evidence() {
        let parsed = parse("NGINX", r#"192.168.10.10 - - [23/Oct/2026:12:00:00 +0000] "GET /api/students?q=1%27%20union%20select%201&token=canary-secret HTTP/1.1" 400 15 "-" "sqlmap""#).unwrap();
        assert!(parsed.detections.iter().any(|d| d.rule_id == "SQLI"));
        assert!(parsed.detections.iter().any(|d| d.rule_id == "SCANNER_UA"));
        assert!(
            !serde_json::to_string(&parsed.canonical)
                .unwrap()
                .contains("canary-secret")
        );
        assert_eq!(parsed.canonical.query_features.unwrap().parameter_count, 2);
    }

    #[test]
    fn safe_nginx_edge_hints_do_not_require_logging_query_values() {
        let parsed = parse("NGINX", r#"{"timestamp":"2026-10-26T00:00:00Z","client_ip":"192.0.2.1","http_method":"GET","uri_path":"/api/students","query_string":null,"status":200,"rule_signals":{"SQLI":1,"XSS":0}}"#).unwrap();
        assert_eq!(parsed.detections[0].rule_id, "SQLI");
        assert!(parsed.canonical.query_string.is_none());
        assert!(
            serde_json::to_value(parsed.canonical)
                .unwrap()
                .get("rule_signals")
                .is_none()
        );
    }

    #[test]
    fn rejects_invalid_sources_timestamps_and_identity() {
        assert!(parse("OTHER", "{}").is_err());
        assert!(parse("SURICATA", r#"{"timestamp":"bad","event_type":"flow"}"#).is_err());
        assert!(
            parse(
                "NGINX",
                r#"{"timestamp":"2026-10-26T00:00:00Z","client_ip":"not-ip","uri_path":"/"}"#
            )
            .is_err()
        );
        let mut e = CanonicalEvent::new("STUDENT_AUDIT", Utc::now());
        e.event_id = "event-1".into();
        e.source_instance = "student-web".into();
        e.username = Some("plaintext-user".into());
        assert!(e.validate().is_err());
        e.username = Some(format!("hmac-sha256:{}", "a".repeat(64)));
        assert!(e.validate().is_ok());
        e.schema_version = "2.0".into();
        assert!(e.validate().is_err());
    }
}

#[cfg(test)]
mod contract_tests {
    use super::*;
    #[test]
    fn canonical_fixture_and_typed_fields_match_the_frozen_contract() {
        let fixture = include_str!("../../contracts/fixtures/student-audit-v1.jsonl");
        let mut event: CanonicalEvent = serde_json::from_str(fixture).unwrap();
        event.validate().unwrap();
        event.security = Some(SecuritySignals {
            reasons: vec!["LOGIN_FAILED".into()],
            account_hmac: None,
            object_hmac: None,
            forbidden_fields: vec![],
        });
        event.validate().unwrap();
        let schema: Value = serde_json::from_str(include_str!(
            "../../contracts/canonical-event-v1.schema.json"
        ))
        .unwrap();
        let value = serde_json::to_value(event).unwrap();
        let mut actual: std::collections::BTreeSet<_> =
            value.as_object().unwrap().keys().cloned().collect();
        // Source-specific optional metadata must not be attached to Student Audit.
        let suricata = parse(
            "SURICATA",
            r#"{"timestamp":"2026-11-15T00:00:00Z","event_type":"flow","src_ip":"192.0.2.1"}"#,
        )
        .unwrap()
        .canonical;
        actual.extend(
            serde_json::to_value(suricata)
                .unwrap()
                .as_object()
                .unwrap()
                .keys()
                .cloned(),
        );
        let nginx_id = "a".repeat(32);
        let nginx = parse("NGINX", &serde_json::json!({
            "timestamp": "2026-11-15T00:00:00Z",
            "request_id": nginx_id,
            "event_id": format!("r51-main-{nginx_id}"),
            "observation_leg": "signed",
            "dispatch": "1794700800.000",
            "uri_path": "/api/classes",
            "http_method": "GET",
            "status": 200
        }).to_string()).unwrap().canonical;
        let nginx = serde_json::to_value(nginx).unwrap();
        assert_eq!(nginx["ai_projection"], true);
        assert_eq!(nginx["observation_leg"], "signed");
        actual.extend(nginx.as_object().unwrap().keys().cloned());
        let expected: std::collections::BTreeSet<_> = schema["properties"]
            .as_object()
            .unwrap()
            .keys()
            .cloned()
            .collect();
        assert_eq!(actual, expected);
        assert_eq!(schema["additionalProperties"], false);
    }
    #[test]
    fn opt_in_sensor_generation_and_event_identity_survive_replay() {
        let raw=serde_json::json!({"timestamp":"2026-11-06T12:00:00+00:00","event_type":"http","src_ip":"127.0.0.1","dest_ip":"127.0.0.1","adapter_version":"suricata-shadow-1","sensor_instance":"a".repeat(32),"sensor_event_id":"b".repeat(64),"flow_id":1,"http":{"http_method":"GET","url":"/api/faculties","status":200,"request_id":"c".repeat(32)}}).to_string();
        let a = parse("SURICATA", &raw).unwrap().canonical;
        let b = parse("SURICATA", &raw).unwrap().canonical;
        assert_eq!(a.source_instance, b.source_instance);
        assert_eq!(a.event_id, b.event_id);
        assert_eq!(a.event_id, "b".repeat(64));
        assert_eq!(a.request_id, Some("c".repeat(32)));
    }
}
