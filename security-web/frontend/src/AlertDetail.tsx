import {
  AlertTriage,
  type TriageAlert,
  type TriageHistory,
} from "./AlertTriage";
import { applicationEvidence } from "./applicationEvidence";
import {
  EvidenceFields,
  JsonEvidence,
  RawEvidenceAvailability,
  RequestAnalysis,
} from "./RequestEvidence";
import { useEffect, useRef, useState } from "react";
type HttpMetadata = {
  http_method?: string | null;
  uri_path?: string | null;
  status_code?: number | null;
  latency_ms?: number | null;
  request_bytes?: number | null;
  response_bytes?: number | null;
};
export type Detail = {
  linked_request_json?: string | null;
  linked_request_evidence?: {
    sensor_status?: string;
    sensor?: {
      network_source_ip: string | null;
      network_destination_ip: string | null;
      source_port: number | null;
      destination_port: number | null;
      interface: string | null;
      protocol: string | null;
    } | null;
    status: string;
    request_id: string;
    edge: {
      source_instance: string;
      client_ip: string | null;
      peer_ip: string | null;
    };
    audit: {
      source_instance: string;
      client_ip: string | null;
      peer_ip: string | null;
    };
    flow_id: string;
    tx_id: string;
  } | null;
  investigation?: {
    normalized?: HttpMetadata | null;
    network: {
      fields?: Record<string, { status: string; reason: string }>;
      canonical_scope?: string;
      observed_client_ip?: string | null;
      client_ip: string | null;
      verified_client_ip: string | null;
      status: string;
      basis: string;
      network_source_ip: string | null;
      network_destination_ip: string | null;
      source_port: number | null;
      destination_port: number | null;
      protocol: string | null;
      observation_point: string | null;
      peer_ip: string | null;
      proxy_ip: string | null;
      interface: string | null;
    };
  };
  triage_history: TriageHistory[];
  normalized_json?: string | null;
  detection_json?: string | null;
  rule_id?: string | null;
  link?: {
    basis: string;
    request_id: string | null;
    flow_id: string | null;
    tx_id: number | null;
    transaction_id_text?: string | null;
  } | null;
  suricata_http?: {
    basis: "FLOW_CONTEXT" | "SENSOR_TRANSACTION";
    request_id: string;
    flow_id: string;
    tx_id: number;
    transaction_id_text?: string | null;
    client_ip: string;
    http_method: string | null;
    uri_path: string | null;
    status_code: number | null;
    latency_ms: number | null;
    correlation_status: string;
    sources: string[];
    correlation_json?: string | null;
    sensor_proof_json?: string | null;
  }[];
  alert: TriageAlert & {
    id: number;
    occurred_at: string;
    source: string;
    severity: number;
    src_ip: string | null;
    client_ip?: string | null;
    network_src_ip?: string | null;
    client_ip_verified?: boolean | null;
    suricata_post_proxy?: boolean | null;
    dest_ip: string | null;
    proto: string | null;
    rule_name: string;
    signature: string | null;
    category: string | null;
    action: string;
    evidence: string;
  };
  related: {
    id: number;
    occurred_at: string;
    rule_name: string;
    severity: number;
    source: string;
  }[];
  firewall: {
    id: number;
    action: string;
    status: string;
    actor: string;
    source: string;
    reason: string;
    details: string | null;
    created_at: string;
    completed_at: string | null;
  }[];
};
function evidenceInfo(raw: string) {
  try {
    const parsed = JSON.parse(raw);
    const http = parsed?.http;
    return {
      method: parsed?.http_method ?? http?.http_method,
      url:
        parsed?.uri_path ??
        (typeof http?.url === "string" ? http.url.split(/[?#]/, 1)[0] : null),
      status: parsed?.status_code ?? http?.status,
      latency: parsed?.latency_ms,
      flowId: parsed?.flow_id,
      srcPort: parsed?.src_port,
      destPort: parsed?.dest_port,
      requestId: parsed?.request_id,
      txId: parsed?.suricata_origin?.tx_id,
      interface: parsed?.suricata_origin?.interface,
      peerIp: parsed?.peer_ip,
    };
  } catch {
    return {};
  }
}
export function AlertDetail({
  id,
  api,
  onClose,
  onSelect,
  onAudit,
  onBlock,
  manualPeer,
  onOpenManualBlock,
  admin,
  onChanged,
}: {
  id: number;
  api: (path: string, options?: RequestInit) => Promise<any>;
  admin: boolean;
  onChanged: () => void;
  onClose: () => void;
  onSelect: (id: number) => void;
  onAudit: (id: number) => void;
  onBlock?: (alert: Detail["alert"]) => Promise<void>;
  manualPeer?: string;
  onOpenManualBlock?: (source: string | null | undefined) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [data, setData] = useState<Detail | null>(null);
  const [error, setError] = useState("");
  const [blocking, setBlocking] = useState(false);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  useEffect(() => {
    let active = true;
    setData(null);
    setError("");
    api(`/api/alerts/${id}`)
      .then((value) => {
        if (active) setData(value);
      })
      .catch((e) => {
        if (active) setError(e.message);
      });
    return () => {
      active = false;
    };
  }, [id, api]);
  const a = data?.alert;
  const suricataHttp = data?.suricata_http ?? [];
  const directHttp = suricataHttp.find(
    (http) => http.basis === "SENSOR_TRANSACTION",
  );
  const flowHttp = suricataHttp.filter((http) => http.basis === "FLOW_CONTEXT");
  const evidence = a ? evidenceInfo(a.evidence) : null;
  const app = a ? applicationEvidence(a.evidence) : null;
  // Investigation context alone grants no prevention authority. Keep the
  // manual form available without pre-filling an unverified or flow-only IP.
  const source =
    a?.client_ip_verified &&
    data?.investigation?.network.verified_client_ip === a.client_ip
      ? a.client_ip
      : null;
  const net = data?.investigation?.network;
  const http = data?.investigation?.normalized;
  const linked = data?.linked_request_evidence;
  const field = (key: string, value: string | number | null | undefined) =>
    value ?? net?.fields?.[key]?.status ?? "UNAVAILABLE";
  const hasHttp =
    evidence?.method != null ||
    evidence?.url != null ||
    evidence?.status != null;
  const requestId =
    directHttp?.request_id ??
    (a?.source !== "SURICATA" && data?.link?.basis === "REQUEST_ID"
      ? data.link.request_id
      : null);
  const networkOnly =
    a?.source === "SURICATA" &&
    !hasHttp &&
    data?.link?.basis === "FLOW_CONTEXT";
  return (
    <dialog
      ref={dialog}
      className="alert-drawer"
      onClose={onClose}
      aria-labelledby="alert-detail-title"
    >
      <div className="drawer-heading">
        <h2 id="alert-detail-title">Chi tiết cảnh báo #{id}</h2>
        <button autoFocus onClick={() => dialog.current?.close()}>
          Đóng
        </button>
      </div>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {!a && !error && <p role="status">Đang tải chi tiết…</p>}
      {a && evidence && (
        <>
          <h3>Thông tin tổng quan và mạng</h3>
          <dl className="detail-fields">
            {Object.entries({
              "Thời gian": new Date(a.occurred_at).toLocaleString("vi-VN"),
              Nguồn: a.source,
              "Mức độ": `S${a.severity}`,
              "Client IP": field("client_ip", net?.client_ip),
              "Client IP quan sát": field(
                "observed_client_ip",
                net?.observed_client_ip,
              ),
              "Client IP đã xác minh": field(
                "verified_client_ip",
                net?.verified_client_ip,
              ),
              "Điểm quan sát": net?.observation_point,
              "Phạm vi metadata chuẩn hóa": net?.canonical_scope,
              "Bằng chứng Client IP": net?.basis,
              "Trạng thái quy thuộc": net?.status,
              "IP nguồn mạng": field(
                "network_source_ip",
                net?.network_source_ip,
              ),
              "Peer IP": field("peer_ip", net?.peer_ip),
              "Proxy IP": field("proxy_ip", net?.proxy_ip),
              "Cổng nguồn": field("source_port", net?.source_port),
              "IP đích quan sát": field(
                "network_destination_ip",
                net?.network_destination_ip,
              ),
              "Cổng đích": field("destination_port", net?.destination_port),
              "Giao thức": field("protocol", net?.protocol),
              "Giao diện mạng": field("interface", net?.interface),
              "Luật phát hiện": a.rule_name,
              "Rule ID / SID": data.rule_id ?? app?.code,
              Nhóm: a.category,
              "Hành động": a.action,
            }).map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{value ?? "Không có dữ liệu"}</dd>
              </div>
            ))}
          </dl>
          {manualPeer && onOpenManualBlock && (
            <>
              <button onClick={() => onOpenManualBlock(source)}>
                Mở form chặn thủ công
              </button>
              {!source && (
                <p className="muted">
                  Chưa xác minh IP client. Hãy nhập IP cần chặn đã được bạn xác
                  minh.
                </p>
              )}
            </>
          )}
          {manualPeer && !onOpenManualBlock && admin && (
            <p className="muted">Chặn thủ công tạm thời chưa sẵn sàng.</p>
          )}
          <AlertTriage
            key={a.id}
            initial={a}
            history={data.triage_history ?? []}
            admin={admin}
            api={api}
            onChanged={onChanged}
          />
          {app && (
            <section aria-label="Phát hiện hành vi ứng dụng">
              <h3>{app.code} · Tổng hợp hành vi</h3>
              <p>{app.reason}</p>
              <p>
                {app.count} sự kiện (đỉnh cửa sổ) · {app.endpoint}
              </p>
              <p>
                Lần đầu: {new Date(app.first).toLocaleString()} · Gần nhất:{" "}
                {new Date(app.last).toLocaleString()}
              </p>
              <p>{app.recommendation}</p>
            </section>
          )}
          {onBlock && source && a.src_ip === source && (
            <button
              disabled={blocking}
              onClick={async () => {
                setBlocking(true);
                try {
                  await onBlock(a);
                } catch (e) {
                  setError((e as Error).message);
                } finally {
                  setBlocking(false);
                }
              }}
            >
              Yêu cầu chặn thủ công từ cảnh báo
            </button>
          )}
          <h3>
            {networkOnly ? "Bằng chứng của cảnh báo" : "Chi tiết HTTP Request"}
          </h3>
          <EvidenceFields
            values={{
              "Request ID":
                requestId ?? (networkOnly ? "NOT_APPLICABLE" : "UNAVAILABLE"),
              "Flow ID": data.link?.flow_id ?? evidence.flowId ?? "UNAVAILABLE",
              "Transaction ID":
                data.link?.transaction_id_text ?? data.link?.tx_id ??
                evidence.txId ??
                (networkOnly ? "NOT_APPLICABLE" : "UNAVAILABLE"),
              ...(!networkOnly && {
                "Kích thước request (byte)":
                  http?.request_bytes ??
                  (http ? "NOT_COLLECTED" : "UNAVAILABLE"),
                "Kích thước response (byte)":
                  http?.response_bytes ??
                  (http ? "NOT_COLLECTED" : "UNAVAILABLE"),
                "Phương thức":
                  directHttp?.http_method ??
                  http?.http_method ??
                  evidence.method ??
                  "UNAVAILABLE",
                "Đường dẫn":
                  directHttp?.uri_path ??
                  http?.uri_path ??
                  evidence.url ??
                  "UNAVAILABLE",
                "Mã phản hồi":
                  directHttp?.status_code ??
                  http?.status_code ??
                  evidence.status ??
                  "UNAVAILABLE",
                "Thời gian xử lý (ms)":
                  directHttp?.latency_ms ??
                  http?.latency_ms ??
                  evidence.latency ??
                  "UNAVAILABLE",
              }),
            }}
          />
          {networkOnly && (
            <p className="muted">
              Phân tích HTTP không áp dụng cho cảnh báo TCP này.
            </p>
          )}
          {linked && (
            <section aria-label="Bằng chứng của request liên kết">
              <h3>Bằng chứng của request liên kết</h3>
              <EvidenceFields
                values={{
                  "Request ID liên kết": linked.request_id,
                  "Trạng thái bằng chứng request": linked.status,
                  "Flow ID của request": linked.flow_id,
                  "Transaction ID của request": linked.tx_id,
                  "Client do NGINX ghi nhận": linked.edge.client_ip,
                  "Peer tại NGINX": linked.edge.peer_ip ?? "NOT_COLLECTED",
                  "Client do Student Audit ghi nhận": linked.audit.client_ip,
                  "Peer tại Student Audit":
                    linked.audit.peer_ip ?? "NOT_COLLECTED",
                }}
              />
              <h4>Suricata tại transaction HTTP</h4>
              {linked.sensor ? (
                <EvidenceFields
                  values={{
                    "IP nguồn tại sensor": linked.sensor.network_source_ip,
                    "IP đích tại sensor": linked.sensor.network_destination_ip,
                    "Cổng nguồn tại sensor": linked.sensor.source_port,
                    "Cổng đích tại sensor": linked.sensor.destination_port,
                    "Interface tại sensor": linked.sensor.interface,
                    "Giao thức tại sensor": linked.sensor.protocol,
                  }}
                />
              ) : (
                <p>{linked.sensor_status ?? "UNAVAILABLE"}</p>
              )}
              <JsonEvidence
                title="Provenance của request liên kết (JSON)"
                text={data.linked_request_json}
              />
            </section>
          )}
          {flowHttp.length > 0 && (
            <>
              <h3>HTTP cùng flow</h3>
              <p className="muted">
                IP bên dưới thuộc giao dịch HTTP cùng flow. Danh tính nguồn của
                cảnh báo TCP được xác minh riêng.
              </p>
              {flowHttp.map((http) => (
                <div key={http.request_id}>
                  <EvidenceFields
                    values={{
                      "Client IP từ NGINX": http.client_ip,
                      "Phương thức": http.http_method,
                      "Đường dẫn": http.uri_path,
                      "Mã phản hồi": http.status_code,
                      "Thời gian xử lý (ms)": http.latency_ms,
                      "Request ID": http.request_id,
                      "Flow ID": http.flow_id,
                      "Transaction ID": http.transaction_id_text ?? http.tx_id,
                      "Tương quan request": http.correlation_status,
                      "Nguồn liên kết": http.sources?.join(", "),
                    }}
                  />
                  <JsonEvidence
                    title="Tương quan của HTTP cùng flow (JSON)"
                    text={http.correlation_json}
                  />
                  <JsonEvidence
                    title="Biên nhận Suricata của HTTP cùng flow (JSON)"
                    text={http.sensor_proof_json}
                  />
                </div>
              ))}
            </>
          )}
          {requestId && /^[a-f0-9]{32}$/.test(requestId) && (
            <RequestAnalysis key={requestId} api={api} requestId={requestId} />
          )}
          {directHttp && (
            <JsonEvidence
              title="Biên nhận Suricata (JSON)"
              text={directHttp.sensor_proof_json}
            />
          )}
          <JsonEvidence
            key={`event-${a.id}`}
            title="Sự kiện chuẩn hóa (JSON)"
            text={data.normalized_json}
            initiallyOpen={!!data.normalized_json}
          />
          <JsonEvidence
            key={`detection-${a.id}`}
            title={
              data.detection_json
                ? "Bằng chứng phát hiện đã lưu (JSON)"
                : "Bản ghi phát hiện riêng (JSON)"
            }
            text={data.detection_json}
            initiallyOpen={!!data.detection_json}
          />
          <RawEvidenceAvailability />
          <h3>Cảnh báo thuộc cùng giao dịch đã xác minh</h3>
          {data.related.map((r) => (
            <button
              className="related-alert"
              key={r.id}
              onClick={() => onSelect(r.id)}
            >
              #{r.id} · {r.rule_name}
              <small>
                {new Date(r.occurred_at).toLocaleString()} · {r.source} ·
                Severity {r.severity}
              </small>
            </button>
          ))}
          {!data.related.length && (
            <p>
              Không có cảnh báo khác được liên kết theo giao dịch.
            </p>
          )}
          <h3>Tác vụ firewall liên kết trực tiếp</h3>
          <button onClick={() => onAudit(id)}>
            Xem audit của cảnh báo #{id}
          </button>
          {data.firewall.map((f) => (
            <article className="panel" key={f.id}>
              <strong>
                #{f.id} · {f.action} ·{" "}
                {(
                  {
                    PENDING: "Đang chờ",
                    SUCCESS: "Thành công",
                    ERROR: "Thất bại",
                  } as Record<string, string>
                )[f.status] ?? f.status}
              </strong>
              <p>
                {f.actor} ·{" "}
                {f.source === "AUTO"
                  ? "Tự động"
                  : f.source === "RESTORE"
                    ? "Hệ thống khôi phục"
                    : f.source === "UI" || f.source === "API"
                      ? "Quản trị viên"
                      : f.source}{" "}
                · {f.reason}
              </p>
              <p>
                Tạo: {new Date(f.created_at).toLocaleString()}
                <br />
                Hoàn tất:{" "}
                {f.completed_at
                  ? new Date(f.completed_at).toLocaleString()
                  : "Chưa hoàn tất"}
              </p>
              {f.details && f.status === "ERROR" && <p>{f.details}</p>}
            </article>
          ))}
          {!data.firewall.length && <p>Chưa có tác vụ liên kết.</p>}
        </>
      )}
    </dialog>
  );
}
