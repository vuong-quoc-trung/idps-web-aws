import { startAuditPolling } from "./auditPolling";
import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  EvidenceFields,
  JsonEvidence,
  RawEvidenceAvailability,
  RequestAnalysis,
} from "./RequestEvidence";
import { Icon } from "./Icon";
import { EmptyState } from "./UiState";
import {
  auditQuery,
  auditPageSize as pageSize,
  defaultAuditFilters as defaults,
  type AuditFilters as Filters,
} from "./auditQuery";

type Api = (path: string, options?: RequestInit) => Promise<any>;
type Observation = {
  id: number;
  occurred_at: string;
  observed_at: string;
  source: string;
  client_ip: string | null;
  http_method: string | null;
  uri_path: string | null;
  status_code: number | null;
  latency_ms: number | null;
  request_id: string | null;
  event_type: string;
  outcome: string;
  role: string | null;
};
type Watcher = {
  state: string;
  last_data_at: string | null;
  error_present: boolean;
};
type Page = {
  items: Observation[];
  total: number;
  collection: {
    enabled: boolean;
    retention_days: number;
    max_events: number;
    watchers: Record<string, Watcher>;
  };
};
const sources = ["STUDENT_AUDIT", "NGINX", "SURICATA"];
const sourceName = (source: string) =>
  ({ STUDENT_AUDIT: "Student audit", NGINX: "Nginx", SURICATA: "Suricata" })[
    source
  ] ?? source;
const time = (value: string) =>
  new Date(value).toLocaleString("vi-VN", { hour12: false });

