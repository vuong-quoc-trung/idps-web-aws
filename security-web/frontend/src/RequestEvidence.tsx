import { useEffect, useState } from "react";
import { lookupHybrid, type AiResult, type RequestProof } from "./hybridLookup";
import { EvidenceGrid, TechnicalJson, Timestamp } from "./InvestigationDrawer";
import { aiState, decisionLabel, executionLabel, protectionMode, reasonSummaries } from "./decisionPresentation";
import {
  guardedIp,
  identifier,
  presentField,
  type FieldState,
} from "./presentation";

type Api = Parameters<typeof lookupHybrid>[0];
type Execution = {
  id: number;
  action: string;
  status: string;
  created_at?: string | null;
  completed_at?: string | null;
  reason?: string;
  source?: string;
};
export type NetworkEvidence = Record<string, unknown> & {
  status?: string;
  basis?: string;
  verified_client_ip?: string | null;
  fields?: Record<string, FieldState>;
};

export function useRequestAnalysis(api: Api, requestId?: string | null) {
  const [sample, setSample] = useState<{
    id: string;
    result: AiResult | null;
    error?: string;
  }>();
  useEffect(() => {
    if (!requestId || !/^[a-f0-9]{32}$/.test(requestId)) return;
    const controller = new AbortController();
    lookupHybrid(api, requestId, controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) setSample({ id: requestId, result });
      })
      .catch(() => {
        if (!controller.signal.aborted)
          setSample({
            id: requestId,
            result: null,
            error: "Không tải được kết quả phân tích.",
          });
      });
    return () => controller.abort();
  }, [api, requestId]);
  return sample?.id === requestId ? sample : undefined;
}

export function EvidenceTime({
  label,
  value,
}: {
  label: string;
  value?: string | null;
}) {
  return (
    <div className="evidence-time">
      <strong>{label}</strong> <Timestamp value={value} />
    </div>
  );
}

export function NetworkFields({
  network,
  canonical,
}: {
  network?: NetworkEvidence;
  canonical: Record<string, unknown>;
}) {
  const items: [string, string][] = [
    ["IP nguồn mạng", "network_source_ip"],
    ["IP đích mạng", "network_destination_ip"],
    ["Cổng nguồn", "source_port"],
    ["Cổng đích", "destination_port"],
    ["Peer IP", "peer_ip"],
    ["Proxy IP", "proxy_ip"],
    ["Giao diện mạng", "interface"],
  ];
  const protocol = network?.protocol ?? canonical.transport;
  // Student records can report the servlet protocol in the historical transport field.
  const appProtocol =
    typeof protocol === "string" && /^https?(?:\/.*)?$/i.test(protocol);
  const httpEvidence = typeof canonical.http_method === "string";
  const origin = canonical.suricata_origin as
    { post_proxy?: boolean } | undefined;
  return (
    <EvidenceGrid
      values={{
        "Điểm quan sát": network?.observation_point ?? canonical.source,
        "Instance nguồn": canonical.source_instance,
        "Client IP quan sát": network?.observed_client_ip,
        ...Object.fromEntries(
          items.map(([label, key]) => [label, network?.[key]]),
        ),
        "Giao thức mạng": appProtocol ? undefined : protocol,
        "Giao thức ứng dụng": appProtocol
          ? protocol
          : httpEvidence
            ? "HTTP"
            : undefined,
        "Điểm thu Suricata":
          typeof origin?.post_proxy === "boolean"
            ? origin.post_proxy
              ? "Sau proxy"
              : "Ngoài điểm thu sau proxy"
            : undefined,
      }}
      states={{
        ...Object.fromEntries(
          items.map(([label, key]) => [label, network?.fields?.[key]]),
        ),
        "Client IP quan sát": network?.fields?.observed_client_ip,
        "Giao thức mạng": appProtocol ? undefined : network?.fields?.protocol,
      }}
    />
  );
}

export function Attribution({ network }: { network?: NetworkEvidence }) {
  return (
    <div className="attribution-summary">
      <span
        className={
          "badge " + (network?.status === "VERIFIED" ? "good" : "warn")
        }
      >
        {
          presentField(
            null,
            network?.status ? { status: network.status } : undefined,
          ).text
        }
      </span>
      <EvidenceGrid
        values={{
          "Client IP đã xác minh": network?.verified_client_ip,
          "Căn cứ quy thuộc": network?.basis,
        }}
        states={{
          "Client IP đã xác minh": network?.fields?.verified_client_ip,
        }}
      />
    </div>
  );
}

