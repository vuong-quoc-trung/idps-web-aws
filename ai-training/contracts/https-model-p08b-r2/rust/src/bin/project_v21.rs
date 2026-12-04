#[path = "../legacy_compat.rs"]
mod legacy_compat;

use serde_json::{json, Value};
use std::io::{self, BufRead};

const ABI: &str = "research-uri-superset-utf8-v2_1";
const MODE: &str = "OFFLINE_RESEARCH";
const FREE_TEXT: &[&str] = &[
    "search", "q", "query", "filter", "text", "term", "topic", "comment", "note",
];
const PRIVATE: &[&str] = &[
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
    "name",
    "address",
    "cccd",
    "credential",
    "key",
    "signature",
];
const PRIVATE_ALIASES: &[&[u8]] = &[b"auth", b"pwd", b"jwt", b"hmac"];

fn unescape(wire: &str) -> Vec<u8> {
    unescape_bytes(wire.as_bytes())
}

fn unescape_bytes(mut bytes: &[u8]) -> Vec<u8> {
    let mut out = Vec::with_capacity(bytes.len());
    while let Some((&b, rest)) = bytes.split_first() {
        if b == b'%' && rest.len() >= 2 {
            let a = char::from(rest[0]).to_digit(16);
            let b = char::from(rest[1]).to_digit(16);
            if let (Some(a), Some(b)) = (a, b) {
                out.push(((a << 4) | b) as u8);
                bytes = &rest[2..];
                continue;
            }
        }
        out.push(b);
        bytes = rest;
    }
    out
}

fn key_bytes(wire: &str) -> Vec<u8> {
    let mut key = wire.as_bytes().to_vec();
    for _ in 0..3 {
        key = unescape_bytes(&key);
    }
    key.make_ascii_lowercase();
    key
}

fn omit(wire: &str, key: bool) -> bool {
    let value = unescape(wire).to_ascii_lowercase();
    (key && (FREE_TEXT.iter().any(|name| value == name.as_bytes())
        || PRIVATE_ALIASES.contains(&key_bytes(wire).as_slice())
        || PRIVATE.iter().any(|name| {
            value
                .windows(name.len())
                .any(|part| part == name.as_bytes())
        })))
        || value.contains(&b'@')
        || (value.len() >= 8 && value.iter().all(u8::is_ascii_digit))
        || (value.len() >= 24 && value.iter().all(u8::is_ascii_alphanumeric))
}

fn protected_wire(target: &str) -> String {
    let Some((path, query)) = target.split_once('?') else {
        return target.to_owned();
    };
    let fields: Vec<_> = query
        .split('&')
        .map(|field| {
            let name = field.split_once('=').map_or(field, |(key, _)| key);
            if key_bytes(name) == b"hmac" {
                "auth="
            } else {
                field
            }
        })
        .collect();
    format!("{path}?{}", fields.join("&"))
}

fn bucket(n: u32) -> usize {
    match n {
        65..=90 | 97..=122 => 0,
        48..=57 => 1,
        0..=31 | 127..=159 => 5,
        32..=126 => 2,
        0xc0..=0x24f | 0x1e00..=0x1eff => 3,
        0x0300..=0x036f | 0x1ab0..=0x1aff | 0x1dc0..=0x1dff | 0xfe20..=0xfe2f => 4,
        0xad | 0x61c | 0xfeff | 0x200b..=0x200f | 0x202a..=0x202e | 0x2060..=0x206f => 6,
        0xe000..=0xf8ff | 0xf0000..=0xffffd | 0x100000..=0x10fffd => 7,
        0xfdd0..=0xfdef => 8,
        n if matches!(n & 0xffff, 0xfffe | 0xffff) => 8,
        _ => 9,
    }
}

