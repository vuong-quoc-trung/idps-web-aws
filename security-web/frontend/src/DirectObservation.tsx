import { EvidenceGrid } from "./InvestigationDrawer";
import { identifier } from "./presentation";
import type { NetworkEvidence } from "./RequestEvidence";

export function ConnectionTuple({ network }: { network?: NetworkEvidence }) {
  const {
    network_source_ip: src,
    network_destination_ip: dst,
    source_port: sp,
    destination_port: dp,
  } = network ?? {};
  if (src == null && dst == null && sp == null && dp == null) return null;
  const endpoint = (address: unknown, port: unknown) => {
    const host = typeof address === "string" ? address : "";
    return (
      (host.includes(":") && port != null ? `[${host}]` : host || "—") +
      (port == null ? "" : `:${port}`)
    );
  };
  return (
    <div className="connection-tuple" aria-label="Kết nối quan sát">
      <div>
        <small>Nguồn mạng</small>
        <code>{endpoint(src, sp)}</code>
      </div>
      <span aria-hidden="true">→</span>
      <div>
        <small>Đích mạng</small>
        <code>{endpoint(dst, dp)}</code>
      </div>
    </div>
  );
}

export function AddressRoles({ network }: { network?: NetworkEvidence }) {
  const fields = [
    ["observed_client_ip", "Client quan sát"],
    ["network_source_ip", "Nguồn mạng"],
    ["peer_ip", "Peer"],
    ["proxy_ip", "Proxy"],
  ];
  const grouped = new Map<string, string[]>();
  for (const [key, label] of fields) {
    const value = network?.[key];
    if (typeof value === "string" && value)
      grouped.set(value, [...(grouped.get(value) ?? []), label]);
  }
  if (!grouped.size) return null;
  return (
    <EvidenceGrid
      compact
      values={Object.fromEntries(
        Array.from(grouped, ([ip, roles]) => [roles.join(" · "), ip]),
      )}
    />
  );
}

export function DirectObservation({
  source,
  canonical,
  network,
  txId,
}: {
  source: string;
  canonical: Record<string, unknown>;
  network?: NetworkEvidence;
  txId?: string | null;
}) {
  const sensor = source === "SURICATA";
  const student = source === "STUDENT_AUDIT";
  const protocol = network?.protocol ?? canonical.transport;
  const httpProtocol =
    typeof protocol === "string" && /^https?(?:\/.*)?$/i.test(protocol);
  const hasRequest = [
    canonical.http_method,
    canonical.uri_path,
    canonical.status_code,
    canonical.request_id,
  ].some((v) => v != null);
  const origin = canonical.suricata_origin as
    { post_proxy?: boolean } | undefined;
  const http = hasRequest ? (
    <section className="observation-section">
      <h3>{student ? "Yêu cầu ứng dụng" : "Yêu cầu HTTP"}</h3>
      <EvidenceGrid
        compact
        values={{
          "Phương thức": canonical.http_method,
          Endpoint: canonical.uri_path,
          "Mã HTTP": canonical.status_code,
          "Độ trễ (ms)": canonical.latency_ms,
          "Giao thức ứng dụng": httpProtocol
            ? protocol
            : canonical.http_method
              ? "HTTP"
              : undefined,
          ...(student
            ? {
                "Vai trò": canonical.role,
                "Kết quả nghiệp vụ": canonical.outcome,
                "Lý do audit": canonical.reason ?? canonical.event_type,
              }
            : {}),
          "Request ID": canonical.request_id,
          "Request (byte)": canonical.request_bytes,
          "Response (byte)": canonical.response_bytes,
        }}
      />
    </section>
  ) : null;
  const hasNetwork = [
    network?.network_source_ip,
    network?.network_destination_ip,
    network?.source_port,
    network?.destination_port,
    network?.observed_client_ip,
    network?.peer_ip,
    network?.proxy_ip,
  ].some((v) => v != null);
  return (
    <>
      {!sensor && http}
      {(hasNetwork || sensor || (!httpProtocol && protocol != null)) && (
        <section className="observation-section">
          <h3>{sensor ? "Kết nối tại sensor" : "Kết nối quan sát"}</h3>
          <ConnectionTuple network={network} />
          {!sensor && <AddressRoles network={network} />}
          <EvidenceGrid
            compact
            values={{
              "Giao thức mạng": httpProtocol ? undefined : protocol,
              "Điểm quan sát": network?.observation_point ?? canonical.source,
              Interface: network?.interface,
              "Vị trí thu":
                sensor && typeof origin?.post_proxy === "boolean"
                  ? origin.post_proxy
                    ? "Sau proxy"
                    : "Ngoài điểm thu sau proxy"
                  : undefined,
              "Flow ID": identifier(canonical.flow_id, canonical.flow_id),
              "Transaction ID": txId,
            }}
          />
        </section>
      )}
      {sensor && http}
    </>
  );
}
