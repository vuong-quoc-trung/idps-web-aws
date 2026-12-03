export function sourceIpLabel(a: {
  source: string;
  src_ip: string | null;
  client_ip?: string | null;
  network_src_ip?: string | null;
  client_ip_verified?: boolean | null;
  suricata_post_proxy?: boolean | null;
}): string {
  const local = (ip: string) => /^(127\.|::1$|::ffff:127\.)/i.test(ip);
  if (a.source !== "SURICATA")
    return a.src_ip && local(a.src_ip)
      ? "Nội bộ / chưa quy thuộc"
      : (a.src_ip ?? "—");
  if (a.client_ip_verified && a.client_ip && !local(a.client_ip))
    return `${a.client_ip} (Đã xác minh)`;
  if (a.network_src_ip)
    return local(a.network_src_ip)
      ? `${a.network_src_ip} (sensor nội bộ)`
      : `${a.network_src_ip} (IP mạng)`;
  if (a.suricata_post_proxy) return "Chưa xác minh";
  return a.src_ip ? `${a.src_ip} (IP mạng / lịch sử)` : "Chưa xác minh";
}
