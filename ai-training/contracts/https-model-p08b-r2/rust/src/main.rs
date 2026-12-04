use serde_json::{json, Value};
use std::{
    collections::HashSet,
    io::{self, BufRead},
};
use unicode_normalization::UnicodeNormalization;

const ABI: &str = "research-uri-method-shape-utf8-v2";
const METHODS: [&str; 9] = [
    "GET", "HEAD", "POST", "PUT", "DELETE", "PATCH", "OPTIONS", "CONNECT", "TRACE",
];
const PRIVATE_KEY_PARTS: [&str; 17] = [
    "password",
    "passwd",
    "secret",
    "token",
    "cookie",
    "authorization",
    "session",
    "csrf",
    "otp",
    "proof",
    "email",
    "username",
    "phone",
    "fullname",
    "address",
    "cccd",
    "credential",
];

fn decode(wire: &str) -> Result<String, &'static str> {
    let bytes = wire.as_bytes();
    let mut cursor = 0;
    let mut out = Vec::with_capacity(bytes.len());
    while cursor < bytes.len() {
        if bytes[cursor] == b'%' && cursor + 2 < bytes.len() {
            if let (Some(a), Some(b)) = (
                (bytes[cursor + 1] as char).to_digit(16),
                (bytes[cursor + 2] as char).to_digit(16),
            ) {
                out.push(((a << 4) | b) as u8);
                cursor += 3;
                continue;
            }
        }
        out.push(bytes[cursor]);
        cursor += 1;
    }
    let text = std::str::from_utf8(&out).map_err(|_| "INVALID_UTF8")?;
    Ok(text.nfc().collect())
}

fn kind(c: char) -> usize {
    match c {
        'a'..='z' | 'A'..='Z' => 0,
        '0'..='9' => 1,
        '\u{c0}'..='\u{24f}' | '\u{1e00}'..='\u{1eff}' | '\u{3040}'..='\u{9fff}' => 2,
        '\u{660}'..='\u{669}' | '\u{ff10}'..='\u{ff19}' => 3,
        '\u{300}'..='\u{36f}' => 4,
        '\u{0}'..='\u{1f}' | '\u{7f}'..='\u{9f}' => 5,
        ' ' | '\u{a0}' => 6,
        '/' | '&' | '=' | '?' => 7,
        _ if c.is_ascii() => 8,
        _ => 9,
    }
}

fn private_text(text: &str) -> bool {
    let value = text.to_lowercase();
    let len = value.chars().count();
    value.contains('@')
        || len > 512
        || PRIVATE_KEY_PARTS.iter().any(|key| value.contains(key))
        || (len >= 8 && value.bytes().all(|c| c.is_ascii_digit()))
        || (len >= 24 && value.bytes().all(|c| c.is_ascii_alphanumeric()))
}

fn percent_count(wire: &str) -> usize {
    wire.as_bytes()
        .windows(3)
        .filter(|w| w[0] == b'%' && w[1].is_ascii_hexdigit() && w[2].is_ascii_hexdigit())
        .count()
}

fn lane(text: &str, escapes: usize, separator: char) -> (Vec<usize>, [usize; 100]) {
    let parts: Vec<_> = text.split(separator).map(|p| p.chars().count()).collect();
    let kinds: Vec<_> = text.chars().map(kind).collect();
    let mut counts = [0; 10];
    let mut adjacent = [0; 100];
    let mut transitions = 0;
    let mut same = 0;
    for &class in &kinds {
        counts[class] += 1;
    }
    for pair in kinds.windows(2) {
        adjacent[pair[0] * 10 + pair[1]] += 1;
        transitions += usize::from(pair[0] != pair[1]);
        same += usize::from(pair[0] == pair[1]);
    }
    let mut terms = vec![
        kinds.len(),
        parts.len(),
        parts.iter().filter(|&&n| n > 0).count(),
        *parts.iter().max().unwrap_or(&0),
        parts[0],
        parts[parts.len() - 1],
        transitions,
        same,
        escapes,
    ];
    terms.extend(counts);
    (terms, adjacent)
}

fn project(method: &str, target: &str) -> Result<Vec<f32>, &'static str> {
    if method.is_empty()
        || method.len() > 32
        || !method.bytes().all(|b| b.is_ascii_uppercase())
        || !target.starts_with('/')
    {
        return Err("INVALID_ENVELOPE");
    }
    if target.len() > 8192 {
        return Err("TARGET_BOUND");
    }
    if target.bytes().any(|b| b < 32 || b == 127) {
        return Err("INVALID_ENVELOPE");
    }
    let split = target.split_once('?');
    let (path, query) = split.unwrap_or((target, ""));
    let mut path_segments = Vec::new();
    let mut path_escapes = 0;
    for wire in path.split('/') {
        let segment = decode(wire)?;
        if private_text(&segment) {
            path_segments.push(String::new());
        } else {
            path_escapes += percent_count(wire);
            path_segments.push(segment);
        }
    }
    let (p, pa) = lane(&path_segments.join("/"), path_escapes, '/');
    let mut query_fields = Vec::new();
    let mut query_escapes = 0;
    if !query.is_empty() {
        for field in query.split('&') {
            let kv = field.split_once('=');
            let (k, v) = kv.unwrap_or((field, ""));
            let (key, value) = (decode(k)?, decode(v)?);
            if !private_text(&key) && !private_text(&value) {
                query_escapes += percent_count(field);
                query_fields.push((key, kv.is_some(), value));
            }
        }
    }
    let visible_query = query_fields
        .iter()
        .map(|(key, eq, value)| {
            if *eq {
                format!("{key}={value}")
            } else {
                key.clone()
            }
        })
        .collect::<Vec<_>>()
        .join("&");
    let (q, qa) = lane(&visible_query, query_escapes, '&');
    let mut values: Vec<_> = METHODS.iter().map(|&m| usize::from(m == method)).collect();
    values.push(usize::from(!METHODS.contains(&method)));
    values.extend(p);
    values.extend(q);
    values.extend(pa);
    values.extend(qa);
    let mut names = HashSet::new();
    let (mut nonempty, mut empty, mut paired, mut longest) = (0, 0, 0, 0);
    for (key, eq, value) in &query_fields {
        if !key.is_empty() {
            nonempty += 1;
            names.insert(key);
        }
        if *eq {
            paired += 1;
            empty += usize::from(value.is_empty());
            longest = longest.max(value.chars().count());
        }
    }
    values.extend([
        usize::from(split.is_some()),
        nonempty,
        empty,
        paired,
        nonempty - names.len(),
        longest,
    ]);
    Ok(values.into_iter().map(|x| x.min(8192) as f32).collect())
}

fn frame(input: &str) -> Result<Vec<f32>, &'static str> {
    if input.len() > 65536 {
        return Err("INVALID_ENVELOPE");
    }
    let raw: Value = serde_json::from_str(input).map_err(|_| "INVALID_ENVELOPE")?;
    if raw.get("schema").and_then(Value::as_str) != Some(ABI) {
        return Err("INVALID_ENVELOPE");
    }
    let method = raw
        .get("method")
        .and_then(Value::as_str)
        .ok_or("INVALID_ENVELOPE")?;
    let target = raw
        .get("target")
        .and_then(Value::as_str)
        .ok_or("INVALID_ENVELOPE")?;
    project(method, target)
}

fn main() -> io::Result<()> {
    for line in io::stdin().lock().lines() {
        let response = match frame(&line?) {
            Ok(values) => json!({"status": "SCORED", "vector": values}),
            Err(reason) => json!({"status": "ABSTAIN", "reason": reason}),
        };
        println!("{response}");
    }
    Ok(())
}
