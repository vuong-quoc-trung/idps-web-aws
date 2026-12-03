import { useEffect, useRef, useState } from "react";
import {
  aiOutcome,
  pageQuery,
  pageSize,
  sourceKey,
  sources,
  type Center,
} from "./activity";
import { Icon } from "./Icon";
import { Timestamp } from "./InvestigationDrawer";
import { SourceLabel } from "./SourceLabel";
import { EmptyState } from "./UiState";
import {
  activityFilters,
  activityIdentity,
  linkedEvidenceState,
  type ActivityRecord,
  type DetailTarget,
  type HistoryHours,
  type HistorySeed,
} from "./relatedActivity";

type Page = {
  source_counts: Record<string, number>;
  total: number;
  snapshot: string;
  retention_days?: number;
  items: {
    source: string;
    occurred_at: string;
    id?: number;
    id_text?: string;
    ref?: string;
    rule_name?: string;
    severity?: number;
    action?: string;
    data?: Parameters<typeof aiOutcome>[0] & {
      event_type?: string;
      outcome?: string;
      status_code?: number;
    };
  }[];
};

export type RelatedView = {
  mode: Center;
  source: string;
  hours: HistoryHours;
  end: string;
  ip: string;
  page: number;
  snapshot?: string;
};

export type RelatedNavigation = {
  onBack?: () => void;
  initialTab?: number;
  initialHistory?: RelatedView;
  onOpen: (target: DetailTarget, history?: RelatedView) => void;
  onViewAll: (kind: Center, filters: URLSearchParams) => void;
};

export function LinkedEvidenceEmpty(
  props: Parameters<typeof linkedEvidenceState>[0],
) {
  const state = linkedEvidenceState(props);
  return state && <EmptyState title={state.title} description={state.detail} />;
}

