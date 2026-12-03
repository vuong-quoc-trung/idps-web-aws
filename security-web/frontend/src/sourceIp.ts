export function isLoopback(ip: string): boolean {
  if (/^127\./.test(ip)) return true;
  if (!ip.includes(":") || !/^[\da-f:.]+$/i.test(ip)) return false;
  try {
    const canonical = new URL(`http://[${ip}]`).hostname;
    return canonical === "[::1]" || /^\[::ffff:7f[\da-f]{2}:/i.test(canonical);
  } catch {
    return false;
  }
}

export function sourceIpLabel(a: {
  source: string;
  src_ip: string | null;
  client_ip?: string | null;
  network_src_ip?: string | null;
  client_ip_verified?: boolean | null;
  suricata_post_proxy?: boolean | null;
}): string {
  if (a.source !== "SURICATA")
    return a.src_ip && isLoopback(a.src_ip)
      ? "Nội bộ / chưa quy thuộc"
      : (a.src_ip ?? "—");
  if (a.client_ip_verified && a.client_ip && !isLoopback(a.client_ip))
    return `${a.client_ip} (Đã xác minh)`;
  if (a.network_src_ip)
    return isLoopback(a.network_src_ip)
      ? "Client IP chưa xác minh"
      : `${a.network_src_ip} (IP mạng)`;
  if (a.suricata_post_proxy || (a.src_ip && isLoopback(a.src_ip)))
    return "Client IP chưa xác minh";
  return a.src_ip ? `${a.src_ip} (IP mạng / lịch sử)` : "Client IP chưa xác minh";
}
