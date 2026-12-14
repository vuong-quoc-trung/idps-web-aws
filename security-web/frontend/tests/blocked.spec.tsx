import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it, vi } from "vitest";
import { BlockEvidence } from "../src/BlockEvidence";

it("shows the actual rule instead of the technical decision key", () => {
  const html = renderToStaticMarkup(<BlockEvidence lease open={vi.fn()} record={{
    actor:"system", block_origin:"AUTO_POLICY", alert_source:"SURICATA", alert_id:823,
    rule_name:"SURICATA: SID 1000008", reason:"f".repeat(32), reason_display:"SURICATA: SID 1000008",
  }} />);
  expect(html).toContain("Cảnh báo #00823");
  expect(html).toContain("Suricata");
  expect(html).toContain("SID 1000008");
  expect(html).not.toContain("f".repeat(32));
});

it("shows a manual reason without inventing a link", () => {
  const html = renderToStaticMarkup(<BlockEvidence lease open={vi.fn()} record={{
    actor: "admin", block_origin:"MANUAL", reason:"Kiểm tra"
  }} />);
  expect(html).toContain("Quản trị viên (admin)");
  expect(html).toContain("Kiểm tra");
  expect(html).not.toContain("<button");
});
