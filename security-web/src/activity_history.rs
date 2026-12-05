//! Shared query constraints for the authenticated same-address history view.
use crate::*;

pub(crate) fn exclusion(
    ip: Option<IpAddr>,
    from: Option<DateTime<Utc>>,
    to: Option<DateTime<Utc>>,
    omit: Option<&str>,
    alerts: bool,
) -> Result<Option<(&str, &str)>, ApiError> {
    if ip.is_none() {
        return if omit.is_none() {
            Ok(None)
        } else {
            Err(bad_request("Thiếu IP tra cứu"))
        };
    }
    if !matches!((from, to), (Some(start), Some(end))
        if start < end && end - start <= chrono::TimeDelta::days(7))
    {
        return Err(bad_request(
            "Chọn khoảng thời gian tra cứu cùng IP tối đa 7 ngày",
        ));
    }
    let Some(omit) = omit else { return Ok(None) };
    let Some((source, id)) = omit.split_once(':') else {
        return Err(bad_request("Định danh bản ghi loại trừ không hợp lệ"));
    };
    let allowed = matches!(source, "SURICATA" | "NGINX" | "STUDENT_AUDIT" | "AI")
        || (alerts && matches!(source, "APPLICATION" | "AI_SHADOW"));
    let valid_id = if !alerts && source == "AI" {
        id.len() == 32 && id.bytes().all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f'))
    } else {
        id.parse::<i64>()
            .ok()
            .is_some_and(|n| n > 0 && n.to_string() == id)
    };
    if !allowed || !valid_id {
        return Err(bad_request("Định danh bản ghi loại trừ không hợp lệ"));
    }
    Ok(Some((source, id)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn history_exclusion_is_scoped_and_bounded() {
        let ip = Some("192.0.2.10".parse().unwrap());
        let from = DateTime::<Utc>::UNIX_EPOCH;
        let to = Some(from + chrono::TimeDelta::days(7));
        assert_eq!(
            exclusion(
                ip,
                Some(from),
                to,
                Some("SURICATA:9223372036854775807"),
                false
            )
            .unwrap(),
            Some(("SURICATA", "9223372036854775807"))
        );
        assert_eq!(
            exclusion(ip, Some(from), to, Some("APPLICATION:10"), true).unwrap(),
            Some(("APPLICATION", "10"))
        );
        assert!(exclusion(ip, Some(from), to, Some("APPLICATION:10"), false).is_err());
        assert!(exclusion(ip, Some(from), to, Some("AI:10"), false).is_err());
        assert!(
            exclusion(
                ip,
                Some(from),
                to,
                Some("AI:effffffffffff0a023486753abcdef05"),
                false
            )
            .is_ok()
        );
        assert!(exclusion(ip, Some(from), None, None, true).is_err());
        assert!(exclusion(None, Some(from), to, Some("NGINX:1"), true).is_err());
        assert!(
            exclusion(
                ip,
                Some(from),
                Some(from + chrono::TimeDelta::days(8)),
                None,
                true
            )
            .is_err()
        );
    }
}