export function HttpFields({
  record,
  txId,
}: {
  record: Record<string, unknown>;
  txId?: unknown;
}) {
  return (
    <EvidenceGrid
      values={{
        "Request ID": record.request_id,
        "Flow ID": identifier(record.flow_id, record.flow_id),
        "Transaction ID": identifier(txId, txId),
        "Phương thức": record.http_method,
        "Đường dẫn": record.uri_path,
        "Mã phản hồi": record.status_code,
        "Thời gian xử lý (ms)": record.latency_ms,
        "Request (byte)": record.request_bytes,
        "Response (byte)": record.response_bytes,
      }}
    />
  );
}

export function LinkedEvidence({ proof }: { proof?: RequestProof | null }) {
  if (!proof) return null;
  return (
    <section className="linked-evidence">
      <h3>Giao dịch liên kết</h3>
      <EvidenceGrid
        values={{
          "Trạng thái liên kết": presentField(null, { status: proof.status })
            .text,
          "Căn cứ liên kết": proof.basis,
          "Request ID": proof.request_id,
          "Flow ID": identifier(proof.flow_id, proof.flow_id),
          "Transaction ID": identifier(proof.tx_id, proof.tx_id),
        }}
      />
      {(
        [
          ["NGINX Edge", proof.edge],
          ["Student Audit", proof.audit],
          ["Suricata Sensor", proof.sensor],
        ] as const
      ).map(([label, record]) => (
        <section key={label} className="observation">
          <h4>{label}</h4>
          {record ? (
            <>
              <EvidenceGrid
                values={{
                  "Instance nguồn": record.source_instance,
                  "Event ID": record.event_id,
                  "Client IP quan sát": record.client_ip,
                  "Peer IP": record.peer_ip,
                  "IP nguồn mạng": record.network_source_ip,
                  "IP đích mạng": record.network_destination_ip,
                  "Cổng nguồn": record.source_port ?? record.src_port,
                  "Cổng đích": record.destination_port ?? record.dest_port,
                  "Giao diện mạng": record.interface,
                  "Giao thức ghi nhận": record.protocol ?? record.transport,
                  "Phương thức": record.http_method,
                  "Đường dẫn": record.uri_path,
                  "Mã phản hồi": record.status_code,
                  "Vai trò": record.role,
                }}
              />
              {typeof record.timestamp === "string" && (
                <EvidenceTime
                  label="Thời điểm nguồn ghi nhận"
                  value={record.timestamp}
                />
              )}
            </>
          ) : (
            <p className="muted">
              {label === "Suricata Sensor" && proof.sensor_status
                ? presentField(null, { status: proof.sensor_status }).text
                : "—"}
            </p>
          )}
        </section>
      ))}
      {!!proof.rules?.length && (
        <ul>
          {proof.rules.map((rule) => (
            <li key={rule.id}>
              #{rule.id} · {rule.source} · {rule.rule_code} · S{rule.severity}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function analysisJson(result?: AiResult | null) {
  return [
    { title: "Tương quan đa nguồn", text: result?.correlation_json },
    { title: "Biên nhận AI", text: result?.receipt_json },
    { title: "Quyết định Hybrid đã lưu", text: result?.hybrid_json },
  ];
}

export function Comparison({ result }: { result: AiResult }) {
  const { score, threshold } = result;
  if (result.status !== "SCORED" || score == null || threshold == null)
    return null;
  return (
    <section
      className="score-comparison"
      aria-label="So sánh điểm AI với ngưỡng"
    >
      <div className="score-values">
        <span>
          Điểm <strong>{String(score)}</strong>
        </span>
        <span>
          Ngưỡng <strong>{String(threshold)}</strong>
        </span>
      </div>
      <div className="score-track" aria-hidden="true">
        <span
          style={{ inlineSize: `${Math.max(0, Math.min(1, score)) * 100}%` }}
        />
        <i
          style={{
            insetInlineStart: `${Math.max(0, Math.min(1, threshold)) * 100}%`,
          }}
        />
      </div>
      <small>
        Điều kiện vượt ngưỡng: điểm &gt; ngưỡng.{" "}
        {result.anomalous === true
          ? "Vượt ngưỡng"
          : result.anomalous === false
            ? "Không vượt ngưỡng"
            : "Chưa xác minh kết quả so sánh"}
      </small>
    </section>
  );
}

export function AiEvidence({
  result,
  pending = false,
  error,
  heading = true,
}: {
  result?: AiResult | null;
  pending?: boolean;
  error?: string;
  heading?: boolean;
}) {
  return (
    <section className="observation-section ai-evidence">
      {heading && <h3>Kết quả phân tích AI</h3>}
      <p className="evidence-status">
        {error ?? (pending ? "Đang tải kết quả phân tích AI…" : result
          ? aiState(result.status)
          : "Chưa có kết quả phân tích AI được liên kết với request này.")}
      </p>
      {result && (
        <>
          <Comparison result={result} />
          <details className="evidence-technical">
            <summary>Chi tiết kỹ thuật</summary>
            {result.observed_at && <EvidenceTime label="Thời điểm NGINX quan sát" value={result.observed_at} />}
            <EvidenceGrid compact values={{
              "Request ID": result.request_id,
              "Phiên bản model": result.model_version,
              "Mã trạng thái": result.status,
              "Client IP quan sát tại NGINX": result.client_ip,
              "Quy thuộc": result.request_evidence?.status,
              "Phương thức": result.http_method,
              "Đường dẫn": result.uri_path,
              "Mã phản hồi": result.status_code,
              "Thời gian xử lý (ms)": result.latency_ms,
              "Flow ID": identifier(result.flow_id, result.flow_id),
              "Transaction ID": identifier(result.tx_id, result.tx_id),
              "Tương quan": result.correlation_status,
              "Nguồn tương quan": result.sources?.join(", ") || undefined,
            }} />
          </details>
        </>
      )}
    </section>
  );
}

export function aiPrefill(admin: boolean, result: AiResult) {
  const proof = result.request_evidence;
  return guardedIp(admin, result.client_ip, {
    status:
      proof?.request_id === result.request_id &&
      proof?.basis === "SIGNED_REQUEST_TRANSACTION"
        ? proof.status
        : undefined,
    verifiedIp: proof?.edge.client_ip,
  });
}

export function DecisionHistory({
  api,
  requestId,
  occurredAt,
  result,
  actions = [],
  scopeReason,
  decisionScope,
  aiScopeStatus,
  ruleEvidence,
  runtimePrevention,
  storedDecision,
}: {
  api: Api;
  requestId?: string | null;
  occurredAt?: string | null;
  result?: AiResult | null;
  actions?: Execution[];
  scopeReason?: string;
  decisionScope?: string;
  aiScopeStatus?: string;
  ruleEvidence?: string;
  runtimePrevention?: { mode?: string; autoBlock?: boolean };
  storedDecision?: { policy_action?: string | null; policy_reasons?: string[] | null; rule_risk?: number | null; updated_at?: string | null };
}) {
  type Incident = {
    request_id: string;
    policy_action?: string;
    policy_reason?: string[];
    updated_at?: string;
    rule_risk_component?: number;
    final_risk?: number;
    rule_sources?: string[];
  };
  type Proposal = {
    id: number;
    request_id: string;
    status: string;
    action_id?: number | null;
  };
  const [readback, setReadback] = useState<{
    id: string;
    incident?: Incident;
    proposals: Proposal[];
  }>();
  useEffect(() => {
    if (!requestId || !/^[a-f0-9]{32}$/.test(requestId)) return;
    const controller = new AbortController();
    api(`/api/hybrid-incidents?request_id=${encodeURIComponent(requestId)}`, {
      signal: controller.signal,
    })
      .then((data) => {
        const dto = data as { incidents: Incident[]; proposals: Proposal[] };
        if (!controller.signal.aborted)
          setReadback({
            id: requestId,
            incident: dto.incidents.find((row) => row.request_id === requestId),
            proposals: dto.proposals.filter(
              (row) => row.request_id === requestId,
            ),
          });
      })
      .catch(() => {
        /* Decision already returned in the investigation DTO remains readable. */
      });
    return () => controller.abort();
  }, [api, requestId]);
  const stored = readback?.id === requestId ? readback : undefined;
  const incident = stored?.incident;
  const reasons = [...new Set(incident?.policy_reason ?? storedDecision?.policy_reasons ?? result?.hybrid_reason ?? [])];
  const history: Execution[] = actions.length
    ? actions
    : (result?.request_evidence?.execution_history ?? []);
  const decision = incident?.policy_action ?? storedDecision?.policy_action ?? result?.hybrid;
  const evaluatedAt = incident?.updated_at ?? storedDecision?.updated_at;
  const ruleRisk = incident?.rule_risk_component ?? storedDecision?.rule_risk;
  const sources = incident?.rule_sources ?? result?.request_evidence?.rules?.map((rule) => rule.source) ?? [];
  const proposals = stored?.proposals ?? [];
  const currentMode = protectionMode(runtimePrevention?.mode);
  const autoBlock = runtimePrevention?.autoBlock;
  const scopeText = scopeReason
    ? presentField(null, { status: "OUTSIDE_OBSERVATION_SCOPE", reason: scopeReason }).reason
    : undefined;
  const technical = {
    decision,
    policy_reasons: reasons,
    mode_at_readback: runtimePrevention?.mode,
    proposals: proposals.length ? proposals : undefined,
    actions: history.length
      ? history.map(({ id, action, status, reason }) => ({ id, action, status, reason }))
      : undefined,
  };

  return (
    <div className="decision-sections">
      <section className="observation-section">
        <h3>Kết quả đánh giá</h3>
        {decision
          ? <span className="badge">{decisionLabel(decision)}</span>
          : <p className="muted">Chưa có kết quả đánh giá được liên kết.</p>}
        {decisionScope && decision && <p className="muted">{decisionScope}</p>}
        <EvidenceGrid compact values={{
          "Điểm rủi ro tổng hợp": incident?.final_risk,
          "Điểm rủi ro từ luật": ruleRisk,
          "Bằng chứng phát hiện": ruleEvidence,
          "Nguồn bằng chứng": [...new Set(sources)].join(", ") || undefined,
        }} />
        {occurredAt && <EvidenceTime label="Thời điểm sự kiện" value={occurredAt} />}
        {evaluatedAt && <EvidenceTime label="Thời điểm cập nhật đánh giá" value={evaluatedAt} />}
      </section>
      <section className="observation-section">
        <h3>Chế độ bảo vệ</h3>
        {currentMode || autoBlock != null ? <EvidenceGrid compact values={{
          "Chế độ hiện tại": currentMode,
          "Tự động chặn hiện tại": autoBlock == null ? undefined : autoBlock ? "Bật" : "Tắt",
        }} /> : <p className="muted">Chưa có cấu hình hiện tại trong phần chi tiết này.</p>}
        <p className="muted">AI chỉ tư vấn, tối đa Cảnh báo.</p>
      </section>
      <section className="observation-section">
        <h3>Cơ sở của quyết định</h3>
        {(aiScopeStatus || result?.status) && <p>{aiState(aiScopeStatus ?? result?.status)}</p>}
        {scopeText && <p className="muted">{scopeText}</p>}
        {reasons.length > 0
          ? <ul className="decision-reasons">{reasonSummaries(reasons).map((reason) => <li key={reason}>{reason}</li>)}</ul>
          : <p className="muted">Chưa có lý do được lưu trong bản ghi.</p>}
        {(decision || reasons.length > 0 || proposals.length > 0 || history.length > 0) && (
          <TechnicalJson records={[{ title: "Chi tiết kỹ thuật của quyết định", text: JSON.stringify(technical, null, 2) }]} />
        )}
      </section>
      <section className="observation-section">
        <h3>Lịch sử thực thi</h3>
        {history.length ? history.map((row) => (
          <div className="execution-entry" key={row.id}>
            <h4>Thao tác #{row.id}</h4>
            <EvidenceGrid compact values={{
              "Thao tác được cấp quyền": row.action === "BLOCK" ? "Chặn IP" : row.action === "UNBLOCK" ? "Bỏ chặn IP" : undefined,
              "Kết quả thực thi": executionLabel(row.status),
            }} />
            {row.created_at && <EvidenceTime label="Thời điểm tạo thao tác" value={row.created_at} />}
            {row.completed_at && <EvidenceTime label="Thời điểm hoàn tất" value={row.completed_at} />}
            {row.reason && <p className="muted">{row.reason}</p>}
          </div>
        )) : <p className="muted">Chưa có thao tác thực thi được ghi nhận.</p>}
      </section>
    </div>
  );
}
