export type FieldState = { status: string; reason?: string | null };

const labels: Record<string, string> = {
  OBSERVED: "Đã quan sát",
  VERIFIED: "Đã xác minh",
  UNVERIFIED: "Chưa xác minh",
  NOT_APPLICABLE: "Không áp dụng",
  NOT_COLLECTED: "Chưa thu thập",
  REDACTED: "Đã ẩn theo chính sách",
  CONFLICT: "Mâu thuẫn",
  UNAVAILABLE: "Không khả dụng",
  MISSING: "Thiếu bản ghi",
  REDACTED_BY_POLICY: "Đã ẩn theo chính sách",
  OUTSIDE_OBSERVATION_SCOPE: "Ngoài phạm vi đối chiếu",
  EXPIRED: "Đã hết hạn",
};
const reasons: Record<string, string> = {
  NO_EXACT_CLIENT_PROOF: "Chưa có bằng chứng xác minh đúng giao dịch.",
  DIRECT_WITNESS_NOT_RETAINED: "Bản ghi sensor chưa lưu dấu xác minh chéo nguồn của nhánh trực tiếp.",
  DIRECT_NON_UNIQUE_SOURCE: "Có nhiều bản ghi nguồn cho cùng định danh giao dịch.",
  DIRECT_EDGE_MISSING: "Thiếu bản ghi của NGINX tại edge.",
  DIRECT_AUDIT_MISSING: "Thiếu bản ghi Student Audit.",
  DIRECT_PROVENANCE_MISMATCH: "Định danh hoặc bằng chứng giữa edge và sensor không khớp.",
  INVALID_DIRECT_SOURCE: "Bản ghi nguồn chưa thỏa hợp đồng xác minh.",
  DIRECT_CLIENT_IP_MISSING: "Bản ghi edge thiếu địa chỉ client có thể xác minh.",
  DIRECT_HTTP_OR_CLIENT_MISMATCH: "Thông tin HTTP hoặc địa chỉ client giữa các nguồn không khớp.",
  DIRECT_LEG_HAS_NO_SIGNED_PROOF: "Nhánh trực tiếp quan sát tại sensor không có proof và receipt của nhánh ký.",
  SIGNED_PROOF_REQUIRED: "Chưa có trọn bộ bằng chứng ký cho giao dịch này.",
  NO_SENSOR_HTTP_IN_LOOKUP_WINDOW: "Chưa thấy bản ghi HTTP cùng định danh trong cửa sổ tra cứu.",
  MULTIPLE_SENSOR_HTTP_RECORDS: "Nhiều bản ghi HTTP cùng định danh. Liên kết được giữ lại để đối soát.",
  DISAGREEING_SENSOR_IDENTITY: "Định danh hoặc kết nối tại sensor có dữ liệu mâu thuẫn.",
  INVALID_SENSOR_EVIDENCE: "Bản ghi chưa thỏa cấu trúc bằng chứng tại sensor.",
  SENSOR_OBSERVATION_LEG_UNRECORDED: "Bản ghi chưa lưu nhánh quan sát.",
  NOT_RETAINED_IN_LEGACY_NORMALIZATION: "Bộ chuẩn hóa trước đây chưa lưu nhóm metadata này.",
  DISAGREEING_CLIENT_EVIDENCE: "Các quan sát về client có dữ liệu mâu thuẫn.",
  ABSENT_IN_SOURCE_CONTRACT_OR_RECORD:
    "Trường không có trong hợp đồng hoặc bản ghi nguồn.",
  OUTSIDE_OBSERVATION_ROLE: "Trường nằm ngoài phạm vi quan sát của nguồn.",
  AGGREGATE_SUBJECT:
    "Đối tượng của cảnh báo tổng hợp chưa được xác minh theo giao dịch.",
  NO_PROXY_ROLE_EVIDENCE: "Bản ghi chưa cung cấp bằng chứng về vai trò proxy.",
  NO_RETAINED_VALUE: "Bản ghi còn lưu không chứa giá trị.",
  NO_RETAINED_NATIVE_RULE_REVISION: "Bản ghi phát hiện đã lưu chưa chứa revision của sensor.",
  STALE_OR_FUTURE_INCIDENT_NO_BLOCK_PROPOSAL:
    "Tại lần đánh giá đã lưu, thời điểm sự kiện nằm ngoài cửa sổ cho phép đề xuất chặn.",
  IP_BLOCK_PROHIBITED_PROTECTED_OR_AMBIGUOUS_ATTRIBUTION:
    "Policy giới hạn đề xuất do bảo vệ địa chỉ hoặc bằng chứng quy thuộc chưa đủ.",
};

export function presentField(value: unknown, state?: FieldState) {
  const available =
    typeof value === "string" ||
    typeof value === "number" ||
    typeof value === "boolean";
  return {
    text: available
      ? String(value)
      : state
        ? (labels[state.status] ?? state.status)
        : "—",
    reason: state?.reason ? (reasons[state.reason] ?? state.reason) : undefined,
  };
}

const vietnamTime = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Ho_Chi_Minh",
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hourCycle: "h23",
});

export function localTime(value: string): string {
  const date = new Date(value);
  return Number.isFinite(date.valueOf())
    ? vietnamTime.format(date).replace(",", "")
    : "—";
}
export function utcFromVietnamInput(value: string): string {
  return new Date(value + "+07:00").toISOString();
}
export function vietnamInput(instant?: string): string {
  return instant
    ? new Date(Date.parse(instant) + 7 * 3600_000).toISOString().slice(0, 23)
    : "";
}

export function identifier(
  text: unknown,
  legacy?: unknown,
): string | undefined {
  if (typeof text === "string") return text;
  if (
    typeof legacy === "string" ||
    (typeof legacy === "number" && Number.isSafeInteger(legacy))
  )
    return String(legacy);
}

export function guardedIp(
  admin: boolean,
  candidate: string | null | undefined,
  proof: { status?: string; verifiedIp?: string | null },
): string | null {
  return admin &&
    candidate &&
    proof.status === "VERIFIED" &&
    proof.verifiedIp === candidate
    ? candidate
    : null;
}

export function evidenceObject(text?: string | null): Record<string, unknown> {
  try {
    const value = JSON.parse(text ?? "");
    if (value && typeof value === "object" && !Array.isArray(value))
      return value;
  } catch {
    /* The source text stays available for investigation. */
  }
  return {};
}

export function preventionLayers({
  decision,
  action,
  execution,
  enforcement,
}: {
  decision?: string | null;
  action?: string | null;
  execution?: string | null;
  enforcement?: string | null;
}) {
  return {
    "Quyết định": decision,
    "Thao tác được cấp quyền": action,
    "Kết quả thực thi": execution,
    "Hiệu lực đã xác minh": enforcement,
  };
}

export function detailButtonLabel(id: string): string {
  return /^\d+$/.test(id) ? `Chi tiết #${id.padStart(5, "0")}` : "Chi tiết";
}
