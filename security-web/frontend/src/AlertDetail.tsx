import {
  LinkedEvidenceEmpty,
  RelatedActivity,
  type RelatedNavigation,
} from "./RelatedActivity";
import { networkSeed } from "./relatedActivity";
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
  AiFields,
  AiLink,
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

type Detail = {
  linked_request_json?: string | null;
  linked_request_evidence?: RequestProof | null;
  investigation?: {
    normalized?: Record<string, unknown> | null;
    network: NetworkEvidence;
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
    client_ip_verified?: boolean | null;
    action: string;
    evidence: string;
    rule_name: string;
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

export function AlertDetail({
  id,
  api,
  relatedNavigation,
  onClose,
  onSelect,
  onAudit,
  onBlock,
  onOpenManualBlock,
  admin,
  onChanged,
}: {
  id: string;
  relatedNavigation: RelatedNavigation;
  api: (path: string, options?: RequestInit) => Promise<any>;
  admin: boolean;
  onChanged: () => void;
  onClose: () => void;
  onSelect: (id: number) => void;
  onAudit: (id: string) => void;
  onBlock?: (alert: Detail["alert"]) => Promise<void>;
  onOpenManualBlock?: (source: string | null) => void;
}) {
  const [load, setLoad] = useState<{
    id: string;
    data?: Detail;
    error?: string;
  }>();
  const [actionError, setActionError] = useState("");
  const [blocking, setBlocking] = useState(false);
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
  const aggregate = net?.canonical_scope === "TRIGGER_REQUEST";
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
    !aggregate && data?.link?.basis !== "FLOW_CONTEXT"
      ? a?.source === "SURICATA"
        ? exact.length === 1
          ? exact[0].request_id
          : undefined
        : data?.link?.basis === "REQUEST_ID"
          ? data.link.request_id
          : undefined
      : undefined;
  const analysis = useRequestAnalysis(api, requestId);
  const source = guardedIp(
    admin,
    a?.client_ip_verified === true ? a.client_ip : null,
    { status: net?.status, verifiedIp: net?.verified_client_ip },
  );
  const app = a ? applicationEvidence(a.evidence) : null;
  const showBlock =
    admin && (onOpenManualBlock || (onBlock && source && a?.src_ip === source));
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
  const seed = networkSeed(
    net,
    origin?.post_proxy === false || a?.suricata_post_proxy === false,
  );
  return (
    <InvestigationDrawer
      title={`Cảnh báo #${id}`}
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
            {net?.status && (
              <span
                className={`badge ${net.status === "VERIFIED" ? "good" : "warn"}`}
              >
                {presentField(null, { status: net.status }).text}
              </span>
            )}
            {analysis?.result?.hybrid && (
              <span className="badge">Hybrid · {analysis.result.hybrid}</span>
            )}
          </>
        )
      }
      action={
        showBlock && (
          <button
            type="button"
            disabled={blocking}
            onClick={async () => {
              if (onOpenManualBlock) {
                onOpenManualBlock(source);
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
      panels={
        a && data
          ? [
              <>
                {aggregate && app ? (
                  <section className="observation-section aggregate-summary">
                    <h3>Tổng hợp hành vi</h3>
                    {app.reason !== "—" && <p>{app.reason}</p>}
                    <EvidenceGrid
                      compact
                      values={{
                        "Rule ID / SID": data.rule_id ?? app.code,
                        "Số sự kiện trong cửa sổ": aggregateCount,
                        "Cửa sổ (giây)": aggregateWindow,
                        Endpoint:
                          app.endpoint !== "—" ? app.endpoint : undefined,
                        "Phạm vi":
                          "Cảnh báo tổng hợp · bằng chứng request kích hoạt lưu riêng",
                        "Chính sách": policy,
                      }}
                    />
                    {app.first && (
                      <EvidenceTime label="Lần đầu" value={app.first} />
                    )}
                    {app.last && (
                      <EvidenceTime label="Gần nhất" value={app.last} />
                    )}
                  </section>
                ) : (
                  <>
                    <section className="obs-detection">
                      <h3>Phát hiện</h3>
                      <EvidenceGrid
                        compact
                        values={{
                          "Rule ID / SID": data.rule_id ?? app?.code,
                          "Hành động phát hiện": a.action,
                          "Lý do":
                            typeof rawDetection.reason === "string"
                              ? rawDetection.reason
                              : a.signature === a.rule_name
                                ? undefined
                                : a.signature,
                        }}
                      />
                    </section>
                    <DirectObservation
                      source={a.source}
                      canonical={direct}
                      network={net}
                      txId={txId}
                    />
                  </>
                )}
              </>,
              <>
                <LinkedEvidenceEmpty
                  basis={data.link?.basis ?? net?.basis}
                  attribution={net?.status}
                  correlation={analysis?.result?.correlation_status}
                  sensorStatus={data.linked_request_evidence?.sensor_status}
                  hasHttp={exact.length > 0 || flow.length > 0}
                  hasEvidence={hasLinked}
                />
                {hasLinked && <Attribution network={net} />}
                {aggregate && (
                  <section className="observation">
                    <h3>Request kích hoạt tổng hợp</h3>
                    <DirectObservation
                      source={a.source}
                      canonical={canonical}
                    />
                  </section>
                )}
                <LinkedEvidence proof={data.linked_request_evidence} />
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
                {analysis?.result && (
                  <section className="observation">
                    <h3>AI liên kết theo Request ID</h3>
                    <AiFields result={analysis.result} />
                    <AiLink result={analysis.result} />
                  </section>
                )}
                {analysis?.error && <p role="status">{analysis.error}</p>}
                {!!data.related.length && (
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
              />,
              <>
                <DecisionHistory
                  api={api}
                  requestId={requestId}
                  occurredAt={a.occurred_at}
                  result={analysis?.result}
                  actions={data.firewall}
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
                    { title: "Sự kiện chuẩn hóa", text: data.normalized_json },
                    {
                      title: "Bằng chứng phát hiện đã lưu",
                      text: data.detection_json,
                    },
                    {
                      title: "Provenance của giao dịch liên kết",
                      text: data.linked_request_json,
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
