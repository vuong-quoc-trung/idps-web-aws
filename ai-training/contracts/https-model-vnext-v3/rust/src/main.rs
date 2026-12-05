//! Isolated URI shape projection. The stream carries synthetic/local research input.
use serde_json::{json, Value};
use std::{
    borrow::Cow,
    io::{self, BufRead, Read, Write},
    sync::OnceLock,
};

#[path = "../../../https-model-p08b-r2/rust/src/legacy_compat.rs"]
mod legacy_compat;

const ABI_V4: &str = "idps-uri100-utf8-v4";
const ABI: &str = "idps-uri-utf8-separated-v3";
const MODE: &str = "OFFLINE_RESEARCH";
const MAX_TARGET_BYTES: usize = 8192;
const MAX_FRAME_BYTES: u64 = 65_536;
const PRIVATE_KEY_PARTS: &[&[u8]] = &[
    b"password",
    b"passwd",
    b"secret",
    b"token",
    b"cookie",
    b"authorization",
    b"session",
    b"csrf",
    b"otp",
    b"proof",
    b"email",
    b"username",
    b"phone",
    b"name",
    b"address",
    b"cccd",
    b"credential",
    b"apikey",
    b"signature",
    b"hmac",
    b"jwt",
    b"pwd",
];

fn hex(byte: u8) -> Option<u8> {
    match byte {
        b'0'..=b'9' => Some(byte - b'0'),
        b'a'..=b'f' => Some(byte - b'a' + 10),
        b'A'..=b'F' => Some(byte - b'A' + 10),
        _ => None,
    }
}

fn escaped(data: &[u8]) -> Option<u8> {
    if data.first() == Some(&b'%') {
        Some((hex(*data.get(1)?)? << 4) | hex(*data.get(2)?)?)
    } else {
        None
    }
}

struct Decoded {
    data: Vec<u8>,
    encoded: Vec<bool>,
    malformed: u32,
    nested: u32,
}

fn decode(wire: &[u8]) -> Decoded {
    let mut data = Vec::with_capacity(wire.len());
    let mut encoded = Vec::with_capacity(wire.len());
    let mut malformed = 0;
    let mut offset = 0;
    while offset < wire.len() {
        if let Some(byte) = escaped(&wire[offset..]) {
            data.push(byte);
            encoded.push(true);
            offset += 3;
        } else {
            malformed += u32::from(wire[offset] == b'%');
            data.push(wire[offset]);
            encoded.push(false);
            offset += 1;
        }
    }
    let mut nested = 0;
    let mut offset = 0;
    while offset < data.len() {
        if escaped(&data[offset..]).is_some() {
            nested += u32::from(encoded[offset]);
            offset += 3;
        } else {
            offset += 1;
        }
    }
    Decoded {
        data,
        encoded,
        malformed,
        nested,
    }
}

fn private_key(wire: &[u8]) -> bool {
    let mut wire = Cow::Borrowed(wire);
    // The caller uses this for masking. The feature extractor decodes once.
    for _ in 0..3 {
        if !wire.contains(&b'%') {
            break;
        }
        let decoded = decode(&wire).data;
        if decoded == wire.as_ref() {
            break;
        }
        wire = Cow::Owned(decoded);
    }
    if wire.windows(3).any(|window| escaped(window).is_some()) {
        return true;
    }
    let key = wire
        .iter()
        .filter(|byte| byte.is_ascii_alphanumeric())
        .map(u8::to_ascii_lowercase)
        .collect::<Vec<_>>();
    matches!(key.as_slice(), b"auth" | b"key")
        || PRIVATE_KEY_PARTS
            .iter()
            .any(|fragment| key.windows(fragment.len()).any(|part| part == *fragment))
}

fn private_value(data: &[u8]) -> bool {
    data.contains(&b'@')
        || data.len() >= 8 && data.iter().all(u8::is_ascii_digit)
        || data.len() >= 24 && data.iter().all(u8::is_ascii_alphanumeric)
}

fn unicode_category(point: u32) -> Option<u8> {
    static RANGES: OnceLock<Vec<(u32, u32, u8)>> = OnceLock::new();
    let ranges = RANGES.get_or_init(|| {
        include_str!("../../unicode-16-letter-mark.txt")
            .lines()
            .filter(|line| !line.starts_with('#'))
            .map(|line| {
                let mut words = line.split_ascii_whitespace();
                let category = words.next().expect("Unicode category").as_bytes()[0];
                let start =
                    u32::from_str_radix(words.next().expect("range start"), 16).expect("hex start");
                let end =
                    u32::from_str_radix(words.next().expect("range end"), 16).expect("hex end");
                (start, end, category)
            })
            .collect()
    });
    let index = ranges.partition_point(|&(start, _, _)| start <= point);
    let &(_, end, category) = ranges.get(index.checked_sub(1)?)?;
    (point <= end).then_some(category)
}

