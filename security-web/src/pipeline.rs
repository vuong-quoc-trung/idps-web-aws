//! Observation-only intake on the private correlator channel. No policy writes.
use crate::*;
use serde_json::{Value, json};

#[derive(Deserialize)]
#[serde(tag = "kind", rename_all = "lowercase", deny_unknown_fields)]
enum Message {
    Batch {
        schema_version: String,
        event_id: String,
        source: String,
        observed_at: DateTime<Utc>,
        counts: BTreeMap<String, u64>,
    },
    Request {
        schema_version: String,
        event_id: String,
        request_id: String,
        stage: String,
        reason: String,
        cohort_at: DateTime<Utc>,
        observed_at: DateTime<Utc>,
    },
}
fn valid_id(id: &str, n: usize) -> bool {
    id.len() == n
        && id
            .bytes()
            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}
fn valid_reason(stage: &str, reason: &str) -> bool {
    match stage {
        "RECEIVED" => matches!(reason, "SIGNED_EDGE" | "LEGACY_DISPATCH"),
        "COMPLETE_INPUT" => reason == "FOUR_LEGS",
        "MATCHED" => reason == "VERIFIED_PROOF",
        "PRIOR_RESULT" => reason == "EXISTING_DECISION",
        "REVOKED" | "AMBIGUOUS" => reason == "CONFLICT",
        "MISSING" => matches!(
            reason,
            "MISSING_EDGE" | "MISSING_LUA" | "MISSING_EVE" | "MISSING_AUDIT" | "INCOMPLETE_SOURCES"
        ),
        "LATE" => matches!(reason, "DISPATCH_WINDOW" | "PROOF_WINDOW"),
        "ERROR" => matches!(
            reason,
            "CONFLICT"
                | "SOURCE_LOST"
                | "CAPACITY"
                | "INVALID_INPUT"
                | "INVALID_PROOF"
                | "KEY_UNAVAILABLE"
                | "PROOF_WINDOW"
        ),
        _ => false,
    }
}
const COUNTERS: &[&str] = &[
    "accepted",
    "duplicate",
    "conflict",
    "invalid",
    "oversized",
    "late",
    "outside",
    "unknown_leg",
    "withheld",
    "source_lost",
    "unread_segment_lost",
    "evicted",
    "truncated",
    "late_result",
    "source_absent",
    "source_restored",
];
pub async fn ingest(
    tx: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    key: &str,
    raw: &[u8],
) -> Result<()> {
    let msg = serde_json::from_slice::<Message>(raw);
    let ceiling = Utc::now() + chrono::Duration::seconds(30);
    match msg {
        Ok(Message::Batch {
            schema_version,
            event_id,
            source,
            observed_at,
            counts,
        }) if schema_version == "pipeline-1"
            && valid_id(&event_id, 32)
            && observed_at <= ceiling
            && ["edge", "lua", "eve", "audit"].contains(&source.as_str())
            && !counts.is_empty()
            && counts
                .iter()
                .all(|(k, n)| COUNTERS.contains(&k.as_str()) && (1..=1_000_000).contains(n)) =>
        {
            sqlx::query("INSERT INTO pipeline_journal(event_id,kind,source,observed_at,counts) VALUES($1,'batch',$2,$3,$4) ON CONFLICT DO NOTHING")
                .bind(event_id).bind(source).bind(observed_at).bind(json!(counts)).execute(&mut **tx).await?;
        }
        Ok(Message::Request {
            schema_version,
            event_id,
            request_id,
            stage,
            reason,
            cohort_at,
            observed_at,
        }) if schema_version == "pipeline-1"
            && valid_id(&event_id, 64)
            && valid_id(&request_id, 32)
            && valid_reason(&stage, &reason)
            && cohort_at <= observed_at
            && observed_at <= ceiling =>
        {
            use sha2::{Digest, Sha256};
            let expected = format!(
                "{:x}",
                Sha256::digest(format!("{request_id}:{stage}").as_bytes())
            );
            if expected == event_id {
                sqlx::query("INSERT INTO pipeline_journal(event_id,kind,request_id,stage,reason,cohort_at,observed_at) VALUES($1,'request',$2,$3,$4,$5,$6) ON CONFLICT DO NOTHING")
                    .bind(event_id).bind(request_id).bind(stage).bind(reason).bind(cohort_at).bind(observed_at).execute(&mut **tx).await?;
                return Ok(());
            }
            invalid(tx, key).await?;
        }
        _ => invalid(tx, key).await?,
    }
    Ok(())
}
async fn invalid(tx: &mut sqlx::Transaction<'_, sqlx::Postgres>, key: &str) -> Result<()> {
    sqlx::query("INSERT INTO ingestion_errors(event_key,source,reason) VALUES($1,'THREE_SOURCE','invalid pipeline metadata; raw suppressed') ON CONFLICT DO NOTHING")
        .bind(key).execute(&mut **tx).await?;
    Ok(())
}
#[derive(Deserialize)]
pub struct Window {
    from: Option<DateTime<Utc>>,
    until: Option<DateTime<Utc>>,
}
pub async fn metrics(
    State(state): State<AppState>,
    Query(w): Query<Window>,
) -> Result<Json<Value>, ApiError> {
    let as_of = Utc::now();
    let until = w.until.unwrap_or(as_of);
    let from = w.from.unwrap_or(
        until
            .checked_sub_signed(chrono::Duration::days(1))
            .ok_or_else(|| bad_request("invalid time"))?,
    );
    if from >= until || until > as_of || until - from > chrono::Duration::days(7) {
        return Err(bad_request(
            "Expected a past UTC interval of at most seven days",
        ));
    }
    let value = sqlx::query_scalar(include_str!("pipeline_window.sql"))
        .bind(from)
        .bind(until)
        .bind(as_of)
        .fetch_one(&state.pool)
        .await
        .map_err(api_error)?;
    Ok(Json(value))
}