export function ApplicationAudit({
  api,
  refreshSignal,
}: {
  api: Api;
  refreshSignal: number;
}) {
  const [draft, setDraft] = useState<Filters>(defaults);
  const [filters, setFilters] = useState(draft);
  const [offset, setOffset] = useState(0);
  const poller = useRef<ReturnType<typeof startAuditPolling> | null>(null);
  const requestInFlight = useRef<Promise<void> | null>(null);
  const [data, setData] = useState<Page | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [filterError, setFilterError] = useState("");
  const [selected, setSelected] = useState<number | null>(null);
  const lastTrigger = useRef<HTMLButtonElement | null>(null);
  useEffect(() => {
    const params = auditQuery(filters, offset);
    setData(null);
    const polling = startAuditPolling({
      visible: () => document.visibilityState === "visible",
      subscribe: (callback) => {
        document.addEventListener("visibilitychange", callback);
        return () => document.removeEventListener("visibilitychange", callback);
      },
      load: async (signal) => {
        // Serialize across filter changes too; cleanup aborts the previous fetch.
        await requestInFlight.current;
        if (signal.aborted) return;
        const request = (async () => {
          setLoading(true);
          try {
            const page: Page = await api(`/api/application-audit?${params}`, {
              signal,
            });
            if (!signal.aborted) {
              setData(page);
              setError("");
            }
          } catch (e) {
            if (!signal.aborted) setError((e as Error).message);
          } finally {
            if (!signal.aborted) setLoading(false);
          }
        })();
        requestInFlight.current = request;
        await request;
      },
    });
    poller.current = polling;
    return () => {
      polling.stop();
      poller.current = null;
    };
  }, [api, filters, offset]);
  const previousRefresh = useRef(refreshSignal);
  useEffect(() => {
    if (previousRefresh.current !== refreshSignal) {
      previousRefresh.current = refreshSignal;
      poller.current?.refresh();
    }
  }, [refreshSignal]);
  function apply(event: FormEvent) {
    event.preventDefault();
    try {
      auditQuery(draft, 0);
    } catch (e) {
      setFilterError((e as Error).message);
      return;
    }
    setFilterError("");
    setFilters({ ...draft });
    setOffset(0);
  }
  function reset() {
    const next = defaults();
    setDraft(next);
    setFilters(next);
    setFilterError("");
    setOffset(0);
  }
  function correlate(requestId: string) {
    const next = { ...defaults(), from: "", source: "", request_id: requestId };
    setDraft(next);
    setFilters(next);
    setFilterError("");
    setOffset(0);
    setSelected(null);
  }
  function open(id: number, trigger?: HTMLButtonElement) {
    if (trigger) lastTrigger.current = trigger;
    setSelected(id);
  }
  const collection = data?.collection;
  return (
    <section className="panel application-audit" aria-labelledby="audit-title">
      <div className="application-audit-heading">
        <div>
          <h2 id="audit-title">Sự kiện ứng dụng & traffic</h2>
        </div>
        <button onClick={() => poller.current?.refresh()} disabled={loading}>
          <Icon name="refresh" className={loading ? "is-spinning" : ""} />
          Tải lại audit
        </button>
      </div>
      {collection && (
        <div
          className="audit-collection"
          aria-label="Trạng thái thu thập audit"
        >
          <p>
            <span className={`badge ${collection.enabled ? "good" : "warn"}`}>
              {collection.enabled ? "Thu thập đang bật" : "Thu thập đang tắt"}
            </span>
          </p>
          {!collection.enabled && (
            <p className="notice">Chỉ có thể xem các bản ghi đã lưu.</p>
          )}
          <ul className="audit-watchers">
            {sources.map((source) => {
              const watcher = collection.watchers[source];
              return (
                <li key={source} className={`source-${source}`}>
                  <strong className="source-label">{sourceName(source)}</strong>
                  : {watcher?.state ?? "chưa cấu hình"}
                  {watcher?.error_present && " · đang có lỗi đọc log"}
                  {watcher?.last_data_at && (
                    <span className="muted">
                      {" "}
                      · dữ liệu gần nhất {time(watcher.last_data_at)}
                    </span>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      )}
      <form className="filters audit-filters" onSubmit={apply}>
        {(
          [
            ["from", "Từ thời điểm (bao gồm)"],
            ["to", "Đến thời điểm (không gồm)"],
          ] as const
        ).map(([key, label]) => (
          <label key={key}>
            {label}
            <input
              type="datetime-local"
              value={draft[key]}
              onChange={(e) => setDraft({ ...draft, [key]: e.target.value })}
            />
          </label>
        ))}
        <label>
          Nguồn
          <select
            value={draft.source}
            onChange={(e) => setDraft({ ...draft, source: e.target.value })}
          >
            <option value="">Tất cả nguồn</option>
            {sources.map((s) => (
              <option key={s} value={s}>
                {sourceName(s)}
              </option>
            ))}
          </select>
        </label>
        <label>
          IP client (chính xác)
          <input
            value={draft.client_ip}
            maxLength={45}
            placeholder="192.168.10.10 hoặc IPv6"
            onChange={(e) => setDraft({ ...draft, client_ip: e.target.value })}
          />
        </label>
        <label>
          Endpoint có chứa
          <input
            value={draft.uri_path}
            maxLength={512}
            placeholder="/api/students"
            onChange={(e) => setDraft({ ...draft, uri_path: e.target.value })}
          />
        </label>
        <details className="advanced-filters">
          <summary>Bộ lọc nâng cao</summary>
          <div className="advanced-fields">
            {" "}
            <label>
              Mã HTTP (chính xác)
              <input
                type="number"
                min="100"
                max="599"
                step="1"
                value={draft.status_code}
                placeholder="200, 401…"
                onChange={(e) =>
                  setDraft({ ...draft, status_code: e.target.value })
                }
              />
            </label>
            <label>
              Method
              <select
                value={draft.http_method}
                onChange={(e) =>
                  setDraft({ ...draft, http_method: e.target.value })
                }
              >
                <option value="">Tất cả method</option>
                {[
                  "GET",
                  "HEAD",
                  "OPTIONS",
                  "POST",
                  "PUT",
                  "PATCH",
                  "DELETE",
                  "CONNECT",
                  "TRACE",
                  "OTHER",
                ].map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </select>
            </label>
            <label>
              Request ID (chính xác)
              <input
                value={draft.request_id}
                maxLength={128}
                placeholder="X-Request-Id"
                onChange={(e) =>
                  setDraft({ ...draft, request_id: e.target.value })
                }
              />
            </label>
          </div>
        </details>
        <div className="audit-filter-actions">
          <button type="submit">Áp dụng bộ lọc</button>
          <button type="button" onClick={reset}>
            Đặt lại
          </button>
        </div>
      </form>
      <div className="active-filters" aria-label="Bộ lọc đã áp dụng">
        {Object.entries(filters)
          .filter(([, v]) => v !== "")
          .map(([key, value]) => (
            <button
              type="button"
              key={key}
              onClick={() => {
                setFilters({ ...filters, [key]: "" });
                setDraft({ ...draft, [key]: "" });
                setOffset(0);
              }}
              aria-label={`Bỏ bộ lọc ${key}`}
            >
              {(
                {
                  from: "Từ",
                  to: "Đến",
                  source: "Nguồn",
                  client_ip: "IP",
                  uri_path: "Endpoint",
                  status_code: "HTTP",
                  http_method: "Method",
                  request_id: "Request ID",
                } as Record<string, string>
              )[key] ?? key}
              : {String(value)} ×
            </button>
          ))}
      </div>
      {filterError && (
        <p className="error" role="alert">
          {filterError}
        </p>
      )}
      {error && (
        <p className="error" role="alert">
          Không tải được audit: {error}. Hãy thử tải lại.
        </p>
      )}
      <div
        aria-live="polite"
        aria-atomic="true"
        className="muted audit-result-count"
      >
        {data
          ? `${data.total.toLocaleString("vi-VN")} sự kiện${loading ? " · Đang cập nhật…" : ""}`
          : loading
            ? "Đang tải sự kiện…"
            : "Chưa tải được dữ liệu."}
      </div>
      {data && data.items.length === 0 && (
        <EmptyState
          title="Không có sự kiện khớp bộ lọc."
          description="Hãy kiểm tra khoảng thời gian, nguồn và trạng thái thu thập ở trên."
        />
      )}
      {data && data.items.length > 0 && (
        <div
          className="table-wrap"
          tabIndex={0}
          role="region"
          aria-label="Bảng audit, có thể cuộn ngang"
        >
          <table className="audit-events-table">
            <caption className="sr-only">
              Các quan sát ứng dụng, mới nhất trước
            </caption>
            <thead>
              <tr>
                {[
                  "Thời gian",
                  "Nguồn / Loại",
                  "IP client",
                  "Request",
                  "HTTP",
                  "Độ trễ",
                  "Request ID",
                  "Chi tiết",
                ].map((h) => (
                  <th scope="col" key={h}>
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {data.items.map((e) => (
                <tr key={e.id}>
                  <td>
                    <time dateTime={e.occurred_at}>{time(e.occurred_at)}</time>
                  </td>
                  <td>
                    <span className={`source-label source-${e.source}`}>
                      {sourceName(e.source)}
                    </span>
                    <small>{e.event_type}</small>
                  </td>
                  <td className="mono">{e.client_ip ?? "—"}</td>
                  <td className="audit-endpoint">
                    <span className="chip">{e.http_method ?? "—"}</span>
                    <span className="mono">{e.uri_path ?? "—"}</span>
                  </td>
                  <td>{e.status_code ?? "—"}</td>
                  <td>
                    {e.latency_ms == null
                      ? "—"
                      : `${e.latency_ms.toLocaleString("vi-VN", { maximumFractionDigits: 2 })} ms`}
                  </td>
                  <td className="audit-request-id mono">
                    <span title={e.request_id ?? undefined}>
                      {e.request_id ? `${e.request_id.slice(0, 12)}…` : "—"}
                    </span>
                    {e.request_id && <CopyRequestId value={e.request_id} />}
                  </td>
                  <td>
                    <button
                      onClick={(event) => open(e.id, event.currentTarget)}
                      aria-label={`Xem sự kiện #${e.id}`}
                    >
                      Xem
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="pagination" aria-label="Phân trang audit">
        <button
          disabled={loading || !data || offset === 0}
          onClick={() => setOffset((n) => Math.max(0, n - pageSize))}
        >
          Trang trước
        </button>
        <span>
          Trang {offset / pageSize + 1}
          {data ? ` / ${Math.max(1, Math.ceil(data.total / pageSize))}` : ""}
        </span>
        <button
          disabled={
            loading ||
            !data ||
            offset + pageSize >= data.total ||
            offset + pageSize > 1_000_000
          }
          onClick={() => setOffset((n) => n + pageSize)}
        >
          Trang sau
        </button>
      </div>
      <p className="muted">
        Mã HTTP và outcome mô tả kết quả request. Việc xác định tấn công xem tại
        tab Cảnh báo. Một request có thể có nhiều quan sát từ các nguồn khác
        nhau.
      </p>
      {selected !== null && (
        <AuditDetail
          id={selected}
          api={api}
          onSelect={open}
          onCorrelate={correlate}
          onClose={() => {
            setSelected(null);
            lastTrigger.current?.focus();
          }}
        />
      )}
    </section>
  );
}

type Detail = {
  id: number;
  occurred_at: string;
  observed_at: string;
  canonical: Record<string, unknown> & { request_id: string | null };
  canonical_json: string;
  network: Record<string, string | number | null> & {
    fields: Record<string, { status: string; reason: string }>;
  };
  analysis_request_id: string | null;
  detections: {
    id: number;
    rule: string;
    severity: number;
    evidence_json: string | null;
  }[];
  related: Observation[];
};
function AuditDetail({
  id,
  api,
  onClose,
  onSelect,
  onCorrelate,
}: {
  id: number;
  api: Api;
  onClose: () => void;
  onSelect: (id: number) => void;
  onCorrelate: (requestId: string) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [data, setData] = useState<Detail | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  useEffect(() => {
    const controller = new AbortController();
    setData(null);
    setError("");
    api(`/api/application-audit/${id}`, { signal: controller.signal })
      .then((value: Detail) => {
        if (!controller.signal.aborted) setData(value);
      })
      .catch((e: Error) => {
        if (!controller.signal.aborted) setError(e.message);
      });
    return () => controller.abort();
  }, [api, id]);
  const canonical = data?.canonical;
  const analysisRequestId = data?.analysis_request_id;
  const origin = canonical?.suricata_origin as
    | {
        network_src_ip?: string;
        tx_id?: number;
        interface?: string;
        client_ip_verified?: boolean;
      }
    | undefined;
  return (
    <dialog
      ref={dialog}
      className="alert-drawer"
      onClose={onClose}
      aria-labelledby="audit-detail-title"
    >
      <div className="drawer-heading">
        <h2 id="audit-detail-title">Sự kiện audit #{id}</h2>
        <button autoFocus onClick={() => dialog.current?.close()}>
          Đóng
        </button>
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {!data && !error && <p role="status">Đang tải chi tiết…</p>}
      {data && canonical && (
        <>
          <h3>Thông tin tổng quan và mạng</h3>
          <dl className="detail-fields">
            {Object.entries({
              "Thời điểm (UTC)": data.occurred_at,
              Nguồn: canonical.source,
              "Request ID": canonical.request_id,
              "Client IP quan sát": data.network.observed_client_ip ?? data.network.fields.observed_client_ip.status,
              "Client IP đã xác minh": data.network.verified_client_ip ?? data.network.fields.verified_client_ip.status,
              "Căn cứ": data.network.basis,
              "Peer tại ứng dụng / nguồn": data.network.peer_ip ?? data.network.fields.peer_ip.status,
              "IP nguồn mạng": data.network.network_source_ip ?? data.network.fields.network_source_ip.status,
              "Cổng nguồn": data.network.source_port ?? data.network.fields.source_port.status,
              "IP đích quan sát": data.network.network_destination_ip ?? data.network.fields.network_destination_ip.status,
              "Cổng đích": data.network.destination_port ?? data.network.fields.destination_port.status,
              "Giao thức": data.network.protocol ?? data.network.fields.protocol.status,
              "Giao diện mạng": data.network.interface ?? data.network.fields.interface.status,
              "Flow ID": canonical.flow_id,
              "Transaction ID": origin?.tx_id,
              "Vai trò": canonical.role,
              "Kết quả HTTP": canonical.outcome,
            }).map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{value == null ? "Không có dữ liệu" : String(value)}</dd>
              </div>
            ))}
          </dl>
          {(canonical.http_method != null ||
            canonical.uri_path != null ||
            canonical.status_code != null) && (
            <>
              <h3>Chi tiết HTTP Request</h3>
              <EvidenceFields
                values={{
                  "Phương thức": canonical.http_method as string | undefined,
                  "Đường dẫn": canonical.uri_path as string | undefined,
                  "Mã phản hồi": canonical.status_code as number | undefined,
                  "Thời gian xử lý (ms)": canonical.latency_ms as
                    number | undefined,
                }}
              />
            </>
          )}
          {analysisRequestId && /^[a-f0-9]{32}$/.test(analysisRequestId) && (
            <RequestAnalysis
              key={analysisRequestId}
              api={api}
              requestId={analysisRequestId}
            />
          )}
          {!!data.detections?.length && (
            <>
              <h3>Thông tin phát hiện</h3>
              {data.detections.map((item) => (
                <div key={item.id}>
                  <p>
                    #{item.id} · {item.rule} · S{item.severity}
                  </p>
                  {item.evidence_json && (
                    <JsonEvidence
                      title="Bằng chứng phát hiện đã lưu (JSON)"
                      text={item.evidence_json}
                    />
                  )}
                </div>
              ))}
            </>
          )}
          <JsonEvidence
            key={id}
            title="Sự kiện chuẩn hóa (JSON)"
            text={data.canonical_json}
            initiallyOpen
          />
          <RawEvidenceAvailability />
          <h3>Quan sát cùng Request ID</h3>
          {analysisRequestId ? (
            <>
              <button onClick={() => onCorrelate(analysisRequestId)}>
                Lọc tất cả nguồn theo Request ID này
              </button>
              {data.related.length === 0 && (
                <p>Chưa có quan sát khác cùng Request ID.</p>
              )}
              {data.related.map((r) => (
                <button
                  className="related-alert"
                  key={r.id}
                  onClick={() => onSelect(r.id)}
                >
                  #{r.id} · {sourceName(r.source)} ·{" "}
                  {r.http_method ?? r.event_type} {r.uri_path ?? ""}
                  <small>
                    {time(r.occurred_at)} · HTTP {r.status_code ?? "—"}
                  </small>
                </button>
              ))}
            </>
          ) : (
            <p className="muted">
              Chưa có Request ID đủ căn cứ để liên kết sự kiện này.
            </p>
          )}
        </>
      )}
    </dialog>
  );
}

function CopyRequestId({ value }: { value: string }) {
  const [message, setMessage] = useState("");
  return (
    <>
      <button
        className="copy-id"
        aria-label="Sao chép Request ID"
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(value);
            setMessage("Đã sao chép");
          } catch {
            setMessage("Không sao chép được; mở chi tiết để chọn mã.");
          }
        }}
      >
        Sao chép
      </button>
      <small role="status">{message}</small>
    </>
  );
}