export function RelatedActivity({
  api,
  seed,
  record,
  navigation,
  unavailableReason,
}: {
  api: (path: string, options?: RequestInit) => Promise<unknown>;
  seed?: HistorySeed;
  record: ActivityRecord;
  navigation: RelatedNavigation;
  unavailableReason?: string;
}) {
  const restored = navigation.initialHistory;
  const [hours, setHours] = useState<HistoryHours>(restored?.hours ?? 24);
  const [mode, setMode] = useState(restored?.mode ?? record.kind);
  const [source, setSource] = useState(restored?.source ?? "");
  const [page, setPage] = useState(restored?.page ?? 0);
  const [end, setEnd] = useState(() => restored?.end ?? new Date().toISOString());
  const [attempt, retry] = useState(0);
  const [response, setResponse] = useState<{
    key: string;
    data?: Page;
    error?: string;
  }>();
  const snapshot = useRef<{ key: string; value: string } | null>(null);
  const criteria = seed
    ? activityFilters(seed, record, mode, source, hours, end)
    : null;
  const filters = criteria?.toString() ?? "";
  const key = mode + "/" + filters;
  const windowKey = `${seed?.ip ?? ""}/${hours}/${end}`;
  const restoredSnapshot = restored && restored.ip === seed?.ip
    && restored.hours === hours && restored.end === end ? restored.snapshot : undefined;
  const requestKey = key + "/" + page + "/" + attempt;

  useEffect(() => {
    if (!filters) return;
    const abort = new AbortController();
    const query = pageQuery(
      new URLSearchParams(filters),
      end,
      page,
      snapshot.current?.key === windowKey ? snapshot.current.value : restoredSnapshot,
    );
    if (mode === "alerts") query.set("facets", "true");
    const endpoint =
      mode === "alerts" ? "/api/alerts/search" : "/api/monitoring/logs";
    api(`${endpoint}?${query}`, { signal: abort.signal })
      .then((result) => {
        if (abort.signal.aborted) return;
        const data = result as Page;
        snapshot.current = { key: windowKey, value: data.snapshot };
        setResponse({ key: requestKey, data });
      })
      .catch((e: Error) => {
        if (!abort.signal.aborted)
          setResponse({ key: requestKey, error: e.message });
      });
    return () => abort.abort();
  }, [api, end, filters, windowKey, mode, page, requestKey, restoredSnapshot]);

  if (!seed || !criteria)
    return (
      <EmptyState
        title="Chưa đủ dữ liệu để tra cứu cùng IP"
        description={unavailableReason ?? "Bản ghi này chưa có địa chỉ nguồn phù hợp để mở lịch sử."}
      />
    );

  const current = response?.key === requestKey ? response : undefined;
  const data = current?.data;
  function resetWindow() {
    setEnd(new Date().toISOString());
    setPage(0);
  }
  return (
    <section className="related-activity" aria-label="Lịch sử cùng IP">
      <div className="related-heading">
        <div>
          <h3>
            Lịch sử cùng IP <code className="ip-address">{seed.ip}</code>
          </h3>
          <p className="muted">{seed.role}</p>
        </div>
        <label>
          Khoảng thời gian
          <select
            value={hours}
            onChange={(e) => {
              setHours(Number(e.target.value) as HistoryHours);
              resetWindow();
            }}
          >
            <option value={1}>1 giờ</option>
            <option value={24}>24 giờ</option>
            <option value={168}>7 ngày</option>
          </select>
        </label>
      </div>
      <p className="related-window muted">
        <Timestamp
          value={new Date(Date.parse(end) - hours * 3600000).toISOString()}
        />{" "}
        → <Timestamp value={end} /> UTC+7
        {mode === "logs" && data?.retention_days != null && (
          <span> · Nhật ký nguồn lưu tối đa {data.retention_days} ngày</span>
        )}
      </p>
      <p className="muted">
        Các bản ghi cùng IP chỉ cung cấp ngữ cảnh điều tra, không xác nhận chúng
        thuộc cùng một giao dịch hoặc cùng một chủ thể.
      </p>
      <div className="related-controls">
        <div className="related-segment" role="group" aria-label="Loại dữ liệu">
          {(
            [
              ["alerts", "Cảnh báo"],
              ["logs", "Nhật ký giám sát"],
            ] as const
          ).map(([kind, label]) => (
            <button
              key={kind}
              type="button"
              aria-pressed={mode === kind}
              onClick={() => {
                if (kind === mode) return;
                setMode(kind);
                setPage(0);
              }}
            >
              {label}
            </button>
          ))}
        </div>
        <button
          type="button"
          className="flat-button"
          onClick={() => {
            const forwarded = new URLSearchParams(criteria);
            if (data?.snapshot) forwarded.set("snapshot", data.snapshot);
            navigation.onViewAll(mode, forwarded);
          }}
        >
          Xem tất cả
        </button>
      </div>
      <div
        className="source-cards related-source-cards"
        role="group"
        aria-label="Nguồn hoạt động liên quan"
      >
        {sources.map(([code, label, icon]) => (
          <button
            key={code}
            type="button"
            className={`source-card source-${code}`}
            aria-pressed={source === code}
            onClick={() => {
              setPage(0);
              setSource(source === code ? "" : code);
            }}
          >
            <span className="source-card-title">
              <Icon name={icon} />
              {label}
            </span>
            <strong>
              {data
                ? (data.source_counts[code] ?? 0).toLocaleString("vi-VN")
                : "—"}
            </strong>
          </button>
        ))}
      </div>
      {!current && <p role="status">Đang tra cứu lịch sử…</p>}
      {current?.error && (
        <p className="error" role="alert">
          {current.error}{" "}
          <button type="button" onClick={() => retry((n) => n + 1)}>
            Thử lại
          </button>
        </p>
      )}
      {data && !data.items.length && (
        <EmptyState
          title="Không có bản ghi cùng IP trong phạm vi đã chọn"
          description="Thử đổi khoảng thời gian, nguồn hoặc loại dữ liệu."
        />
      )}
      {data && data.items.length > 0 && (
        <div
          className="table-wrap related-table"
          role="region"
          aria-label="Bảng lịch sử cùng IP"
          tabIndex={0}
        >
          <table>
            <thead>
              <tr>
                <th>Thời gian</th>
                <th>Nguồn</th>
                <th>Luật hoặc loại sự kiện</th>
                <th>Kết quả</th>
                <th>Chi tiết</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((item) => {
                const ref = item.ref ?? item.id_text ?? String(item.id);
                const row = { kind: mode, ref, source: item.source };
                const isAi = sourceKey(item.source) === "AI";
                const category =
                  item.rule_name ??
                  (isAi ? "Phân tích AI" : item.data?.event_type);
                return (
                  <tr
                    key={activityIdentity(row)}
                    data-activity-record={activityIdentity(row)}
                  >
                    <td>
                      <Timestamp value={item.occurred_at} />
                    </td>
                    <td>
                      <SourceLabel source={item.source} />
                    </td>
                    <td>{category}</td>
                    <td>
                      {isAi && item.data ? (
                        aiOutcome(item.data)
                      ) : (
                        <>
                          {item.severity != null && !isAi && (
                            <span
                              className={`badge severity severity-${item.severity}`}
                            >
                              S{item.severity}
                            </span>
                          )}{" "}
                          {item.action ??
                            item.data?.outcome ??
                            item.data?.status_code ??
                            "—"}
                        </>
                      )}
                    </td>
                    <td>
                      <button
                        type="button"
                        onClick={() => navigation.onOpen(row, {
                          mode, source, hours, end, ip: seed.ip, page, snapshot: data.snapshot,
                        })}
                      >
                        {isAi ? "Chi tiết AI" : `Chi tiết #${ref}`}
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {data && (
        <div className="pagination">
          <button
            type="button"
            disabled={!page}
            onClick={() => setPage(page - 1)}
          >
            Trước
          </button>
          <span>
            {data.total} bản ghi · Trang {page + 1} /{" "}
            {Math.max(1, Math.ceil(data.total / pageSize))}
          </span>
          <button
            type="button"
            disabled={
              (page + 1) * pageSize >= data.total ||
              (page + 1) * pageSize > 1_000_000
            }
            onClick={() => setPage(page + 1)}
          >
            Tiếp
          </button>
        </div>
      )}
    </section>
  );
}
