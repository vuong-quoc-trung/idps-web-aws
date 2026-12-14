use crate::{AppState, auth};
use axum::{
    extract::State,
    http::{HeaderMap, StatusCode},
    response::{
        IntoResponse, Response, Sse,
        sse::{Event, KeepAlive},
    },
};
use futures_util::stream;
use sqlx::{PgPool, postgres::PgListener};
use std::{convert::Infallible, sync::LazyLock, time::Duration};
use tokio::sync::broadcast;

#[derive(Clone, Copy)]
enum Update {
    Alert(i64),
    Logs,
    Prevention,
    Resync,
}

const LOG_CHANNEL: &str = "ws_logs_updated";
pub const PREVENTION_CHANNEL: &str = "ws_prevention_updated";
static BUS: LazyLock<broadcast::Sender<Update>> = LazyLock::new(|| broadcast::channel(256).0);

pub async fn notify_prevention(tx: &mut sqlx::Transaction<'_, sqlx::Postgres>) -> sqlx::Result<()> {
    sqlx::query("SELECT pg_notify($1,'')")
        .bind(PREVENTION_CHANNEL)
        .execute(&mut **tx)
        .await?;
    Ok(())
}

pub async fn listen(pool: PgPool) {
    loop {
        if let Ok(mut pg) = PgListener::connect_with(&pool).await {
            if pg.listen_all(["ws_alert_created", PREVENTION_CHANNEL, LOG_CHANNEL]).await.is_ok() {
                let _ = BUS.send(Update::Resync);
                // Fixed window, not a trailing debounce. A sustained burst
                // cannot postpone delivery or grow the pending set unboundedly.
                while let Ok(Some(mut msg)) = pg.try_recv().await {
                    let deadline = tokio::time::Instant::now() + Duration::from_millis(220);
                    let (mut logs, mut prevention, mut reset) = (false, false, false);
                    let mut alerts = Vec::new();
                    loop {
                        match msg.channel() {
                            PREVENTION_CHANNEL => prevention = true,
                            LOG_CHANNEL => logs = true,
                            _ => match msg.payload().parse::<i64>() {
                                Ok(id) if alerts.len() < 100 => alerts.push(id),
                                _ => reset = true,
                            },
                        }
                        if tokio::time::Instant::now() >= deadline { break; }
                        match tokio::time::timeout_at(deadline, pg.try_recv()).await {
                            Ok(Ok(Some(next))) => msg = next,
                            Err(_) => break,
                            _ => { reset = true; break; }
                        }
                    }
                    if reset {
                        let _ = BUS.send(Update::Resync);
                    } else {
                        if logs { let _ = BUS.send(Update::Logs); }
                        if prevention { let _ = BUS.send(Update::Prevention); }
                        for id in alerts { let _ = BUS.send(Update::Alert(id)); }
                    }
                }
            }
        }
        tokio::time::sleep(Duration::from_secs(1)).await;
    }
}

pub async fn events(
    State(state): State<AppState>,
    headers: HeaderMap,
    axum::Extension(user): axum::Extension<auth::Identity>,
) -> Response {
    if !matches!(user.role.as_str(), "admin" | "viewer") {
        return StatusCode::FORBIDDEN.into_response();
    }
    let token = headers
        .get("authorization")
        .and_then(|h| h.to_str().ok())
        .and_then(|s| s.strip_prefix("Bearer "))
        .unwrap_or("")
        .to_owned();
    let rx = BUS.subscribe();
    // Each connection starts with an authoritative snapshot; IDs are diagnostics,
    // never interpreted as PostgreSQL commit order or a durable replay cursor.
    let generation = rand::random::<u64>();
    let events = stream::unfold(
        (rx, state, token, 0u64),
        move |(mut rx, state, token, seq)| async move {
            let event = if seq == 0 {
                Event::default().event("resync").data("{}")
            } else {
                match tokio::time::timeout(Duration::from_secs(15), rx.recv()).await {
                    Ok(Ok(Update::Alert(id))) => {
                        Event::default().event("alert.created").data(id.to_string())
                    }
                    Ok(Ok(Update::Logs)) => {
                        Event::default().event("logs.updated").data("{}")
                    }
                    Ok(Ok(Update::Prevention)) => {
                        Event::default().event("prevention.updated").data("{}")
                    }
                    Ok(Ok(Update::Resync) | Err(broadcast::error::RecvError::Lagged(_))) => {
                        Event::default().event("resync").data("{}")
                    }
                    Ok(Err(broadcast::error::RecvError::Closed)) => return None,
                    Err(_) => Event::default().comment("heartbeat"),
                }
            };
            state.auth.identity(&token).await?;
            Some((
                Ok::<_, Infallible>(event.id(format!("{generation}-{seq}"))),
                (rx, state, token, seq + 1),
            ))
        },
    );
    let mut response = Sse::new(events)
        .keep_alive(KeepAlive::new().interval(Duration::from_secs(15)))
        .into_response();
    response
        .headers_mut()
        .insert("x-accel-buffering", "no".parse().unwrap());
    response
}
