import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import {
  EvidenceGrid,
  TechnicalJson,
  Timestamp,
} from "../src/InvestigationDrawer";
import { aiPrefill, Comparison, NetworkFields } from "../src/RequestEvidence";
import {
  detailButtonLabel,
  guardedIp,
  identifier,
  presentField,
  preventionLayers,
  utcFromVietnamInput,
  vietnamInput,
} from "../src/presentation";
import type { AiResult } from "../src/hybridLookup";

describe("P05 presentation", () => {
  it("pads detail labels without truncating large IDs or exposing receipt keys", () => {
    expect(detailButtonLabel("642")).toBe("Chi tiết #00642");
    expect(detailButtonLabel("04821")).toBe("Chi tiết #04821");
    expect(detailButtonLabel("11090")).toBe("Chi tiết #11090");
    expect(detailButtonLabel("9223372036854775807")).toBe("Chi tiết #9223372036854775807");
    expect(detailButtonLabel("")).toBe("Chi tiết");
  });
  it("hydrates the persisted theme before application rendering and uses system preference initially", () => {
    const bootstrap = readFileSync("public/theme.js", "utf8");
    for (const [saved, matches, expected] of [
      ["light", true, "light"],
      ["dark", false, "dark"],
      [null, true, "dark"],
      ["bad", false, "light"],
    ] as const) {
      const document = { documentElement: { dataset: { theme: "" } } };
      runInNewContext(bootstrap, {
        document,
        matchMedia: () => ({ matches }),
        localStorage: { getItem: () => saved },
      });
      expect(document.documentElement.dataset.theme).toBe(expected);
    }
  });

  it("uses missing labels and reasons from evidence state only", () => {
    expect(presentField(null).text).toBe("—");
    expect(
      presentField(null, {
        status: "NOT_COLLECTED",
        reason: "NO_RETAINED_VALUE",
      }),
    ).toEqual({
      text: "Chưa thu thập",
      reason: "Bản ghi còn lưu không chứa giá trị.",
    });
    expect(presentField(null, { status: "REDACTED" }).text).toBe(
      "Đã ẩn theo chính sách",
    );
    expect(presentField(null, { status: "CONFLICT" }).text).toBe("Mâu thuẫn");
    expect(
      renderToStaticMarkup(
        <EvidenceGrid values={{ Role: null, "Transaction ID": 0 }} />,
      ),
    ).not.toContain("Ẩn danh");
  });

  it("keeps zero and full-width identifiers without trusting rounded legacy numbers", () => {
    expect(identifier("0", 0)).toBe("0");
    expect(identifier(undefined, 0)).toBe("0");
    expect(identifier("18446744073709551615", 18446744073709551615)).toBe(
      "18446744073709551615",
    );
    expect(identifier(null, Number.MAX_SAFE_INTEGER + 1)).toBeUndefined();
    expect(
      renderToStaticMarkup(<EvidenceGrid values={{ "Transaction ID": 0 }} />),
    ).toMatch(/>0<\/dd>/);
  });

  it("shows Vietnam time independently of browser timezone and retains the original UTC value", () => {
    const timestamp = "2026-12-02T22:28:01.235Z";
    const html = renderToStaticMarkup(<Timestamp value={timestamp} />);
    expect(html).toContain(timestamp);
    expect(html).toContain("05:28:01");
    expect(utcFromVietnamInput(vietnamInput(timestamp))).toBe(timestamp);
  });

  it("splits explicit servlet application protocol from transport", () => {
    const html = renderToStaticMarkup(
      <NetworkFields
        network={{ protocol: "HTTP/1.1" }}
        canonical={{ source: "STUDENT_AUDIT" }}
      />,
    );
    expect(html).toMatch(/Giao thức mạng<\/dt><dd>—<\/dd>/);
    expect(html).toMatch(/Giao thức ứng dụng<\/dt><dd>HTTP\/1.1<\/dd>/);
  });

  it("deduplicates formatted JSON while retaining original numbers and nested values", () => {
    const json = '{"flow":18446744073709551615,"a":[null,{"s":"x y"}]}';
    const html = renderToStaticMarkup(
      <TechnicalJson
        records={[
          { title: "Source", text: json },
          {
            title: "Duplicate",
            text: json.replaceAll(":", ": "),
          },
        ]}
      />,
    );
    expect(html).toContain("18446744073709551615");
    expect(html).toContain("x y");
    expect(html).not.toContain("Duplicate");
  });

  it("uses the DTO threshold and the API comparison outcome with exact precision", () => {
    const result = {
      request_id: "r",
      status: "SCORED",
      score: 0.60367505285426,
      threshold: 0.60367505285426,
      anomalous: false,
      hybrid: "ALERT",
    };
    const html = renderToStaticMarkup(<Comparison result={result} />);
    expect(html).toContain("0.60367505285426");
    expect(html).toContain("điểm &gt; ngưỡng");
    expect(html).toContain("Không vượt ngưỡng");
    expect(
      renderToStaticMarkup(
        <Comparison result={{ ...result, threshold: null }} />,
      ),
    ).toBe("");
  });

  it("allows IP prefill only for an admin and verified matching attribution", () => {
    const ip = "192.0.2.5";
    const proof = { status: "VERIFIED", verifiedIp: ip };
    expect(guardedIp(false, ip, proof)).toBeNull();
    expect(guardedIp(true, ip, { ...proof, status: "CONFLICT" })).toBeNull();
    expect(
      guardedIp(true, ip, { ...proof, status: "NOT_APPLICABLE" }),
    ).toBeNull();
    expect(guardedIp(true, "192.0.2.99", proof)).toBeNull();
    expect(guardedIp(true, ip, proof)).toBe(ip);
    const result: AiResult = {
      request_id: "r",
      status: "SCORED",
      score: 0.2,
      hybrid: "ALERT",
      client_ip: ip,
      request_evidence: {
        status: "VERIFIED",
        basis: "SIGNED_REQUEST_TRANSACTION",
        request_id: "different",
        flow_id: "1",
        tx_id: "0",
        edge: { client_ip: ip },
        rules: [],
        execution_history: [],
      },
    };
    expect(aiPrefill(true, result)).toBeNull();
  });

  it("keeps a decision, authorized action, execution and observed enforcement independent", () => {
    expect(
      preventionLayers({
        decision: "ALERT",
        action: "BLOCK",
        execution: "SUCCESS",
      }),
    ).toEqual({
      "Quyết định": "ALERT",
      "Thao tác được cấp quyền": "BLOCK",
      "Kết quả thực thi": "SUCCESS",
      "Hiệu lực đã xác minh": undefined,
    });
  });
});
