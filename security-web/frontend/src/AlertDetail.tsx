import { decisionLabel } from "./decisionPresentation";
import {
  LinkedEvidenceEmpty,
  RelatedActivity,
  type RelatedNavigation,
} from "./RelatedActivity";
import { aiAlertSeed, auditGroupSeed, directInvestigationSeed, networkSeed, type AuditGroup } from "./relatedActivity";
import { aiAlertContext, aiAlertEndpoint, type AiAlertContext } from "./aiAlertContext";
import { DirectObservation } from "./DirectObservation";
import { SourceLabel } from "./SourceLabel";
import { presentField } from "./presentation";
import { useEffect, useState } from "react";
import {
  AlertTriage,
  type TriageAlert,
  type TriageHistory,
} from "./AlertTriage";
import { applicationEvidence } from "./applicationEvidence";
import {
  EvidenceGrid,
  InvestigationDrawer,
  TechnicalJson,
  Timestamp,
} from "./InvestigationDrawer";
import {
  AiEvidence,
  analysisJson,
  Attribution,
  DecisionHistory,
  EvidenceTime,
  HttpFields,
  LinkedEvidence,
  NetworkFields,
  useRequestAnalysis,
  type NetworkEvidence,
} from "./RequestEvidence";
import type { RequestProof } from "./hybridLookup";
import { evidenceObject, guardedIp, identifier } from "./presentation";

type DirectRequestEvidence = {
  status: string;
  reason?: string;
  scope: "INVESTIGATION_ONLY";
  prevention_eligible: false;
  basis?: string;
  request_id?: string;
  client_ip?: string;
  flow_id?: string;
  tx_id?: string;
  edge?: Record<string, unknown>;
  audit?: Record<string, unknown>;
  hybrid?: {
    policy_action?: string | null;
    policy_reasons?: string[] | null;
    rule_risk?: number | null;
    updated_at?: string | null;
  } | null;
};

type Detail = {
  public_auto_check?: { reason: string; risk: number; threshold: number };
  direct_request_evidence?: DirectRequestEvidence | null;
  sensor_http_observation?: SensorHttpObservation | null;
  request_analysis?: {
    request_id: string;
    policy_action?: string | null;
    policy_reasons?: string[] | null;
    rule_risk?: number | null;
    updated_at?: string | null;
    model_status?: string | null;
    model_version?: string | null;
    score?: number | null;
    threshold?: number | null;
    disposition?: string | null;
  } | null;
  sensor_siblings?: { id_text: string; rule_code: string; severity: number; occurred_at: string }[] | null;
  linked_request_json?: string | null;
  linked_request_evidence?: RequestProof | null;
  investigation?: {
    normalized?: Record<string, unknown> | null;
    network: NetworkEvidence;
    student_audit_group?: AuditGroup | null;
  };
  normalized_json?: string | null;
  detection_json?: string | null;
  rule_id?: string | null;
  triage_history: TriageHistory[];
  link?: {
    basis: string;
    request_id: string | null;
    flow_id: string | null;
    tx_id: number | null;
    transaction_id_text?: string | null;
  } | null;
  suricata_http?: (Record<string, unknown> & {
    basis: "FLOW_CONTEXT" | "SENSOR_TRANSACTION";
    request_id: string;
    correlation_status: string;
    tx_id: number;
    transaction_id_text?: string;
    correlation_json?: string | null;
    sensor_proof_json?: string | null;
  })[];
  alert: TriageAlert & {
    id: number;
    occurred_at: string;
    source: string;
    severity: number;
    src_ip: string | null;
    client_ip?: string | null;
    ai_context?: AiAlertContext | null;
    client_ip_verified?: boolean | null;
    action: string;
    evidence: string;
    rule_name: string;
    category?: string | null;
    signature?: string | null;
    suricata_post_proxy?: boolean | null;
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
    created_at: string;
    completed_at: string | null;
  }[];
};

