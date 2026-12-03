import {
  LinkedEvidenceEmpty,
  RelatedActivity,
  type RelatedNavigation,
} from "./RelatedActivity";
import { directInvestigationSeed, networkSeed } from "./relatedActivity";
import { DirectObservation } from "./DirectObservation";
import { presentField } from "./presentation";
import { guardedIp } from "./presentation";
import { useEffect, useState } from "react";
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
  HttpFields,
  LinkedEvidence,
  NetworkFields,
  useRequestAnalysis,
  type NetworkEvidence,
} from "./RequestEvidence";
import type { RequestProof } from "./hybridLookup";
import { SourceLabel } from "./SourceLabel";
import type { DirectAttribution } from "./sourceIp";
type Api = (path: string, options?: RequestInit) => Promise<any>;
type Observation = {
  id: number;
  source: string;
  http_method?: string | null;
  event_type: string;
  uri_path?: string | null;
  occurred_at: string;
  status_code?: number | null;
};
const sourceName = (source: string) =>
  source === "STUDENT_AUDIT" ? "Student Audit" : source;
type Detail = {
  id: number;
  occurred_at: string;
  observed_at: string;
  canonical: Record<string, unknown> & { request_id: string | null };
  canonical_json: string;
  transaction_id_text: string | null;
  network: NetworkEvidence;
  request_evidence?: RequestProof | null;
  direct_attribution?: DirectAttribution | null;
  analysis_request_id: string | null;
  detections: {
    id: number;
    rule: string;
    severity: number;
    evidence_json: string | null;
  }[];
  related: Observation[];
};
export function AuditDetail({
  id,
  api,
  relatedNavigation,
  onClose,
  onSelect,
  onCorrelate,
  onManualBlock,
  runtimePrevention,
}: {
  id: string;
  relatedNavigation: RelatedNavigation;
  api: Api;
  onClose: () => void;
  onSelect: (id: string) => void;
  onCorrelate: (requestId: string) => void;
  onManualBlock?: (ip: string | null, id: string) => void;
  runtimePrevention?: { mode?: string; autoBlock?: boolean };
}) {
  const [load, setLoad] = useState<{
    id: string;
    data?: Detail;
    error?: string;
  }>();
  useEffect(() => {
    const controller = new AbortController();
    api(`/api/application-audit/${id}`, { signal: controller.signal })
      .then((data: Detail) => {
        if (!controller.signal.aborted) setLoad({ id, data });
      })
      .catch((error: Error) => {
        if (!controller.signal.aborted) setLoad({ id, error: error.message });
      });
    return () => controller.abort();
  }, [api, id]);
  const data = load?.id === id ? load.data : undefined;
  const requestId = data?.analysis_request_id;
  const analysis = useRequestAnalysis(api, requestId);
  const directSeed = directInvestigationSeed(data?.direct_attribution);
  return (
    <InvestigationDrawer
      title={`Sự kiện #${id}`}
      occurredAt={data?.occurred_at}
      subtitle={
        typeof data?.canonical.event_type === "string"
          ? data.canonical.event_type
          : undefined
      }
      onClose={onClose}
      onBack={relatedNavigation.onBack}
      initialTab={relatedNavigation.initialTab}
      error={load?.id === id ? load.error : undefined}
      action={
        data &&
        onManualBlock && (
          <button
            type="button"
            onClick={() => {
              const proof = data.request_evidence;
              const eligibleIp =
                proof?.request_id === requestId &&
                proof?.status === "VERIFIED" &&
                proof?.basis === "SIGNED_REQUEST_TRANSACTION"
                  ? proof.edge.client_ip
                  : null;
              onManualBlock(
                guardedIp(true, eligibleIp, {
                  status: data.network.status,
                  verifiedIp: data.network.verified_client_ip,
                }),
                id,
              );
            }}
          >
            Chặn thủ công
          </button>
        )
      }
      meta={
        data && (
          <>
            <SourceLabel source={String(data.canonical.source)} />
            {data.network.status && (
              <span
                className={`badge ${data.network.status === "VERIFIED" ? "good" : "warn"}`}
              >
                {presentField(null, { status: data.network.status }).text}
              </span>
            )}
            {analysis?.result?.hybrid && (
              <span className="badge">Hybrid · {analysis.result.hybrid}</span>
            )}
          </>
        )
      }
      panels={
        data
          ? [
              <>
                <DirectObservation
                  source={String(data.canonical.source)}
                  canonical={data.canonical}
                  network={data.network}
                  txId={data.transaction_id_text}
                />
                {!!data.detections.length && (
                  <section>
                    <h3>Phát hiện từ sự kiện</h3>
                    <ul>
                      {data.detections.map((d) => (
                        <li key={d.id}>
                          #{d.id} · {d.rule} · S{d.severity}
                        </li>
                      ))}
                    </ul>
                  </section>
                )}
              </>,
              <>
                <LinkedEvidenceEmpty
                  attribution={data.network.status}
                  correlation={analysis?.result?.correlation_status}
                  sensorStatus={data.request_evidence?.sensor_status}
                  hasEvidence={
                    !!(
                      data.request_evidence ||
                      data.direct_attribution ||
                      requestId ||
                      analysis?.result ||
                      data.related.length
                    )
                  }
                />
                {(data.request_evidence ||
                  requestId ||
                  analysis?.result ||
                  data.related.length > 0) && (
                  <Attribution network={data.network} />
                )}
                {data.direct_attribution && (
                  <EvidenceGrid compact values={{
                    "Client IP điều tra": directSeed?.ip,
                  }} states={{
                    "Client IP điều tra": {
                      status: data.direct_attribution.status,
                      reason: data.direct_attribution.reason,
                    },
                  }} />
                )}
                <LinkedEvidence proof={data.request_evidence} />
                {analysis?.result && (
                  <section className="observation">
                    <h3>AI liên kết theo Request ID</h3>
                    <AiFields result={analysis.result} />
                    <AiLink result={analysis.result} />
                  </section>
                )}
                {analysis?.error && <p role="status">{analysis.error}</p>}
                {requestId && (
                  <button type="button" onClick={() => onCorrelate(requestId)}>
                    Lọc các nguồn theo Request ID này
                  </button>
                )}
                {!!data.related.length && (
                  <section>
                    <h3>Quan sát liên kết</h3>
                    {data.related.map((r) => (
                      <button
                        className="related-alert"
                        key={r.id}
                        onClick={() => onSelect(String(r.id))}
                      >
                        #{r.id} · {sourceName(r.source)} ·{" "}
                        {r.http_method ?? r.event_type} {r.uri_path ?? ""}
                        <small>
                          <Timestamp value={r.occurred_at} /> · HTTP{" "}
                          {r.status_code ?? "—"}
                        </small>
                      </button>
                    ))}
                  </section>
                )}
              </>,
              <RelatedActivity
                api={api}
                seed={directSeed ?? networkSeed(
                  data.network,
                  (
                    data.canonical.suricata_origin as
                      { post_proxy?: boolean } | undefined
                  )?.post_proxy === false,
                )}
                record={{
                  kind: "logs",
                  source: String(data.canonical.source),
                  ref: id,
                }}
                navigation={relatedNavigation}
              />,
              <DecisionHistory
                api={api}
                requestId={requestId}
                occurredAt={data.occurred_at}
                result={analysis?.result}
                runtimePrevention={runtimePrevention}
              />,
              <>
                <EvidenceGrid
                  compact
                  values={{
                    "Instance nguồn": data.canonical.source_instance,
                    "Event ID": data.canonical.event_id,
                  }}
                />
                <TechnicalJson
                  records={[
                    { title: "Sự kiện chuẩn hóa", text: data.canonical_json },
                    ...data.detections.map((d) => ({
                      title: `Phát hiện #${d.id} · ${d.rule}`,
                      text: d.evidence_json,
                    })),
                    ...analysisJson(analysis?.result),
                  ]}
                />
              </>,
            ]
          : undefined
      }
    />
  );
}
