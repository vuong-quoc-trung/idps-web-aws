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
    Prevention,
    Resync,
}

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
            if pg.listen_all(["ws_alert_created", PREVENTION_CHANNEL]).await.is_ok() {
                let _ = BUS.send(Update::Resync);
                while let Ok(Some(msg)) = pg.try_recv().await {
                    if msg.channel() == PREVENTION_CHANNEL {
                        let _ = BUS.send(Update::Prevention);
                    } else if msg.payload() == "resync" {
                        let _ = BUS.send(Update::Resync);
                    } else if let Ok(id) = msg.payload().parse::<i64>() {
                        let _ = BUS.send(Update::Alert(id));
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
        .keep_alive(KeepAlive::default())
        .into_response();
    response
        .headers_mut()
        .insert("x-accel-buffering", "no".parse().unwrap());
    response
}
