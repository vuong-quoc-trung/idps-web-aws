const aiStates: Record<string, string> = {
  SCORED: "Đã phân tích.",
  NO_AI_RECEIPT: "Chưa có kết quả phân tích AI được liên kết với request này.",
  ABSTAIN: "AI chưa thể hoàn tất phân tích.",
  INSUFFICIENT_INPUT: "Không có đủ thông tin để phân tích.",
  OUT_OF_SCOPE: "Nằm ngoài phạm vi phân tích hiện tại.",
  OUTSIDE_OBSERVATION_SCOPE: "Nằm ngoài phạm vi phân tích hiện tại.",
  PENDING: "Đang chờ xử lý.",
  LATE: "Kết quả phân tích đến muộn.",
  CONFLICT: "Các bản ghi phân tích chưa nhất quán.",
  ERROR: "Đã xảy ra lỗi khi phân tích.",
  INFERENCE_ERROR: "Đã xảy ra lỗi khi phân tích.",
};

export function aiState(status?: string | null) {
  return status && Object.hasOwn(aiStates, status)
    ? aiStates[status]
    : "Chưa xác định được trạng thái phân tích AI.";
}

const decisions: Record<string, string> = {
  REVIEW: "Cần xem xét",
  ALERT: "Cảnh báo",
  LOG_ONLY: "Chỉ ghi nhận",
  PROPOSE_BLOCK: "Đề xuất chặn",
};

export function decisionLabel(action?: string | null) {
  if (!action) return undefined;
  return Object.hasOwn(decisions, action)
    ? decisions[action]
    : "Kết quả cần đối chiếu";
}

const reasons: Record<string, string> = {
  REQUEST_BOUND_RULE_EVIDENCE: "Có bằng chứng phát hiện gắn với request.",
  UNCALIBRATED_AI_ABOVE_FROZEN_OPERATING_POINT:
    "Điểm AI vượt ngưỡng tư vấn đã đặt.",
  REQUEST_BOUND_HTTPS_AI_ADVISORY: "Có kết quả AI tư vấn gắn với request.",
  AI_UNAVAILABLE_OR_FEATURE_UNSUPPORTED:
    "Không có kết quả AI phù hợp để dùng trong đánh giá này.",
  REPEATED_APPLICATION_DENIALS_NOT_ATTACK_GROUND_TRUTH:
    "Ứng dụng ghi nhận nhiều lượt từ chối truy cập.",
  IP_BLOCK_PROHIBITED_PROTECTED_OR_AMBIGUOUS_ATTRIBUTION:
    "Chính sách hạn chế đề xuất do địa chỉ được bảo vệ hoặc chưa đủ căn cứ quy thuộc.",
  STALE_OR_FUTURE_INCIDENT_NO_BLOCK_PROPOSAL:
    "Tại lần đánh giá đã lưu, sự kiện nằm ngoài cửa sổ cho phép đề xuất chặn.",
  AMBIGUOUS_CORRELATION: "Chưa thể xác định liên kết duy nhất giữa các nguồn.",
  INCOMPLETE_OR_LATE_SENSOR_EVIDENCE:
    "Bằng chứng từ cảm biến thiếu hoặc đến muộn.",
};

export function reasonSummaries(codes: readonly string[] = []) {
  return [
    ...new Set(
      codes.map((code) =>
        Object.hasOwn(reasons, code)
          ? reasons[code]
          : "Có lý do khác trong chi tiết kỹ thuật.",
      ),
    ),
  ];
}

export function protectionMode(mode?: string) {
  if (mode === "MANUAL") return "Thủ công";
  if (mode === "AUTO" || mode === "AUTOMATIC") return "Tự động";
  if (mode === "OFF" || mode === "DISABLED") return "Tắt thực thi";
  return undefined;
}

export function executionLabel(status: string) {
  switch (status) {
    case "PENDING":
      return "Đang chờ";
    case "SUCCESS":
      return "Thực thi thành công";
    case "FAILED":
    case "ERROR":
      return "Thực thi thất bại";
    default:
      return "Xem trạng thái trong chi tiết kỹ thuật";
  }
}
