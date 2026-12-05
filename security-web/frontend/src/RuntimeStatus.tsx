import { useEffect, useState } from "react";
import type { StreamState } from "./alertStream";
import type { SyncReport } from "./FirewallSync";

type State = {
  checked_at?: string;
  enforcement_mode?: string;
  prevention_state?: string;
  auto_block_enabled?: boolean;
  sync?: SyncReport;
};

export function runtimeBadges(health: State | null, now: number) {
  const age = now - Date.parse(health?.checked_at ?? "");
  const current = health && age >= -10_000 && age < 125_000 ? health : null;
  const manual =
    current?.prevention_state === "READY"
      ? "Sẵn sàng"
      : current?.prevention_state === "DISABLED"
        ? "Tắt"
        : current?.prevention_state === "BLOCKED"
          ? "Tạm khóa"
          : current?.prevention_state === "UNAVAILABLE"
            ? "Chưa sẵn sàng"
            : "Chưa xác minh";
  const auto =
    current?.auto_block_enabled === false
      ? "Tắt"
      : current?.auto_block_enabled === true
        ? "Đã cấu hình"
        : "Chưa xác minh";
  const sync =
    current?.sync?.status === "SYNCED"
      ? "Đồng bộ"
      : current?.sync?.status === "OUT_OF_SYNC"
        ? "Lệch trạng thái"
        : "Chưa xác minh";
  return [
    [
      "Manual Block",
      manual,
      current?.prevention_state === "READY" ? "good" : "",
    ],
    ["Auto Ban", auto, ""],
    ["DB / Firewall", sync, current?.sync?.status === "SYNCED" ? "good" : ""],
  ];
}

export const streamLabels: Record<StreamState, string> = {
  connecting: "Đang kết nối",
  connected: "Đã kết nối",
  reconnecting: "Đang kết nối lại",
  disconnected: "Mất kết nối",
};

export function RuntimeStatus({
  health,
  stream,
  syncSnapshot,
}: {
  health: State | null;
  stream?: StreamState;
  syncSnapshot?: Pick<State, "checked_at" | "sync"> | null;
}) {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 10000);
    return () => clearInterval(timer);
  }, []);
  const currentTime = Math.max(now, Date.now());
  const badges = runtimeBadges(health, currentTime);
  if (syncSnapshot?.checked_at) {
    badges[2] = runtimeBadges(syncSnapshot, currentTime)[2];
  }
  if (stream)
    badges.push([
      "Realtime",
      streamLabels[stream],
      stream === "connected" ? "good" : "",
    ]);
  return (
    <div
      className="runtime-badges"
      role="group"
      aria-label="Trạng thái vận hành"
    >
      {badges.map(([name, value, tone]) => (
        <span key={name} className={`runtime-badge ${tone}`}>
          <span>{name}</span>
          <strong>{value}</strong>
        </span>
      ))}
    </div>
  );
}
