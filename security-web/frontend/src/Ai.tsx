import {
  LinkedEvidenceEmpty,
  RelatedActivity,
  type RelatedNavigation,
} from "./RelatedActivity";
import { aiSeed } from "./relatedActivity";
import {
  InvestigationDrawer,
  EvidenceGrid,
  TechnicalJson,
} from "./InvestigationDrawer";
import {
  AiFields,
  aiPrefill,
  analysisJson,
  DecisionHistory,
  LinkedEvidence,
  useRequestAnalysis,
} from "./RequestEvidence";
import { SourceLabel } from "./SourceLabel";
import { aiOutcome } from "./activity";

export function AiDetail({
  api,
  id,
  relatedNavigation,
  onClose,
  onManualBlock,
}: {
  api: Parameters<typeof useRequestAnalysis>[0];
  id: string;
  relatedNavigation: RelatedNavigation;
  onClose: () => void;
  onManualBlock?: (ip: string | null, requestId: string) => void;
}) {
  const sample = useRequestAnalysis(api, id);
  const result = sample?.result;
  return (
    <InvestigationDrawer
      title="Kết quả phân tích AI"
      occurredAt={result?.received_at ?? result?.observed_at}
      onClose={onClose}
      onBack={relatedNavigation.onBack}
      initialTab={relatedNavigation.initialTab}
      error={
        sample?.error ??
        (sample && !result ? "Chưa có kết quả cho Request ID này." : undefined)
      }
      meta={
        <>
          <SourceLabel source="AI" />
          {result && <span className="badge">{aiOutcome(result)}</span>}
        </>
      }
      action={
        result &&
        onManualBlock && (
          <button
            type="button"
            onClick={() => onManualBlock(aiPrefill(true, result), id)}
          >
            Chặn thủ công
          </button>
        )
      }
      panels={
        result
          ? [
              <>
                <AiFields result={result} />
                <section>
                  <h3>Thông tin request</h3>
                  <EvidenceGrid
                    compact
                    values={{
                      "Client IP quan sát (NGINX)": result.client_ip,
                      "Quy thuộc": result.request_evidence?.status,
                      "Phương thức": result.http_method,
                      Endpoint: result.uri_path,
                      "Mã HTTP": result.status_code,
                    }}
                  />
                </section>
                <section>
                  <h3>Kết quả liên kết</h3>
                  <EvidenceGrid
                    compact
                    values={{
                      "Tương quan": result.correlation_status,
                      "Quyết định Hybrid": result.hybrid,
                      "Luật liên kết": result.request_evidence?.rules?.length,
                    }}
                  />
                </section>
              </>,
              <>
                <LinkedEvidenceEmpty
                  attribution={result.request_evidence?.status}
                  correlation={result.correlation_status}
                  hasEvidence={!!result.request_evidence}
                />
                <LinkedEvidence proof={result.request_evidence} />
              </>,
              <RelatedActivity
                api={api}
                seed={aiSeed(result)}
                record={{ kind: "logs", source: "AI", ref: id }}
                navigation={relatedNavigation}
              />,
              <DecisionHistory
                api={api}
                requestId={id}
                occurredAt={result.observed_at}
                result={result}
              />,
              <TechnicalJson records={analysisJson(result)} />,
            ]
          : undefined
      }
    />
  );
}
