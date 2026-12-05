import type { Center } from "./activity";
import type { AiResult } from "./hybridLookup";
import { vietnamInput } from "./presentation";
import type { NetworkEvidence } from "./RequestEvidence";
import type { AiAlertContext } from "./aiAlertContext";

export type DetailTarget = { kind: Center; ref: string };
export type ActivityRecord = DetailTarget & { source: string };
export type HistorySeed = {
  ip: string;
  role: string;
  status: "VERIFIED" | "OBSERVED";
};
export type HistoryHours = 1 | 24 | 168;

function address(value: unknown): string | undefined {
  if (typeof value !== "string" || value.trim() !== value) return;
  if (/^\d{1,3}(?:\.\d{1,3}){3}$/.test(value)) {
    const [first, second, ...rest] = value.split(".").map(Number);
    if (
      first === 0 ||
      first === 127 ||
      first >= 224 ||
      (first === 169 && second === 254) ||
      [first, second, ...rest].some((part) => part > 255)
    )
      return;
    return value;
  }
  if (!value.includes(":") || !/^[\da-f:.]+$/i.test(value)) return;
  try {
    const canonical = new URL(`http://[${value}]`).hostname.slice(1, -1);
    const mapped = /^::ffff:([\da-f]+):([\da-f]+)$/i.exec(canonical);
    if (mapped) {
      const hi = parseInt(mapped[1], 16),
        lo = parseInt(mapped[2], 16);
      if (!address([hi >> 8, hi & 255, lo >> 8, lo & 255].join("."))) return;
    }
    if (
      canonical === "::" ||
      canonical === "::1" ||
      /^(?:fe[89ab]|ff)/i.test(canonical)
    )
      return;
    return value;
  } catch {
    return;
  }
}

export function aiAlertSeed(context?: AiAlertContext): HistorySeed | undefined {
  const ip = context?.attribution === "OBSERVED" ? address(context.client_ip) : undefined;
  if (ip) return { ip, role: "Client IP quan sát tại NGINX", status: "OBSERVED" };
}

export function directInvestigationSeed(evidence?: {
  status: string;
  basis?: string;
  scope?: string;
  client_ip?: string | null;
} | null): HistorySeed | undefined {
  if (evidence?.status !== "VERIFIED" ||
      evidence.basis !== "DIRECT_EDGE_WITNESS_AND_AUDIT" ||
      evidence.scope !== "INVESTIGATION_ONLY") return;
  const ip = address(evidence.client_ip);
  if (ip) return { ip, role: "Client IP xác minh để điều tra", status: "VERIFIED" };
}

export type AuditGroup = {
  subject_scope: "IP_GROUP" | "ACTOR_GROUP";
  subject_ip: string | null;
  subject_status: "OBSERVED" | "UNAVAILABLE";
  subject_provenance: string | null;
  prevention_eligible: false;
  trigger_reason: string | null;
  trigger: Record<string, unknown> | null;
};

export function auditGroupSeed(group?: AuditGroup | null): HistorySeed | undefined {
  if (group?.subject_scope !== "IP_GROUP" || group.subject_status !== "OBSERVED"
      || group.subject_provenance !== "STORED_ALERT_GROUP_ADDRESS"
      || group.prevention_eligible !== false) return;
  const ip = address(group.subject_ip);
  if (ip) return { ip, status: "OBSERVED", role: "IP chủ thể quan sát được của nhóm cảnh báo" };
}

export function networkSeed(
  network?: NetworkEvidence,
  nativeCapture?: boolean,
): HistorySeed | undefined {
  if (
    !network ||
    network.canonical_scope === "TRIGGER_REQUEST" ||
    network.basis === "ACTOR_GROUP"
  )
    return;
  const verified = address(network.verified_client_ip);
  if (network.status === "VERIFIED" && verified)
    return { ip: verified, role: "Client IP xác minh để điều tra", status: "VERIFIED" };
  const observed = address(network.observed_client_ip);
  if (network.status === "OBSERVED" && observed)
    return { ip: observed, role: "Client IP quan sát", status: "OBSERVED" };
  const source = address(network.network_source_ip);
  if (
    network.observation_point === "SURICATA" &&
    nativeCapture === true &&
    source &&
    source !== network.peer_ip &&
    source !== network.proxy_ip
  ) {
    return {
      ip: source,
      role: "IP nguồn mạng quan sát tại Suricata",
      status: "OBSERVED",
    };
  }
}

export function aiSeed(result: AiResult): HistorySeed | undefined {
  const ip = address(result.client_ip);
  const proof = result.request_evidence;
  if (
    !ip ||
    proof?.status === "CONFLICT" ||
    result.correlation_status === "AMBIGUOUS"
  )
    return;
  const verified =
    proof?.status === "VERIFIED" &&
    proof.basis === "SIGNED_REQUEST_TRANSACTION" &&
    proof?.request_id === result.request_id &&
    proof.edge.client_ip === ip;
  return {
    ip,
    role: verified ? "Client IP xác minh tại NGINX" : "Client IP quan sát tại NGINX",
    status: verified ? "VERIFIED" : "OBSERVED",
  };
}

export function activityIdentity(record: ActivityRecord): string {
  return `${record.kind}:${record.source}:${record.ref}`;
}

export function activityFilters(
  seed: HistorySeed,
  record: ActivityRecord,
  mode: Center,
  source: string,
  hours: HistoryHours,
  end: string,
) {
  const params = new URLSearchParams({
    same_ip: seed.ip,
    range: "custom",
    from: vietnamInput(
      new Date(Date.parse(end) - hours * 3600000).toISOString(),
    ),
    to: vietnamInput(end),
  });
  if (source) params.set("source", source);
  if (record.kind === mode)
    params.set("omit", record.source + ":" + record.ref);
  return params;
}

export function linkedEvidenceState(input: {
  basis?: string | null;
  attribution?: string | null;
  correlation?: string | null;
  sensorStatus?: string | null;
  hasHttp?: boolean;
  hasEvidence?: boolean;
}) {
  if (input.hasEvidence) return undefined;
  if (
    input.attribution === "CONFLICT" ||
    input.correlation === "AMBIGUOUS" ||
    input.correlation === "CONFLICT" ||
    input.sensorStatus === "CONFLICT"
  )
    return {
      title: "Bằng chứng mâu thuẫn",
      detail: "Dữ liệu hiện có chưa xác nhận được giao dịch liên kết.",
    };
  if (input.basis === "FLOW_CONTEXT" && !input.hasHttp)
    return {
      title: "Không có bằng chứng liên kết ở cấp giao dịch HTTP",
      detail:
        "Đây là cảnh báo thuộc ngữ cảnh kết nối mạng. Xem thông tin mạng tại Quan sát trực tiếp hoặc lịch sử cùng IP tại Hoạt động liên quan.",
    };
  if (input.attribution === "NOT_APPLICABLE")
    return {
      title: "Không áp dụng",
      detail: "Bản ghi nằm ngoài phạm vi quy thuộc được hỗ trợ.",
    };
  if (
    input.attribution === "UNAVAILABLE" ||
    input.sensorStatus === "UNAVAILABLE"
  )
    return {
      title: "Dữ liệu không khả dụng",
      detail: "API không cung cấp dữ liệu liên kết cho bản ghi này.",
    };
  if (input.attribution === "UNVERIFIED")
    return {
      title: "Chưa xác minh",
      detail: "Chưa có căn cứ xác minh liên kết ở cấp giao dịch.",
    };
  return {
    title: "Chưa có bằng chứng liên kết",
    detail: "Chưa có bản ghi hoặc giao dịch liên kết để hiển thị.",
  };
}
