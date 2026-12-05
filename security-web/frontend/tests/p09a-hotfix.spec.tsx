import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { pageCount, pageTokens, Pagination } from "../src/Pagination";
import { AiEvidence, DecisionHistory } from "../src/RequestEvidence";
import {
  aiState,
  decisionLabel,
  reasonSummaries,
} from "../src/decisionPresentation";

describe("Số trang và vùng hiện tại", () => {
  it("hiển thị endpoints, nhóm trang gần và một dấu rút gọn cho mỗi khoảng", () => {
    expect(pageTokens(0, 7)).toEqual([1, 2, 3, 4, 5, "gap-7", 7]);
    expect(pageTokens(3, 9)).toEqual([1, "gap-3", 3, 4, 5, "gap-9", 9]);
    expect(pageTokens(4, 9)).toEqual([1, "gap-4", 4, 5, 6, "gap-9", 9]);
    expect(pageTokens(8, 9)).toEqual([1, "gap-5", 5, 6, 7, 8, 9]);
    expect(pageTokens(0, 1)).toEqual([1]);
    expect(pageCount(1_000_025)).toBe(40_001);
    expect(pageCount(1_000_026)).toBe(40_001);
  });

  it("đánh dấu trang đang xem, khoảng bản ghi và vô hiệu hóa biên", () => {
    const html = renderToStaticMarkup(
      <Pagination page={0} total={170} shown={25} onPageChange={vi.fn()} />,
    );
    expect(html).toContain('aria-current="page"');
    expect(html).toContain("1–25 trên 170 bản ghi");
    expect(html).toMatch(/disabled="">« Đầu/);
    expect(html).not.toMatch(/disabled="">Cuối »/);
    const last = renderToStaticMarkup(
      <Pagination page={6} total={170} shown={20} onPageChange={vi.fn()} />,
    );
    expect(last).toContain("151–170 trên 170 bản ghi");
    expect(last).toMatch(/disabled="">Cuối »/);
  });
});

describe("Diễn giải bằng chứng và đánh giá", () => {
  it("giữ trạng thái thiếu receipt trung tính và giữ mã ở chi tiết kỹ thuật", () => {
    const html = renderToStaticMarkup(
      <AiEvidence
        result={{
          request_id: "a".repeat(32),
          status: "NO_AI_RECEIPT",
          score: null,
          hybrid: null,
        }}
      />,
    );
    expect(html).toContain(aiState("NO_AI_RECEIPT"));
    expect(html).toContain("<summary>Chi tiết kỹ thuật</summary>");
    expect(html.indexOf("NO_AI_RECEIPT")).toBeGreaterThan(
      html.indexOf("Chi tiết kỹ thuật"),
    );
    expect(html).not.toContain("So sánh điểm AI với ngưỡng");
  });

  it("giữ quyết định gốc và reason chưa dịch trong kỹ thuật, gộp mô tả trùng", () => {
    expect(decisionLabel("REVIEW")).toBe("Cần xem xét");
    expect(reasonSummaries(["UNKNOWN", "OTHER", "UNKNOWN"])).toHaveLength(1);
    const html = renderToStaticMarkup(
      <DecisionHistory
        api={vi.fn()}
        storedDecision={{
          policy_action: "REVIEW",
          policy_reasons: [
            "REQUEST_BOUND_RULE_EVIDENCE",
            "REQUEST_BOUND_RULE_EVIDENCE",
            "FUTURE_CODE",
          ],
          rule_risk: 90,
        }}
        runtimePrevention={{ mode: "MANUAL", autoBlock: false }}
      />,
    );
    expect(html).toContain("Cần xem xét");
    expect(html).toContain("Thủ công");
    expect(html).toContain("Chưa có thao tác thực thi được ghi nhận.");
    expect(html.match(/Có bằng chứng phát hiện gắn với request/g)).toHaveLength(
      1,
    );
    expect(html.indexOf("FUTURE_CODE")).toBeGreaterThan(
      html.indexOf("Chi tiết kỹ thuật của quyết định"),
    );
  });
});
