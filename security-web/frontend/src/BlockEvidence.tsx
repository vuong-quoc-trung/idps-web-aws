import { SourceLabel } from "./SourceLabel";

export type BlockContext = {
  block_origin?: "AUTO_POLICY" | "MANUAL" | null;
  actor?: string | null;
  alert_source?: string | null;
  alert_id?: number | null;
  rule_code?: string | null;
  rule_name?: string | null;
  reason_display?: string | null;
  reason: string;
};

export function BlockEvidence({ record, open, lease = false }: {
  record: BlockContext;
  open: (id: number) => void;
  lease?: boolean;
}) {
  const { alert_id: id, actor, alert_source: source, rule_name, rule_code } = record;
  const manual = record.block_origin === "MANUAL";
  const rule = rule_name || rule_code;
  const reason = record.reason_display || (/^[a-f0-9-]{32,64}$/i.test(record.reason)
    ? "Xem chi tiết kỹ thuật" : record.reason);
  return (
    <div className="block-evidence">
      {lease && actor && (
        <small>{manual ? `Nguồn: Quản trị viên (${actor}) · Chặn thủ công` : `Người yêu cầu: ${actor}`}</small>
      )}
      {id != null && <>
        <div className="lease-heading">
          {lease && <span>Kích hoạt từ</span>}
          <button className="secondary" onClick={() => open(id)}>
            Cảnh báo #{String(id).padStart(5, "0")}
          </button>
        </div>
        <div className="lease-heading">
          {source && source !== "MANUAL" && <SourceLabel source={source} />}
          {rule && <span>{rule}</span>}
        </div>
      </>}
      {reason && reason !== rule && <span>{lease && "Lý do: "}{reason}</span>}
      {!lease && record.reason !== reason && (
        <details><summary>Chi tiết kỹ thuật</summary><code>{record.reason}</code></details>
      )}
    </div>
  );
}
