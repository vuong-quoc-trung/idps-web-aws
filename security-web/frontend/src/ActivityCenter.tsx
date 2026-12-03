import { useEffect, useRef, useState } from "react";
import {
  advancedKeys,
  aiOutcome,
  csvText,
  filterLabels,
  normalizeFilters,
  pageQuery,
  pageSize,
  ranges,
  sourceKey,
  sources,
  type Center,
  type FilterKey,
} from "./activity";
import { AuditDetail } from "./ApplicationAudit";
import { AiDetail } from "./Ai";
import { Icon } from "./Icon";
import { Timestamp } from "./InvestigationDrawer";
import { SourceLabel } from "./SourceLabel";
import { EmptyState } from "./UiState";
import { sourceIpLabel } from "./sourceIp";
import { triageLabels } from "./operations";
import { localTime } from "./presentation";

type Api = (path: string, options?: RequestInit) => Promise<any>;
type Watcher = { state: string; last_data_at?: string | null };
type Alert = {
  id: number;
  occurred_at: string;
  source: string;
  rule_name: string;
  severity: number;
  src_ip: string | null;
  dest_ip: string | null;
  client_ip?: string | null;
  network_src_ip?: string | null;
  client_ip_verified?: boolean | null;
  suricata_post_proxy?: boolean | null;
  action: string;
  triage_status?: string;
};
type LogData = {
  event_type?: string;
  client_ip?: string | null;
  attribution?: string;
  http_method?: string | null;
  uri_path?: string | null;
  status_code?: number | null;
  outcome?: string | null;
  role?: string | null;
  request_id?: string | null;
  score?: number | null;
  threshold?: number | null;
  model_version?: string | null;
  status?: string;
  anomalous?: boolean | null;
  late?: boolean | null;
};
type Log = { ref: string; occurred_at: string; source: string; data: LogData };
type Page = {
  items: (Alert | Log)[];
  total: number;
  snapshot: string;
  source_counts: Record<string, number>;
};
const inferenceOptions = [
  ["SCORED", "Đã phân tích"],
  ["ABSTAIN", "Từ chối đánh giá"],
  ["INFERENCE_ERROR", "Lỗi suy luận"],
  ["CONFLICT", "Mâu thuẫn"],
  ["LATE", "Đến muộn"],
];
const choices: Partial<Record<FilterKey, string[][]>> = {
  triage_status: Object.entries(triageLabels),
  http_method: [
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
  ].map((x) => [x, x]),
  inference: inferenceOptions,
};

