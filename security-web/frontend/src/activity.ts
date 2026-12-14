export const sources = [
  ["SURICATA", "Suricata", "network"],
  ["NGINX", "NGINX", "status"],
  ["STUDENT_AUDIT", "Student Audit", "application-audit"],
  ["AI", "AI", "ai"],
] as const;
export type Source = (typeof sources)[number][0];
export type Center = "alerts" | "logs";
export const navigation = [
  ["overview", "Tổng quan", "overview"],
  ["alerts", "Cảnh báo", "alerts"],
  ["logs", "Nhật ký giám sát", "application-audit"],
  ["blocked", "IP bị chặn", "blocked"],
  ["audit", "Nhật ký thao tác", "audit"],
  ["rules", "Luật phát hiện", "rules"],
  ["status", "Trạng thái hệ thống", "status"],
] as const;
export type View = (typeof navigation)[number][0];

export function sourceKey(value: string) {
  return value === "APPLICATION"
    ? "STUDENT_AUDIT"
    : value === "AI_SHADOW"
      ? "AI"
      : value;
}

export function readView(hash: string) {
  const [path, query] = hash.replace(/^#\/?/, "").split("?", 2);
  const filters = new URLSearchParams(query);
  if (path === "ai") {
    filters.set("source", "AI");
    if (filters.has("request_id"))
      filters.set("record", filters.get("request_id")!);
    return { view: "logs" as View, filters };
  }
  const alias =
    path === "application-audit" || path === "audit-application"
      ? "logs"
      : path === "actions" ? "audit" : path;
  return {
    view: navigation.find(([id]) => id === alias)?.[0] ?? "overview",
    filters,
  };
}

export function autoBlockWindow(stats: { from: string; to: string }) {
  return new URLSearchParams({ from: stats.from, to: stats.to });
}

export const ranges = [
  ["1h", "1 giờ", 1],
  ["6h", "6 giờ", 6],
  ["24h", "24 giờ", 24],
  ["7d", "7 ngày", 168],
  ["custom", "Tùy chỉnh", null],
] as const;

export const filterLabels = {
  rule_code: "Rule ID / SID",
  same_ip: "Cùng IP",
  omit: "Bản ghi đang xem",
  client_ip: "IP chính xác",
  dest_ip: "IP đích",
  endpoint: "Endpoint",
  request_id: "Request ID",
  flow_id: "Flow ID",
  tx_id: "Transaction ID",
  http_method: "Phương thức HTTP",
  status_code: "Mã HTTP",
  role: "Vai trò",
  triage_status: "Trạng thái xử lý",
  action: "Hành động phát hiện",
  inference: "Kết quả AI",
  from: "Từ (UTC+7)",
  to: "Đến (UTC+7)",
} as const;
export type FilterKey = keyof typeof filterLabels;

export function advancedKeys(
  kind: Center,
  source: string,
  custom: boolean,
): FilterKey[] {
  const fields: FilterKey[] =
    kind === "alerts"
      ? [
          ...(source === "AI" ? [] : ["rule_code" as const]),
          "client_ip",
          "dest_ip",
          "triage_status",
          "action",
        ]
      : [
          "endpoint",
          "request_id",
          "client_ip",
          "http_method",
          "status_code",
          ...(source === "STUDENT_AUDIT" ? ["role" as const] : []),
          ...(source === "SURICATA"
            ? ["flow_id" as const, "tx_id" as const]
            : []),
          ...(source === "AI" ? ["inference" as const] : []),
        ];
  return custom ? [...fields, "from", "to"] : fields;
}

export function normalizeFilters(kind: Center, input: URLSearchParams) {
  const source = sources.some(([code]) => code === input.get("source"))
    ? input.get("source")!
    : "";
  const mode = ranges.some(([code]) => code === input.get("range"))
    ? input.get("range")!
    : "24h";
  const allowed = [
    "search",
    ...(kind === "alerts" && source !== "AI" ? ["severity"] : []),
    ...advancedKeys(kind, source, mode === "custom"),
  ];
  const output = new URLSearchParams();
  if (source) output.set("source", source);
  if (mode !== "24h") output.set("range", mode);
  for (const key of allowed) {
    const value = input.get(key)?.trim();
    if (value) output.set(key, value);
  }
  const sameIp = input.get("same_ip");
  if (sameIp && mode === "custom") {
    output.set("same_ip", sameIp);
    const omitted = input.get("omit");
    if (omitted) output.set("omit", omitted);
    const snapshot = input.get("snapshot");
    if (snapshot && Number.isFinite(Date.parse(snapshot)))
      output.set("snapshot", snapshot);
  }
  return output;
}

export const pageSize = 25;
export function pageQuery(
  filters: URLSearchParams,
  now: string,
  page: number,
  snapshot?: string,
) {
  const q = new URLSearchParams(filters);
  const mode = q.get("range") ?? "24h";
  q.delete("range");
  const hours = ranges.find(([code]) => code === mode)?.[2];
  if (hours)
    q.set("from", new Date(Date.parse(now) - hours * 3_600_000).toISOString());
  else {
    for (const key of ["from", "to"] as const) {
      const local = q.get(key);
      if (local) q.set(key, new Date(local + "+07:00").toISOString());
    }
  }
  if (
    q.has("from") &&
    q.has("to") &&
    Date.parse(q.get("from")!) >= Date.parse(q.get("to")!)
  )
    throw new Error("Thời gian bắt đầu phải trước thời gian kết thúc.");
  q.set("limit", String(pageSize));
  q.set("offset", String(page * pageSize));
  if (snapshot) q.set("snapshot", snapshot);
  return q;
}

export function aiOutcome(value: {
  status?: string | null;
  late?: boolean | null;
  anomalous?: boolean | null;
}) {
  const names: Record<string, string> = {
    ABSTAIN: "Từ chối đánh giá",
    INFERENCE_ERROR: "Lỗi suy luận",
    ERROR: "Lỗi suy luận",
    CONFLICT: "Mâu thuẫn",
    PENDING: "Đang chờ",
    LATE: "Đến muộn",
    NO_AI_RECEIPT: "Chưa có biên nhận",
  };
  const state =
    value.status === "SCORED"
      ? value.anomalous == null
        ? "Đã phân tích"
        : value.anomalous
          ? "Vượt ngưỡng"
          : "Không vượt ngưỡng"
      : value.status
        ? (names[value.status] ?? value.status)
        : "Chưa xác minh";
  return value.late && value.status !== "LATE" ? state + " · Đến muộn" : state;
}

export function csvText(rows: unknown[][]) {
  return rows
    .map((row) =>
      row
        .map(
          (value) =>
            '"' +
            String(value ?? "")
              .replace(/^[=+@\-\t\r\n]/, "'$&")
              .replaceAll('"', '""') +
            '"',
        )
        .join(","),
    )
    .join("\r\n");
}
