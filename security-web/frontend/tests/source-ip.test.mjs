import test from "node:test";
import assert from "node:assert/strict";
import { logClientIpLabel, sourceIpLabel } from "../src/sourceIp.ts";
test("post-proxy source never silently falls back to proxy", () => {
  const a = {
    source: "SURICATA",
    src_ip: "192.168.20.1",
    suricata_post_proxy: true,
  };
  assert.equal(sourceIpLabel(a), "Client IP chưa xác minh");
  assert.equal(
    sourceIpLabel({
      ...a,
      client_ip: "192.168.10.10",
      client_ip_verified: true,
    }),
    "192.168.10.10 (Đã xác minh)",
  );
  assert.equal(
    sourceIpLabel({ ...a, network_src_ip: "127.77.0.1" }),
    "Client IP chưa xác minh",
  );
  assert.equal(sourceIpLabel({ ...a, network_src_ip: "0:0:0:0:0:ffff:7f4d:1" }),
    "Client IP chưa xác minh");
  assert.equal(sourceIpLabel({...a, client_ip: "127.0.0.1", client_ip_verified:true}), "Client IP chưa xác minh");
  assert.equal(
    sourceIpLabel({ ...a, network_src_ip: "192.0.2.12" }),
    "192.0.2.12 (IP mạng)",
  );
  assert.equal(
    sourceIpLabel({
      ...a,
      client_ip: "192.168.10.10",
      client_ip_verified: false,
    }),
    "Client IP chưa xác minh",
  );
});
test("legacy network identity and other sources remain distinct", () => {
  assert.equal(
    sourceIpLabel({ source: "SURICATA", src_ip: "192.168.10.10" }),
    "192.168.10.10 (IP mạng / lịch sử)",
  );
  assert.equal(
    sourceIpLabel({ source: "NGINX", src_ip: "192.168.10.10" }),
    "192.168.10.10",
  );
});

test("direct investigation uses the same fail-closed label in both list formats", () => {
  const row = { source: "SURICATA", src_ip: "127.77.0.1", client_ip: "127.77.0.1" };
  const direct = {
    status: "VERIFIED", scope: "INVESTIGATION_ONLY", basis: "DIRECT_EDGE_WITNESS_AND_AUDIT",
    prevention_eligible: false, client_ip: "192.0.2.8",
  };
  for (const [proof, expected] of [
    [direct, "192.0.2.8 (Đã xác minh)"],
    [{ ...direct, status: "CONFLICT" }, "Client IP chưa xác minh"],
    [{ ...direct, prevention_eligible: true }, "Client IP chưa xác minh"],
    [{ ...direct, client_ip: "::ffff:127.77.0.1" }, "Client IP chưa xác minh"],
  ]) {
    const value = { ...row, direct_attribution: proof };
    assert.equal(sourceIpLabel(value), expected);
    assert.equal(logClientIpLabel(value.source, value), expected);
  }
});