type SensorHttpObservation = {
  status: string;
  reason?: string;
  provenance?: string;
  observation_leg?: "signed" | "direct";
  source_instance?: string;
  event_id?: string;
  flow_id?: string;
  transaction_id_text?: string;
  http_method?: string | null;
  status_code?: number | null;
  uri_path?: string | null;
  uri_status?: string;
  cross_source_status?: string;
  cross_source_reason?: string;
  metadata_status?: string;
  sensor_http?: {
    query_present?: boolean | null;
    request_media_type?: string | null;
    response_media_type?: string | null;
  } | null;
};

const mediaLabels: Record<string, string> = {
  JSON: "JSON", FORM: "Form URL-encoded", MULTIPART: "Multipart",
  XML: "XML", OTHER_OR_ABSENT: "Loại khác hoặc không có",
};

function SensorHttpPanel({ row }: { row: SensorHttpObservation }) {
  const media = row.sensor_http;
  const legacy = row.metadata_status === "NOT_RETAINED_IN_LEGACY_NORMALIZATION";
  return (
    <section className="observation-section">
      <h3>HTTP tại sensor</h3>
      <p className="muted">Bản ghi sidecar cùng thế hệ sensor, kết nối và giao dịch.</p>
      <EvidenceGrid compact values={{
        "Giao thức ứng dụng": "HTTP",
        "Nhánh quan sát": row.observation_leg === "direct" ? "Trực tiếp sau TLS" : "Có ký sau TLS",
        "Phương thức": row.http_method,
        "Mã HTTP": row.status_code,
        "Tuyến đã lọc": row.uri_path,
        "Có tham số truy vấn": media?.query_present == null ? undefined : media.query_present ? "Có" : "Không",
        "Loại nội dung yêu cầu": mediaLabels[media?.request_media_type ?? ""],
        "Loại nội dung phản hồi": mediaLabels[media?.response_media_type ?? ""],
      }} states={{
        "Tuyến đã lọc": row.uri_status ? {status: row.uri_status} : undefined,
      }} />
      {legacy && <p className="muted">Bộ chuẩn hóa trước đây chưa lưu loại nội dung và chỉ dấu tham số truy vấn.</p>}
    </section>
  );
}

function TriggerAuditRequest({trigger, title}: {
  trigger: NonNullable<AuditGroup["trigger"]>;
  title: string;
}) {
  return (
    <section className="observation-section">
      <h3>{title}</h3>
      <EvidenceGrid compact values={{
        "Request ID": trigger.request_id,
        "Mã sự kiện": trigger.event_id,
        "Instance nguồn": trigger.source_instance,
        "Phương thức": trigger.http_method,
        "Tuyến đã lọc": trigger.uri_path,
        "Mã HTTP": trigger.status_code,
        "Vai trò": trigger.role,
        "Kết quả audit": trigger.outcome,
        "Nguồn bằng chứng": trigger.provenance,
      }} />
      {typeof trigger.timestamp === "string" &&
        <EvidenceTime label="Thời điểm request" value={trigger.timestamp} />}
    </section>
  );
}

const autoReason: Record<string, string> = {
  ACTIVE_ADMIN_IP: "Bỏ qua tự động chặn: IP trùng với phiên Quản trị viên đang hoạt động (chống tự khóa).",
  ADMIN_ORIGIN_UNVERIFIED: "Tạm dừng vì chưa xác minh được địa chỉ của phiên quản trị.",
  PROTECTED_OR_OUTSIDE_PUBLIC_SCOPE: "Địa chỉ được bảo vệ hoặc ngoài phạm vi chặn công khai.",
  STALE_OR_PRE_CUTOVER: "Cảnh báo đã cũ hoặc phát sinh trước khi kích hoạt profile.",
  INSUFFICIENT_RULE_ATTRIBUTION: "Chưa có đủ bằng chứng gắn luật với địa chỉ nguồn tại biên.",
  AUTO_PROFILE_UNAVAILABLE: "Profile tự động chặn chưa sẵn sàng.",
  RULE_CHECKS_PASSED: "Bằng chứng hiện tại đủ điều kiện để xét chặn. Xem lịch sử thực thi để đối chiếu.",
};