#[derive(Default)]
struct Lane {
    units: u32,
    max_scalar_length: u32,
    alnum_count: u32,
    ascii_digits: u32,
    unicode_letters: u32,
    encoded_unicode_letters: u32,
    unicode_marks: u32,
    encoded_unicode_marks: u32,
    spaces: u32,
    ascii_punctuation: u32,
    ascii_meta: u32,
    encoded_ascii_meta: u32,
    controls: u32,
    encoded_controls: u32,
    invalid_utf8_bytes: u32,
    malformed_escapes: u32,
    nested_escapes: u32,
    non_ascii_other: u32,
    separator_like: u32,
    encoded_separator_like: u32,
    dot_segments: u32,
    value_units: u32,
    empty_units: u32,
    alnum_transitions: u32,
    punctuation_runs: u32,
    extra_value_dividers: u32,
}

impl Lane {
    fn shape(self) -> impl Iterator<Item = f32> {
        [
            self.units,
            self.max_scalar_length,
            self.alnum_count,
            self.ascii_digits,
            self.unicode_letters,
            self.encoded_unicode_letters,
            self.unicode_marks,
            self.encoded_unicode_marks,
            self.spaces,
            self.ascii_punctuation,
            self.ascii_meta,
            self.encoded_ascii_meta,
            self.controls,
            self.encoded_controls,
            self.invalid_utf8_bytes,
            self.malformed_escapes,
            self.nested_escapes,
            self.non_ascii_other,
            self.separator_like,
            self.encoded_separator_like,
            self.dot_segments,
            self.value_units,
            self.empty_units,
            self.alnum_transitions,
            self.punctuation_runs,
            self.extra_value_dividers,
        ]
        .into_iter()
        .map(|count| count as f32)
    }

    fn scalar(&mut self, character: char, was_encoded: bool) -> (u8, bool) {
        if character.is_control() {
            self.controls += 1;
            self.encoded_controls += u32::from(was_encoded);
        } else if character == ' ' {
            self.spaces += 1;
        } else if character.is_ascii_digit() {
            self.ascii_digits += 1;
            return (2, false);
        } else if character.is_ascii_alphabetic() {
            return (1, false);
        } else if character.is_ascii() {
            self.ascii_punctuation += 1;
            let byte = character as u8;
            if b"'\x22<>;`!(){}[]|\\".contains(&byte) {
                self.ascii_meta += 1;
                self.encoded_ascii_meta += u32::from(was_encoded);
            }
            if b"/\\?&=:+".contains(&byte) {
                self.separator_like += 1;
                self.encoded_separator_like += u32::from(was_encoded);
            }
            return (0, true);
        } else {
            match unicode_category(character.into()) {
                Some(b'L') => {
                    self.unicode_letters += 1;
                    self.encoded_unicode_letters += u32::from(was_encoded);
                    return (1, false);
                }
                Some(b'M') => {
                    self.unicode_marks += 1;
                    self.encoded_unicode_marks += u32::from(was_encoded);
                }
                _ => self.non_ascii_other += 1,
            }
        }
        (0, false)
    }

    fn measure(&mut self, part: &Decoded, has_value: bool, dividers: u32) {
        self.units += 1;
        self.empty_units += u32::from(part.data.is_empty());
        self.value_units += u32::from(has_value);
        self.extra_value_dividers += dividers;
        self.dot_segments += u32::from(matches!(part.data.as_slice(), b"." | b".."));
        self.malformed_escapes += part.malformed;
        self.nested_escapes += part.nested;
        let mut offset = 0;
        let mut scalar_length = 0;
        let mut previous_alnum = 0;
        let mut previous_punctuation = false;
        while offset < part.data.len() {
            let tail = &part.data[offset..];
            let (prefix, invalid) = match std::str::from_utf8(tail) {
                Ok(text) => (text, 0),
                Err(error) => {
                    let valid = error.valid_up_to();
                    (
                        std::str::from_utf8(&tail[..valid]).expect("validated prefix"),
                        error.error_len().unwrap_or(tail.len() - valid),
                    )
                }
            };
            for character in prefix.chars() {
                let end = offset + character.len_utf8();
                let was_encoded = part.encoded[offset..end].contains(&true);
                let (alnum, punctuation) = self.scalar(character, was_encoded);
                self.alnum_count += u32::from(alnum != 0);
                self.alnum_transitions +=
                    u32::from(alnum != 0 && previous_alnum != 0 && alnum != previous_alnum);
                self.punctuation_runs += u32::from(punctuation && previous_punctuation);
                previous_alnum = alnum;
                previous_punctuation = punctuation;
                offset = end;
                scalar_length += 1;
            }
            if invalid != 0 {
                offset += invalid;
                scalar_length += invalid as u32;
                self.invalid_utf8_bytes += invalid as u32;
                previous_alnum = 0;
                previous_punctuation = false;
            }
        }
        self.max_scalar_length = self.max_scalar_length.max(scalar_length);
    }
}