function csvDownload(filename: string, data: string) {
  const url = URL.createObjectURL(
    new Blob(["\uFEFF", data], { type: "text/csv;charset=utf-8" }),
  );
  const trigger = document.createElement("a");
  trigger.href = url;
  trigger.download = filename;
  trigger.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function watcherLabel(w?: Watcher) {
  if (w?.state === "watching") return "Đang theo dõi";
  if (w?.state === "error") return "Lỗi đọc log";
  if (w?.state === "NOT_STARTED") return "Chưa khởi động";
  return "Chưa xác minh";
}

export function ActivityCenter({
  kind,
  params,
  navigate,
  api,
  refresh,
  watchers,
  onManualBlock,
}: {
  kind: Center;
  params: URLSearchParams;
  navigate: (params: URLSearchParams) => void;
  api: Api;
  refresh: number;
  watchers?: Record<string, Watcher>;
  onManualBlock?: (source: string | null, reason: string) => void;
}) {
  const isAlerts = kind === "alerts";
  const applied = normalizeFilters(kind, params);
  const filterKey = applied.toString();
  const selected = applied.get("source") ?? "";
  const [draftState, setDraft] = useState({
    key: "",
    values: new URLSearchParams(),
  });
  const [advanced, setAdvanced] = useState(false);
  const [pagination, setPagination] = useState({ key: "", index: 0 });
  const [outcome, setOutcome] = useState<{
    key: string;
    page?: Page;
    error?: string;
  }>();
  const [inputError, setInputError] = useState("");
  const [direct, setDirect] = useState("");
  const snapshot = useRef<
    { key: string; clock: string; anchor: string } | undefined
  >(undefined);
  const draft = draftState.key === filterKey ? draftState.values : applied;
  const page = pagination.key === filterKey ? pagination.index : 0;
  const requestKey = filterKey + "/" + page;
  const current = outcome?.key === requestKey ? outcome : undefined;
  const scope = current?.page;
  const rows = scope?.items ?? [];
  const conditions = Array.from(applied).filter(
    ([key]) => key !== "source" && key !== "range",
  );
  const filtersDirty = normalizeFilters(kind, draft).toString() !== filterKey;
  const record = params.get("record");
  const validAiRecord = record && /^[0-9a-f]{32}$/.test(record);
  const numericRecord = record && /^\d{1,19}$/.test(record);

  function setValue(key: string, value: string) {
    const next = new URLSearchParams(draft);
    if (value) next.set(key, value);
    else next.delete(key);
    setDraft({ key: filterKey, values: next });
    setInputError("");
  }
  function applyFilters(values: URLSearchParams) {
    const next = normalizeFilters(kind, values);
    try {
      pageQuery(next, new Date().toISOString(), 0);
      setPagination({ key: next.toString(), index: 0 });
      setDraft({ key: next.toString(), values: next });
      setInputError("");
      navigate(next);
    } catch (e) {
      setInputError((e as Error).message);
    }
  }
  function chooseSource(source: string) {
    const next = new URLSearchParams(applied);
    if (source) next.set("source", source);
    else next.delete("source");
    applyFilters(next);
  }
  function open(id: string | null) {
    const next = new URLSearchParams(applied);
    if (id) next.set("record", id);
    navigate(next);
  }

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    async function read() {
      try {
        const pinned =
          page && snapshot.current?.key === filterKey
            ? snapshot.current
            : undefined;
        const anchor = pinned?.anchor ?? new Date().toISOString();
        const query = pageQuery(
          new URLSearchParams(filterKey),
          anchor,
          page,
          pinned?.clock,
        );
        if (isAlerts) query.set("facets", "true");
        const result: Page = await api(
          `${isAlerts ? "/api/alerts/search" : "/api/monitoring/logs"}?${query}`,
          { signal: controller.signal },
        );
        if (!active) return;
        snapshot.current = { key: filterKey, clock: result.snapshot, anchor };
        setOutcome({ key: requestKey, page: result });
      } catch (e) {
        if (active)
          setOutcome({ key: requestKey, error: (e as Error).message });
      } finally {
        // A pinned page is stable until the operator navigates back.
        if (active && !isAlerts && !page)
          timer = setTimeout(() => {
            if (!document.hidden) void read();
            else timer = setTimeout(() => void read(), 20000);
          }, 20000);
      }
    }
    void read();
    return () => {
      active = false;
      controller.abort();
      clearTimeout(timer);
    };
  }, [api, filterKey, isAlerts, page, requestKey, page === 0 ? refresh : 0]);

  function exportPage() {
    if (!scope) return;
    const header = [
      "Thời gian UTC",
      "Nguồn",
      "Loại bản ghi",
      "ID",
      "Kết nối / Request",
      "Điểm AI",
      "Kết quả",
    ];
    csvDownload(
      isAlerts ? "security-alerts-page.csv" : "monitoring-logs-page.csv",
      csvText([
        header,
        ...rows.map((row) =>
          "data" in row
            ? [
                row.occurred_at,
                row.source,
                row.source === "AI" ? "AI_OBSERVATION" : row.data.event_type,
                row.ref,
                [row.data.client_ip, row.data.http_method, row.data.uri_path]
                  .filter(Boolean)
                  .join(" · "),
                row.data.score,
                row.source === "AI" ? aiOutcome(row.data) : row.data.outcome,
              ]
            : [
                row.occurred_at,
                row.source,
                row.rule_name,
                row.id,
                sourceIpLabel(row),
                null,
                row.action,
              ],
        ),
      ]),
    );
  }
  const advancedFields = advancedKeys(
    kind,
    selected,
    draft.get("range") === "custom",
  );
  const aiTable = selected === "AI";
  const columns = isAlerts
    ? aiTable
      ? [
          "Thời gian",
          "Client IP / Quy thuộc",
          "Endpoint",
          "Điểm AI",
          "Kết quả tư vấn",
          "Chi tiết",
        ]
      : [
          "Thời gian",
          ...(!selected ? ["Nguồn"] : []),
          "Luật phát hiện",
          "Kết nối",
          "Mức độ",
          "Kết quả",
          "Chi tiết",
        ]
    : aiTable
      ? [
          "Thời gian",
          "Client IP / Quy thuộc",
          "Request",
          "Điểm AI",
          "Kết quả AI",
          "Chi tiết",
        ]
      : [
          "Thời gian",
          ...(!selected ? ["Nguồn"] : []),
          "Loại sự kiện",
          "Kết nối / Request",
          selected === "STUDENT_AUDIT" ? "Vai trò / Kết quả" : "Kết quả",
          "Chi tiết",
        ];
  const [aiSummary, setAiSummary] = useState<{
    window_minutes: number;
    scored: number;
    anomalous: number;
    abstained: number;
    conflicts: number;
    inference_errors: number;
  }>();
  useEffect(() => {
    if (isAlerts || !aiTable) return;
    const controller = new AbortController();
    api("/api/ai", { signal: controller.signal })
      .then((value) => {
        if (!controller.signal.aborted) setAiSummary(value.summary);
      })
      .catch(() => {
        if (!controller.signal.aborted) setAiSummary(undefined);
      });
    return () => controller.abort();
  }, [isAlerts, aiTable, api, refresh]);
  return (
    <section
      className="activity-center"
      aria-label={isAlerts ? "Trung tâm cảnh báo" : "Trung tâm nhật ký"}
    >
      <div className="activity-source-heading">
        <h2>{isAlerts ? "Nguồn cảnh báo" : "Nguồn quan sát"}</h2>
        <button
          type="button"
          className="flat-button"
          aria-pressed={!selected}
          onClick={() => chooseSource("")}
        >
          Xem tất cả
        </button>
      </div>
      <div className="source-cards" role="group" aria-label="Lọc theo nguồn">
        {sources.map(([code, label, icon]) => {
          const watcher = watchers?.[code];
          return (
            <button
              key={code}
              type="button"
              className={`source-card source-${code}`}
              aria-pressed={selected === code}
              onClick={() => chooseSource(code)}
            >
              <span className="source-card-title">
                <Icon name={icon} />
                {label}
              </span>
              <strong>
                {scope?.source_counts
                  ? (scope.source_counts[code] ?? 0).toLocaleString("vi-VN")
                  : "—"}
              </strong>
              <span>
                {isAlerts
                  ? "Cảnh báo"
                  : code === "AI"
                    ? "Biên nhận AI"
                    : "Sự kiện"}
              </span>
              {!isAlerts && code !== "AI" && (
                <small>
                  {watcherLabel(watcher)}
                  {watcher?.last_data_at && (
                    <>
                      {" "}
                      · <Timestamp value={watcher.last_data_at} />
                    </>
                  )}
                </small>
              )}
            </button>
          );
        })}
      </div>
      {!isAlerts && aiTable && aiSummary && (
        <details className="ai-window">
          <summary>
            Tóm tắt AI · {aiSummary.window_minutes} phút gần nhất
          </summary>
          <p>
            {aiSummary.scored} đã phân tích · {aiSummary.anomalous} vượt ngưỡng
            · {aiSummary.abstained} từ chối đánh giá · {aiSummary.conflicts} mâu
            thuẫn · {aiSummary.inference_errors} lỗi suy luận
          </p>
        </details>
      )}
      <div className="panel activity-results">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            applyFilters(draft);
          }}
          className="activity-filters"
        >
          <div className="activity-basic">
            <label>
              Tìm nhanh
              <input
                value={draft.get("search") ?? ""}
                onChange={(e) => setValue("search", e.target.value)}
                maxLength={512}
                placeholder={
                  isAlerts
                    ? "Mã luật, tên luật hoặc IP"
                    : aiTable
                      ? "Request ID, endpoint, trạng thái AI"
                      : "Loại sự kiện, endpoint hoặc Request ID"
                }
              />
            </label>
            {isAlerts && !aiTable && (
              <label>
                Mức độ
                <select
                  value={draft.get("severity") ?? ""}
                  onChange={(e) => setValue("severity", e.target.value)}
                >
                  <option value="">Tất cả</option>
                  {[1, 2, 3, 4, 5].map((n) => (
                    <option key={n} value={n}>
                      S{n}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <label>
              Khoảng thời gian
              <select
                value={draft.get("range") ?? "24h"}
                onChange={(e) => {
                  setValue("range", e.target.value);
                  if (e.target.value === "custom") setAdvanced(true);
                }}
              >
                {ranges.map(([id, label]) => (
                  <option key={id} value={id}>
                    {label}
                    {id === "custom" ? "" : " gần nhất"}
                  </option>
                ))}
              </select>
            </label>
            <button type="submit" className="primary">
              Áp dụng
            </button>
            <button
              type="button"
              aria-expanded={advanced}
              aria-controls={kind + "-advanced"}
              onClick={() => setAdvanced(!advanced)}
            >
              <Icon name="rules" />
              Nâng cao{conditions.length ? ` · ${conditions.length}` : ""}
            </button>
            <button
              type="button"
              onClick={() => applyFilters(new URLSearchParams())}
            >
              Đặt lại
            </button>
            <button type="button" disabled={!rows.length} onClick={exportPage}>
              CSV trang này
            </button>
          </div>
          {advanced && (
            <div className="activity-advanced" id={kind + "-advanced"}>
              {advancedFields.map((key) => (
                <label key={key}>
                  {filterLabels[key]}
                  {choices[key] ? (
                    <select
                      value={draft.get(key) ?? ""}
                      onChange={(e) => setValue(key, e.target.value)}
                    >
                      <option value="">Tất cả</option>
                      {choices[key]!.map(([v, label]) => (
                        <option key={v} value={v}>
                          {label}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <input
                      type={
                        key === "from" || key === "to"
                          ? "datetime-local"
                          : "text"
                      }
                      step="1"
                      maxLength={key === "request_id" ? 128 : 512}
                      value={draft.get(key) ?? ""}
                      onChange={(e) => setValue(key, e.target.value)}
                    />
                  )}
                </label>
              ))}
              <div className="direct-record">
                <label>
                  {isAlerts
                    ? "Mã cảnh báo"
                    : aiTable
                      ? "Request ID để mở chi tiết AI"
                      : "Mã sự kiện"}
                  <input
                    value={direct}
                    maxLength={32}
                    onChange={(e) => setDirect(e.target.value)}
                  />
                </label>
                <button
                  type="button"
                  onClick={() => {
                    const id = direct.trim();
                    if (
                      (isAlerts || !aiTable
                        ? /^\d{1,19}$/
                        : /^[a-f0-9]{32}$/
                      ).test(id)
                    ) {
                      setInputError("");
                      open(id);
                    } else setInputError("Mã bản ghi không hợp lệ.");
                  }}
                >
                  Mở chi tiết
                </button>
              </div>
            </div>
          )}
          {inputError && (
            <p role="alert" className="error">
              {inputError}
            </p>
          )}
        </form>
        <div className="activity-scope" aria-live="polite">
          <span>
            {scope
              ? `${scope.total.toLocaleString("vi-VN")} ${isAlerts ? "cảnh báo" : "bản ghi"}`
              : current?.error
                ? "Chưa xác minh số lượng"
                : "Đang tải…"}
          </span>
          {selected && (
            <button
              type="button"
              className="filter-chip"
              onClick={() => chooseSource("")}
              aria-label="Bỏ lọc nguồn"
            >
              <SourceLabel source={selected} /> ×
            </button>
          )}
          {conditions.map(([key, value]) => (
            <button
              type="button"
              className="filter-chip"
              key={key}
              onClick={() => {
                const next = new URLSearchParams(applied);
                next.delete(key);
                applyFilters(next);
              }}
              aria-label={`Bỏ lọc ${filterLabels[key as FilterKey] ?? key}`}
            >
              {filterLabels[key as FilterKey] ??
                (key === "severity" ? "Mức độ" : "Từ khóa")}{" "}
              ·{" "}
              {key === "from" || key === "to"
                ? localTime(value + "+07:00")
                : value}{" "}
              ×
            </button>
          ))}
          {filtersDirty && (
            <span className="muted">Có thay đổi chưa áp dụng</span>
          )}
        </div>
        {current?.error && (
          <p role="alert" className="error">
            {current.error}
          </p>
        )}
        {rows.length > 0 && (
          <div
            className="table-wrap"
            tabIndex={0}
            role="region"
            aria-label="Bảng kết quả có thể cuộn ngang"
          >
            <table className="activity-table">
              <thead>
                <tr>
                  {columns.map((label) => (
                    <th key={label} scope="col">
                      {label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => {
                  const source = sourceKey(row.source);
                  const isLog = "data" in row;
                  const id = isLog ? row.ref : String(row.id);
                  const rowKey = `${kind}:${source}:${id}`;
                  if (isLog && aiTable)
                    return (
                      <tr key={rowKey} data-record-key={rowKey}>
                        <td>
                          <Timestamp value={row.occurred_at} />
                        </td>
                        <td>
                          <code>{row.data.client_ip ?? "—"}</code>
                          {row.data.attribution && (
                            <small>Quan sát từ NGINX</small>
                          )}
                        </td>
                        <td>
                          {row.data.http_method}{" "}
                          <span>{row.data.uri_path ?? "—"}</span>
                        </td>
                        <td>{row.data.score ?? "—"}</td>
                        <td>{aiOutcome(row.data)}</td>
                        <td>
                          <button type="button" onClick={() => open(id)}>
                            Chi tiết
                          </button>
                        </td>
                      </tr>
                    );
                  if (!isLog && aiTable)
                    return (
                      <tr key={rowKey} data-record-key={rowKey}>
                        <td>
                          <Timestamp value={row.occurred_at} />
                        </td>
                        <td>
                          <code>{row.client_ip ?? "—"}</code>
                          {row.client_ip_verified && <small>Đã xác minh</small>}
                        </td>
                        <td>—</td>
                        <td>—</td>
                        <td>{row.action}</td>
                        <td>
                          <button type="button" onClick={() => open(id)}>
                            Chi tiết #{id}
                          </button>
                        </td>
                      </tr>
                    );
                  return (
                    <tr key={rowKey} data-record-key={rowKey}>
                      <td>
                        <Timestamp value={row.occurred_at} />
                      </td>
                      {!selected && (
                        <td>
                          <SourceLabel source={source} />
                        </td>
                      )}
                      <td>
                        {isLog
                          ? source === "AI"
                            ? "Phân tích AI"
                            : row.data.event_type
                          : row.rule_name}
                      </td>
                      <td>
                        {isLog ? (
                          <>
                            <span>
                              {[row.data.http_method, row.data.uri_path]
                                .filter(Boolean)
                                .join(" ")}
                            </span>
                            <small>
                              <code>{row.data.client_ip ?? ""}</code>
                            </small>
                          </>
                        ) : (
                          <>
                            <code>{sourceIpLabel(row)}</code>
                            {row.dest_ip && (
                              <small>
                                Đích <code>{row.dest_ip}</code>
                              </small>
                            )}
                          </>
                        )}
                      </td>
                      {!isLog && (
                        <td>
                          <span
                            className={`badge severity severity-${row.severity}`}
                          >
                            S{row.severity}
                          </span>
                        </td>
                      )}
                      <td>
                        {isLog ? (
                          source === "AI" ? (
                            aiOutcome(row.data)
                          ) : (
                            [
                              row.data.status_code,
                              row.data.role,
                              row.data.outcome,
                            ]
                              .filter((x) => x != null)
                              .join(" · ") || "—"
                          )
                        ) : (
                          <>
                            {row.action}
                            <small>
                              {row.triage_status
                                ? (triageLabels[row.triage_status] ??
                                  row.triage_status)
                                : ""}
                            </small>
                          </>
                        )}
                      </td>
                      <td>
                        <button type="button" onClick={() => open(id)}>
                          {source === "AI" && isLog
                            ? "Chi tiết"
                            : `Chi tiết #${id}`}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        {scope && !rows.length && (
          <EmptyState
            title={
              isAlerts
                ? "Không có cảnh báo trong phạm vi lọc"
                : "Không có bản ghi trong phạm vi lọc"
            }
          />
        )}
        {scope && (
          <div className="pagination">
            <button
              type="button"
              disabled={page === 0}
              onClick={() => setPagination({ key: filterKey, index: page - 1 })}
            >
              Trước
            </button>
            <span>
              Trang {page + 1} /{" "}
              {Math.max(1, Math.ceil(scope.total / pageSize))}
            </span>
            <button
              type="button"
              disabled={
                (page + 1) * pageSize >= scope.total ||
                (page + 1) * pageSize > 1_000_000
              }
              onClick={() => setPagination({ key: filterKey, index: page + 1 })}
            >
              Tiếp
            </button>
          </div>
        )}
      </div>
      {!isAlerts && validAiRecord && (
        <AiDetail
          id={record}
          api={api}
          onClose={() => open(null)}
          onManualBlock={
            onManualBlock
              ? (ip, rid) => onManualBlock(ip, `Rà soát request ${rid}`)
              : undefined
          }
        />
      )}
      {!isAlerts && !validAiRecord && numericRecord && (
        <AuditDetail
          api={api}
          id={record}
          onClose={() => open(null)}
          onSelect={open}
          onCorrelate={(id) =>
            applyFilters(
              new URLSearchParams({ request_id: id, range: "custom" }),
            )
          }
          onManualBlock={
            onManualBlock
              ? (ip, id) => onManualBlock(ip, `Rà soát sự kiện audit #${id}`)
              : undefined
          }
        />
      )}
    </section>
  );
}