fn scalar_counts(mut data: &[u8], counts: &mut [usize; 11]) {
    while !data.is_empty() {
        let (valid, invalid) = match std::str::from_utf8(data) {
            Ok(text) => (text.len(), 0),
            Err(error) => {
                let valid = error.valid_up_to();
                (valid, error.error_len().unwrap_or(data.len() - valid))
            }
        };
        for c in std::str::from_utf8(&data[..valid])
            .expect("validated prefix")
            .chars()
        {
            counts[bucket(c.into())] += 1;
        }
        counts[10] += invalid;
        data = &data[valid + invalid..];
    }
}

fn lane(fields: &[Vec<u8>]) -> impl Iterator<Item = f32> {
    let mut counts = [0; 11];
    for field in fields {
        scalar_counts(field, &mut counts);
    }
    let n = fields.iter().map(Vec::len).sum::<usize>().max(1) as f64;
    let high = fields.iter().flatten().filter(|&&b| b >= 128).count();
    let control = fields
        .iter()
        .flatten()
        .filter(|&&b| b < 32 || b == 127)
        .count();
    [
        fields.len() as f64,
        fields.iter().map(Vec::len).max().unwrap_or(0) as f64,
        counts[10] as f64,
        if counts[10] > 0 { 1.0 } else { 0.0 },
        counts[10] as f64 / n,
        high as f64 / n,
        control as f64 / n,
    ]
    .into_iter()
    .chain(counts.map(|n| n as f64))
    .map(|n| n as f32)
}

fn wire_target(target: &str) -> String {
    const HEX: &[u8] = b"0123456789ABCDEF";
    let mut output = String::with_capacity(target.len());
    for &b in target.as_bytes() {
        if b.is_ascii() {
            output.push(char::from(b));
        } else {
            output.push('%');
            output.push(char::from(HEX[(b >> 4) as usize]));
            output.push(char::from(HEX[(b & 15) as usize]));
        }
    }
    output
}

fn project(frame: &Value) -> Result<Vec<f32>, &'static str> {
    if frame.get("schema").and_then(Value::as_str) != Some(ABI)
        || frame.get("mode").and_then(Value::as_str) != Some(MODE)
    {
        return Err("INVALID_ENVELOPE");
    }
    let method = frame
        .get("method")
        .and_then(Value::as_str)
        .ok_or("INVALID_ENVELOPE")?;
    let target = frame
        .get("target")
        .and_then(Value::as_str)
        .ok_or("INVALID_ENVELOPE")?;
    let target = wire_target(target);
    if target.len() > 8192 {
        return Err("TARGET_BOUND");
    }
    let target = protected_wire(&target);
    let mut vector = legacy_compat::project(method, &target).map_err(|_| "INVALID_ENVELOPE")?;
    let (path, query) = target.split_once('?').unwrap_or((&target, ""));
    let p: Vec<_> = path
        .split('/')
        .skip(1)
        .filter(|s| !omit(s, false))
        .map(unescape)
        .collect();
    let q: Vec<_> = query
        .split('&')
        .filter(|_| !query.is_empty())
        .filter(|s| {
            let (name, value) = s.split_once('=').unwrap_or((s, ""));
            !omit(name, true) && !omit(value, false)
        })
        .map(unescape)
        .collect();
    vector.extend(lane(&p));
    vector.extend(lane(&q));
    if vector.len() != 136 || vector.iter().any(|x| !x.is_finite()) {
        return Err("INVALID_PROJECTED_VECTOR");
    }
    Ok(vector)
}

fn main() -> io::Result<()> {
    for line in io::stdin().lock().lines() {
        let line = line?;
        let result = if line.len() > 65536 {
            Err("INVALID_ENVELOPE")
        } else {
            serde_json::from_str(&line)
                .map_err(|_| "INVALID_ENVELOPE")
                .and_then(|f| project(&f))
        };
        let output = match result {
            Ok(vector) => json!({"status": "SCORED", "vector": vector}),
            Err(reason) => json!({"status": "ABSTAIN", "reason": reason}),
        };
        println!("{output}");
    }
    Ok(())
}