export function manualIPv4(value?: string | null): string | null {
  if (!value || !/^(?:\d{1,3}\.){3}\d{1,3}$/.test(value)) return null;
  const [a, b, c, d] = value.split(".").map(Number);
  if ([a, b, c, d].some((byte) => byte > 255) || a === 0 || a === 10 || a === 127 || a >= 224
      || a === 169 && b === 254 || a === 172 && b >= 16 && b <= 31
      || a === 192 && (b === 168 || b === 0 && (c === 0 || c === 2) || b === 88 && c === 99)
      || a === 100 && b >= 64 && b < 128 || a === 198 && (b === 18 || b === 19 || b === 51 && c === 100)
      || a === 203 && b === 0 && c === 113) return null;
  return value;
}

export function AlertDetail({
  id,
  api,
  runtimePrevention,
  relatedNavigation,
  onClose,
  onSelect,
  onAudit,
  onBlock,
  manualReady,
  admin,
  onChanged,
}: {
  id: string;
  relatedNavigation: RelatedNavigation;
  api: (path: string, options?: RequestInit) => Promise<any>;
  runtimePrevention?: { mode?: string; autoBlock?: boolean };
  admin: boolean;
  onChanged: () => void;
  onClose: () => void;
  onSelect: (id: number) => void;
  onAudit: (id: string) => void;
  onBlock?: (alert: Detail["alert"]) => Promise<void>;
  manualReady?: boolean;
}) {
  const [load, setLoad] = useState<{
    id: string;
    data?: Detail;
    error?: string;
  }>();
  const [actionError, setActionError] = useState("");
  const [blocking, setBlocking] = useState(false);
  const [manualForm, setManualForm] = useState(false);
  const [manualReason, setManualReason] = useState("");
  const [manualTtl, setManualTtl] = useState(300);
  const [manualNotice, setManualNotice] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    api(`/api/alerts/${id}`, { signal: controller.signal })
      .then((data: Detail) => {
        if (!controller.signal.aborted) setLoad({ id, data });
      })
      .catch((error: Error) => {
        if (!controller.signal.aborted) setLoad({ id, error: error.message });
      });
    return () => controller.abort();
  }, [id, api]);
  const data = load?.id === id ? load.data : undefined;
  const a = data?.alert;
  const net = data?.investigation?.network;
  const sensorHttp = data?.sensor_http_observation;
  const directSensor = sensorHttp?.observation_leg === "direct";
  const directProof = directSensor ? data?.direct_request_evidence : undefined;
  const directSeed = directInvestigationSeed(directProof);
  const aggregate = net?.canonical_scope === "TRIGGER_REQUEST";
  const auditGroup = data?.investigation?.student_audit_group;
  const groupSeed = auditGroupSeed(auditGroup);
  const trigger = auditGroup?.trigger;
  const triggerAnalysis = trigger?.request_id && trigger.request_id === data?.request_analysis?.request_id
    ? data?.request_analysis : undefined;
  const groupReason = auditGroup?.subject_scope === "ACTOR_GROUP"
    ? "Cảnh báo gom theo actor và có thể gồm nhiều IP. Không có một IP đại diện để tra cứu."
    : "Bản ghi không có IP quan sát hợp lệ của chủ thể cảnh báo.";
  const canonical = {
    ...(data?.investigation?.normalized ?? {}),
    ...evidenceObject(data?.normalized_json),
  };
  const exact = (data?.suricata_http ?? []).filter(
    (row) =>
      row.basis === "SENSOR_TRANSACTION" &&
      row.correlation_status === "MATCHED",
  );
  const requestId =
    !aggregate && !directSensor && data?.link?.basis !== "FLOW_CONTEXT"
      ? a?.source === "SURICATA"
        ? exact.length === 1
          ? exact[0].request_id
          : undefined
        : data?.link?.basis === "REQUEST_ID"
          ? data.link.request_id
          : undefined
      : undefined;
  const aiContext = aiAlertContext(a?.source, a?.ai_context);
  const aiSeed = aiAlertSeed(aiContext);
  const analysis = useRequestAnalysis(api, requestId);
  const source = a?.source === "AI" ? null : guardedIp(
    admin,
    a?.client_ip_verified === true ? a.client_ip : null,
    { status: net?.status, verifiedIp: net?.verified_client_ip },
  );
  const app = a ? applicationEvidence(a.evidence) : null;
  const candidate = source ?? directSeed?.ip ?? aiSeed?.ip
    ?? (a?.source === "NGINX" ? a.src_ip : groupSeed?.ip);
  const manualTarget = manualIPv4(candidate);
  const canBlock = !!(manualReady && manualTarget || onBlock && source && a?.src_ip === source);
  const flow =
    data?.suricata_http?.filter((row) => row.basis === "FLOW_CONTEXT") ?? [];
  const txId = identifier(data?.link?.transaction_id_text, data?.link?.tx_id);
  const rawDetection = evidenceObject(data?.detection_json ?? a?.evidence);
  const aggregateWindow =
    typeof rawDetection.window_seconds === "number"
      ? rawDetection.window_seconds
      : undefined;
  const aggregateCount =
    typeof rawDetection.event_count === "number"
      ? rawDetection.event_count
      : undefined;
  const policy =
    typeof rawDetection.recommended_action === "string"
      ? rawDetection.recommended_action
      : undefined;
  const direct = {
    ...canonical,
    request_id:
      data?.link?.basis === "FLOW_CONTEXT" ? undefined : canonical.request_id,
    flow_id: canonical.flow_id ?? data?.link?.flow_id,
  };
  const hasLinked = !!(
    data?.linked_request_evidence ||
    flow.length ||
    exact.length ||
    data?.related.length ||
    analysis?.result
  );
  const origin = canonical.suricata_origin as
    { post_proxy?: boolean } | undefined;
  const seed = aiSeed ?? directSeed ?? groupSeed ?? networkSeed(
    net,
    origin?.post_proxy === false || a?.suricata_post_proxy === false,
  );
  return (
    <InvestigationDrawer
      title={`Cảnh báo #${String(id).padStart(5, "0")}`}
      subtitle={a?.rule_name}
      occurredAt={a?.occurred_at}
      onClose={onClose}
      onBack={relatedNavigation.onBack}
      initialTab={relatedNavigation.initialTab}
      error={actionError || (load?.id === id ? load.error : undefined)}
      meta={
        a && (
          <>
            <span className={`badge severity severity-${a.severity}`}>
              S{a.severity}
            </span>
            <SourceLabel source={a.source} />
            {directSeed && <span className="badge good">Client IP đã xác minh để điều tra</span>}
            {aiSeed && <span className="badge">{aiSeed.role}</span>}
            {!directSeed && !aiSeed && net?.status && (
              <span
                className={`badge ${net.status === "VERIFIED" ? "good" : "warn"}`}
              >
                {presentField(null, { status: net.status }).text}
              </span>
            )}
            {analysis?.result?.hybrid && (
              <span className="badge">Hybrid · {decisionLabel(analysis.result.hybrid)}</span>
            )}
          </>
        )
      }
      action={
        a && admin && (
          <button
            type="button"
            className="primary"
            disabled={blocking || !canBlock}
            title={!canBlock ? "Cần IPv4 nguồn phù hợp và firewall sẵn sàng" : undefined}
            onClick={async () => {
              if (manualReady && manualTarget) {
                setManualReason(a.rule_name);
                setManualNotice("");
                setActionError("");
                setManualForm(!manualForm);
                return;
              }
              if (!onBlock || !a || !source || a.src_ip !== source) return;
              setBlocking(true);
              try {
                await onBlock(a);
              } catch (e) {
                setActionError((e as Error).message);
              } finally {
                setBlocking(false);
              }
            }}
          >
            Chặn thủ công
          </button>
        )
      }
      actionForm={manualTarget && manualForm && (
        <form className="filters" onSubmit={async (event) => {
          event.preventDefault();
          setBlocking(true);
          setActionError("");
          try {
            const reply = await api("/api/blocked-ips", {
              method: "POST",
              body: JSON.stringify({ ip: manualTarget, manual_alert_id: Number(id), reason: manualReason.trim(), ttl_seconds: manualTtl }),
            });
            setManualNotice(`Yêu cầu #${reply.id} đang chờ xác nhận từ firewall.`);
            setManualForm(false);
            onChanged();
          } catch (error) {
            setActionError((error as Error).message);
          } finally {
            setBlocking(false);
          }
        }}>
          <strong>Chặn {manualTarget} trên hai website AWS</strong>
          <label>Lý do<input value={manualReason} onChange={(e) => setManualReason(e.target.value)} maxLength={500} required /></label>
          <label>Thời hạn<select value={manualTtl} onChange={(e) => setManualTtl(Number(e.target.value))}>
            <option value={60}>1 phút</option><option value={300}>5 phút</option>
            <option value={900}>15 phút</option><option value={3600}>1 giờ</option>
          </select></label>
          <button type="submit" className="primary" disabled={blocking || !manualReason.trim()}>Xác nhận chặn</button>
          <button type="button" onClick={() => setManualForm(false)}>Hủy</button>
        </form>
      )}
      actionNotice={manualNotice}
      panels={
        a && data
          ? [
              <>
                {aiContext ? (
                  <section className="observation-section">
                    <h3>Kết quả AI tư vấn</h3>
                    <EvidenceGrid compact values={{
                      "Request ID": aiContext.request_id,
                      "Mô hình": aiContext.model_id,
                      "Điểm AI": aiContext.score,
                      "Điều kiện cảnh báo": `${aiContext.operator} ${aiContext.threshold}`,
                      "Tuyến": aiContext.leg,
                      "Quyền AI": "Tư vấn · tối đa ALERT",
                    }} />
                  </section>
                ) : aggregate && app ? (
                  <>
                  <section className="observation-section aggregate-summary">
                    <h3>Tổng hợp hành vi</h3>
                    {app.reason !== "—" && <p>{app.reason}</p>}
                    <EvidenceGrid
                      compact
                      values={{
                        "Rule ID / SID": data.rule_id ?? app.code,
                        "Số sự kiện trong cửa sổ": rawDetection.window_event_count ?? aggregateCount,
                        "Số sự kiện cao nhất": rawDetection.window_event_count != null &&
                          rawDetection.window_event_count !== aggregateCount ? aggregateCount : undefined,
                        "Cửa sổ (giây)": aggregateWindow,
                        "Ngưỡng ghi trong bằng chứng": rawDetection.threshold,
                        "Phạm vi gom nhóm": auditGroup?.subject_scope === "IP_GROUP" ? "Theo IP"
                          : auditGroup?.subject_scope === "ACTOR_GROUP" ? "Theo actor" : undefined,
                        "IP chủ thể quan sát được": groupSeed?.ip,
                        "Nguồn IP chủ thể": groupSeed ? auditGroup?.subject_provenance : undefined,
                        Endpoint:
                          app.endpoint !== "—" ? app.endpoint : undefined,
                        "Chính sách": policy,
                      }}
                    />
                    {app.first && (
                      <EvidenceTime label="Lần đầu" value={app.first} />
                    )}
                    {app.last && (
                      <EvidenceTime label="Gần nhất" value={app.last} />
                    )}
                    {auditGroup && !groupSeed && <p className="muted">{groupReason}</p>}
                  </section>
                  {trigger && <TriggerAuditRequest trigger={trigger} title="Request kích hoạt" />}
                  </>
                ) : (
                  <>
                    <section className="obs-detection">
                      <h3>Phát hiện</h3>
                      <EvidenceGrid
                        compact
                        values={{
                          "Rule ID / SID": data.rule_id ?? app?.code,
                          "Revision tại sensor": canonical.sensor_rule_revision,
                          "Nhóm phát hiện": rawDetection.category ?? a.category,
                          "Hành động phát hiện": a.action,
                          "Lý do":
                            typeof rawDetection.reason === "string"
                              ? rawDetection.reason
                              : a.signature === a.rule_name
                                ? undefined
                                : a.signature,
                        }}
                        states={a.source === "SURICATA" && canonical.sensor_rule_revision == null
                          ? {"Revision tại sensor": {status:"MISSING",reason:"NO_RETAINED_NATIVE_RULE_REVISION"}}
                          : undefined}
                      />
                    </section>
                    <DirectObservation
                      source={a.source}
                      canonical={direct}
                      network={net}
                      txId={txId}
                    />
                    {sensorHttp?.status === "OBSERVED" && <SensorHttpPanel row={sensorHttp} />}
                  </>
                )}
              </>,
              <>
                {!aiContext && !sensorHttp && !auditGroup && <LinkedEvidenceEmpty
                  basis={data.link?.basis ?? net?.basis}
                  attribution={net?.status}
                  correlation={analysis?.result?.correlation_status}
                  sensorStatus={data.linked_request_evidence?.sensor_status}
                  hasHttp={exact.length > 0 || flow.length > 0}
                  hasEvidence={hasLinked}
                />}
                {aiContext && (
                  <section className="observation-section">
                    <h3>Request liên kết tại NGINX Edge</h3>
                    <EvidenceGrid compact values={{
                      "Request ID": aiContext.request_id,
                      "Client IP quan sát": aiContext.client_ip,
                      "Endpoint": aiAlertEndpoint(aiContext),
                      "Căn cứ": aiContext.basis,
                      "Phạm vi": "Chỉ phục vụ điều tra",
                    }} />
                  </section>
                )}
                {sensorHttp && (
                  <section className="observation-section">
                    <h3>{sensorHttp.status === "OBSERVED" ? "Liên kết chính xác tại sensor" : "Bản ghi HTTP tại sensor"}</h3>
                    <EvidenceGrid compact values={{
                      "Flow ID": sensorHttp.flow_id,
                      "Transaction ID": sensorHttp.transaction_id_text,
                      "Đối chiếu qua nguồn": undefined,
                    }} states={{"Đối chiếu qua nguồn":{
                      status: directProof?.status ?? sensorHttp.cross_source_status ?? sensorHttp.status,
                      reason: directProof?.reason ?? (directSeed ? undefined : sensorHttp.cross_source_reason ?? sensorHttp.reason),
                    }}} />
                    {!directSeed && <Attribution network={net} />}
                    {!!data.sensor_siblings?.length && (
                      <div>
                        <h4>Cảnh báo khác cùng giao dịch tại sensor</h4>
                        {data.sensor_siblings.map((item) => (
                          <button className="related-alert" key={item.id_text}
                            onClick={() => relatedNavigation.onOpen({kind:"alerts",ref:item.id_text})}>
                            #{item.id_text} · {item.rule_code} · S{item.severity}
                          </button>
                        ))}
                      </div>
                    )}
                  </section>
                )}
                {directSeed && directProof && (
                  <section className="observation-section">
                    <h3>Giao dịch đã xác minh qua các nguồn</h3>
                    <EvidenceGrid compact values={{
                      "Client IP đã xác minh": directSeed.ip,
                      "Request ID": directProof.request_id,
                      "Flow ID": directProof.flow_id,
                      "Transaction ID": directProof.tx_id,
                      "Căn cứ": directProof.basis,
                      "Phạm vi": "Chỉ phục vụ điều tra",
                    }} />
                    {([["NGINX Edge", directProof.edge], ["Student Audit", directProof.audit]] as const)
                      .map(([label, record]) => record && (
                        <section key={label}>
                          <h4>{label}</h4>
                          <EvidenceGrid compact values={{
                            "Instance nguồn": record.source_instance,
                            "Mã sự kiện": record.event_id,
                            "Phương thức": record.http_method,
                            "Tuyến đã lọc": record.uri_path,
                            "Mã HTTP": record.status_code,
                          }} />
                        </section>
                    ))}
                  </section>
                )}
                {hasLinked && !sensorHttp && !aiContext && <Attribution network={net} />}
                {auditGroup && (
                  <section className="observation-section">
                    <h3>Bằng chứng cảnh báo tổng hợp</h3>
                    <p>Cảnh báo được tổng hợp từ nhiều sự kiện liên quan, không đại diện cho một request duy nhất.</p>
                    <EvidenceGrid compact values={{
                      "Số sự kiện trong cửa sổ": rawDetection.window_event_count ?? aggregateCount,
                      "Cửa sổ (giây)": aggregateWindow,
                      "Phạm vi gom nhóm": auditGroup.subject_scope === "ACTOR_GROUP" ? "Theo tài khoản" : "Theo IP",
                    }} />
                    {app?.first && <EvidenceTime label="Quan sát lần đầu" value={app.first} />}
                    {app?.last && <EvidenceTime label="Quan sát gần nhất" value={app.last} />}
                    {trigger
                      ? <TriggerAuditRequest trigger={trigger} title="Request kích hoạt đã đối chiếu" />
                      : <p className="muted">{auditGroup.trigger_reason === "NO_UNIQUE_AUDIT_TRIGGER_EVENT"
                        ? "Có liên kết request đã lưu. Chưa có bản ghi Student Audit khớp duy nhất."
                        : "Chưa có dữ liệu chi tiết từng sự kiện được lưu cho cảnh báo này."}</p>}
                  </section>
                )}
                {(!auditGroup || trigger) && <LinkedEvidence proof={data.linked_request_evidence} />}
                {!!flow.length && (
                  <section>
                    <h3>HTTP cùng flow</h3>
                    <p className="muted">
                      Phạm vi FLOW_CONTEXT. Các dòng sau mô tả giao dịch HTTP
                      riêng.
                    </p>
                    {flow.map((row) => (
                      <section className="observation" key={row.request_id}>
                        <HttpFields
                          record={row}
                          txId={identifier(row.transaction_id_text, row.tx_id)}
                        />
                        <EvidenceGrid
                          values={{
                            "Client IP tại NGINX": row.client_ip,
                            "Tương quan": row.correlation_status,
                            Provenance: row.basis,
                          }}
                        />
                      </section>
                    ))}
                  </section>
                )}
                {requestId && !aiContext && <AiEvidence result={analysis?.result} error={analysis?.error}
                  pending={analysis === undefined && /^[a-f0-9]{32}$/.test(requestId)} />}
                {(!auditGroup || trigger) && !!data.related.length && (
                  <section>
                    <h3>Cảnh báo cùng giao dịch</h3>
                    {data.related.map((r) => (
                      <button
                        className="related-alert"
                        key={r.id}
                        onClick={() => onSelect(r.id)}
                      >
                        #{r.id} · {r.rule_name}{" "}
                        <small>
                          <Timestamp value={r.occurred_at} /> · {r.source} · S
                          {r.severity}
                        </small>
                      </button>
                    ))}
                  </section>
                )}
              </>,
              <RelatedActivity
                api={api}
                seed={seed}
                record={{ kind: "alerts", source: a.source, ref: id }}
                navigation={relatedNavigation}
                unavailableReason={auditGroup ? groupReason : directSensor ? presentField(null, {
                  status: directProof?.status ?? "UNVERIFIED",
                  reason: directProof?.reason ?? "NO_EXACT_CLIENT_PROOF",
                }).reason : undefined}
              />,
              <>
                {data.public_auto_check && <section className="observation-section">
                  <h3>Kiểm tra chính sách tự động hiện tại</h3>
                  <p>{autoReason[data.public_auto_check.reason] ?? data.public_auto_check.reason}
                    {" · "}{data.public_auto_check.risk}/{data.public_auto_check.threshold}</p>
                </section>}
                <DecisionHistory
                  api={api}
                  requestId={requestId}
                  occurredAt={a.occurred_at}
                  result={analysis?.result}
                  actions={data.firewall}
                  ruleEvidence={data.rule_id ? `${data.rule_id} · S${a.severity} · ${a.action}` : undefined}
                  scopeReason={directSensor ? sensorHttp?.cross_source_reason : undefined}
                  runtimePrevention={runtimePrevention}
                  decisionScope={auditGroup ? "Quyết định dưới đây thuộc request kích hoạt đã lưu." : undefined}
                  aiScopeStatus={triggerAnalysis?.model_status ?? undefined}
                  storedDecision={auditGroup ? triggerAnalysis
                    : directSeed ? directProof?.hybrid ?? undefined
                    : requestId && data.request_analysis?.request_id === requestId
                      ? data.request_analysis : undefined}
                />
                <button type="button" onClick={() => onAudit(id)}>
                  Xem nhật ký cảnh báo #{id}
                </button>
                <AlertTriage
                  key={a.id}
                  initial={a}
                  history={data.triage_history ?? []}
                  admin={admin}
                  api={api}
                  onChanged={onChanged}
                />
              </>,
              <>
                <EvidenceGrid
                  compact
                  values={{ "Instance nguồn": canonical.source_instance }}
                />
                <TechnicalJson
                  records={[
                    {
                      title: auditGroup ? "Request kích hoạt đã lọc" : "Sự kiện chuẩn hóa",
                      text: auditGroup ? (trigger ? JSON.stringify(trigger, null, 2) : undefined) : data.normalized_json,
                    },
                    {
                      title: "Phạm vi chủ thể cảnh báo và nguồn gốc",
                      text: auditGroup ? JSON.stringify({
                        subject_scope: auditGroup.subject_scope,
                        subject_status: auditGroup.subject_status,
                        subject_provenance: auditGroup.subject_provenance,
                        subject_ip: auditGroup.subject_ip,
                        trigger_reason: auditGroup.trigger_reason,
                        prevention_eligible: auditGroup.prevention_eligible,
                      }, null, 2) : undefined,
                    },
                    {
                      title: "Bằng chứng phát hiện đã lưu",
                      text: data.detection_json,
                    },
                    {
                      title: "Provenance của giao dịch liên kết",
                      text: data.linked_request_json,
                    },
                    {
                      title: "Projection HTTP tại sensor",
                      text: sensorHttp ? JSON.stringify(sensorHttp, null, 2) : undefined,
                    },
                    {
                      title: "Bằng chứng điều tra chéo nguồn",
                      text: directProof ? JSON.stringify(directProof, null, 2) : undefined,
                    },
                    ...analysisJson(analysis?.result),
                    ...(data.suricata_http ?? []).flatMap((r) => [
                      {
                        title: "Tương quan Suricata · " + r.request_id,
                        text: r.correlation_json,
                      },
                      {
                        title: "Biên nhận Suricata · " + r.request_id,
                        text: r.sensor_proof_json,
                      },
                    ]),
                  ]}
                />
              </>,
            ]
          : undefined
      }
    />
  );
}