fn project_shape(frame: &Value, abi: &str) -> Result<Vec<f32>, &'static str> {
    if frame.as_object().map(|value| value.len()) != Some(4)
        || frame.get("schema").and_then(Value::as_str) != Some(abi)
        || frame.get("mode").and_then(Value::as_str) != Some(MODE)
    {
        return Err("INVALID_ENVELOPE");
    }
    let method = match frame.get("method").and_then(Value::as_str) {
        Some("GET" | "HEAD") => 0,
        Some("POST") => 1,
        Some("PUT" | "PATCH") => 2,
        Some("DELETE") => 3,
        Some("OPTIONS" | "CONNECT" | "TRACE") => 4,
        _ => return Err("INVALID_ENVELOPE"),
    };
    let target = frame
        .get("target")
        .and_then(Value::as_str)
        .ok_or("INVALID_ENVELOPE")?;
    if !target.starts_with('/')
        || target.starts_with("//")
        || target
            .bytes()
            .any(|byte| matches!(byte, 0..=32 | 127 | b'#'))
    {
        return Err("INVALID_ENVELOPE");
    }
    if target.len() > MAX_TARGET_BYTES {
        return Err("TARGET_BOUND");
    }

    let (path, query) = target.split_once('?').unwrap_or((target, ""));
    let mut path_lane = Lane::default();
    let mut query_lane = Lane::default();
    let mut suppress_next = false;
    for segment in path[1..].split('/').map(str::as_bytes) {
        if suppress_next {
            suppress_next = false;
            continue;
        }
        if private_key(segment) {
            suppress_next = true;
        } else {
            let part = decode(segment);
            if !private_value(&part.data) {
                path_lane.measure(&part, false, 0);
            }
        }
    }
    if !query.is_empty() {
        for field in query.split('&') {
            let (key, value) = match field.split_once('=') {
                Some((key, value)) => (key, Some(value)),
                None => (field, None),
            };
            if private_key(key.as_bytes())
                || value.is_some_and(|value| private_value(&decode(value.as_bytes()).data))
            {
                continue;
            }
            let dividers = field.bytes().filter(|&byte| byte == b'=').count() as u32;
            query_lane.measure(
                &decode(field.as_bytes()),
                value.is_some(),
                dividers - u32::from(value.is_some()),
            );
        }
    }
    let mut method_shape = vec![0.0; 5];
    method_shape[method] = 1.0;
    method_shape.extend(path_lane.shape());
    method_shape.extend(query_lane.shape());
    Ok(method_shape)
}

fn project(frame: &Value) -> Result<Vec<f32>, &'static str> {
    if frame.get("schema").and_then(Value::as_str) != Some(ABI_V4) {
        return project_shape(frame, ABI);
    }
    let target = frame.get("target").and_then(Value::as_str).ok_or("INVALID_ENVELOPE")?;
    if target.len() > 4096 {
        return Err("TARGET_BOUND");
    }
    let mut wire = String::with_capacity(target.len());
    for &byte in target.as_bytes() {
        if byte.is_ascii() {
            wire.push(byte as char);
        } else {
            use std::fmt::Write as _;
            write!(wire, "%{byte:02X}").expect("write percent byte");
        }
    }
    if wire.len() > 4096 {
        return Err("TARGET_BOUND");
    }
    let method = frame.get("method").and_then(Value::as_str).ok_or("INVALID_ENVELOPE")?;
    let mut wire_frame = frame.clone();
    wire_frame["target"] = Value::String(wire.clone());
    let shape = project_shape(&wire_frame, ABI_V4)?;
    let masked = if let Some((path, query)) = wire.split_once('?') {
        let fields = query.split('&').map(|field| {
            let key = field.split_once('=').map_or(field, |(key, _)| key);
            if private_key(key.as_bytes()) { "auth=" } else { field }
        }).collect::<Vec<_>>();
        format!("{path}?{}", fields.join("&"))
    } else {
        wire
    };
    let mut vector = legacy_compat::project(method, &masked)?;
    for offset in [5, 31] {
        vector.extend([4, 5, 6, 7, 11, 13, 14, 16].map(|index| shape[offset + index]));
    }
    if vector.len() != 116 || vector.iter().any(|value| !value.is_finite()) {
        return Err("INVALID_PROJECTED_VECTOR");
    }
    Ok(vector)
}

fn main() -> io::Result<()> {
    let mut input = io::stdin().lock();
    let mut output = io::stdout().lock();
    let mut line = Vec::with_capacity(4096);
    loop {
        line.clear();
        if input
            .by_ref()
            .take(MAX_FRAME_BYTES + 1)
            .read_until(b'\n', &mut line)?
            == 0
        {
            return Ok(());
        }
        let result = if line.len() as u64 > MAX_FRAME_BYTES {
            if !line.ends_with(b"\n") {
                input.skip_until(b'\n')?;
            }
            Err("INVALID_ENVELOPE")
        } else {
            serde_json::from_slice(&line)
                .map_err(|_| "INVALID_ENVELOPE")
                .and_then(|frame| project(&frame))
        };
        let response = match result {
            Ok(vector) => json!({"status": "SCORED", "vector": vector}),
            Err(reason) => json!({"status": "ABSTAIN", "reason": reason}),
        };
        writeln!(output, "{response}")?;
        output.flush()?;
    }
}
