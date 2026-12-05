import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { ActivityCenter } from "../src/ActivityCenter";
import {
  advancedKeys,
  aiOutcome,
  csvText,
  navigation,
  normalizeFilters,
  pageQuery,
  readView,
} from "../src/activity";
import { ConnectionTuple, DirectObservation } from "../src/DirectObservation";
import { runtimeBadges } from "../src/RuntimeStatus";
import { localTime } from "../src/presentation";
import { SourceLabel } from "../src/SourceLabel";
import { AiEvidence } from "../src/RequestEvidence";

describe("P05 final UX", () => {
  it("keeps seven routes and remaps prior AI, Audit and record links", () => {
    expect(navigation.map(([route]) => route)).toEqual([
      "overview",
      "alerts",
      "logs",
      "blocked",
      "audit",
      "rules",
      "status",
    ]);
    const ai = readView("#/ai?request_id=" + "f".repeat(32));
    expect(ai.view).toBe("logs");
    expect(ai.filters.get("source")).toBe("AI");
    expect(ai.filters.get("record")).toBe("f".repeat(32));
    expect(readView("#application-audit").view).toBe("logs");
  });

  it("renders exactly four source controls and keeps advanced inputs closed initially", () => {
    for (const kind of ["alerts", "logs"] as const) {
      const html = renderToStaticMarkup(
        <ActivityCenter
          kind={kind}
          params={new URLSearchParams()}
          api={async () => {}}
          navigate={() => {}}
          refresh={0}
        />,
      );
      expect(html.match(/class="source-card source-/g)?.length).toBe(4);
      expect(html).not.toContain('class="activity-advanced"');
      expect(html).toContain("Xem tất cả");
      expect(html).not.toContain("Student Audit · 0");
    }
  });

  it("keeps filters compatible with the applied source and typed time window", () => {
    const options = new URLSearchParams({
      source: "AI",
      range: "6h",
      role: "ADMIN",
      flow_id: "7",
      inference: "LATE",
    });
    const selected = normalizeFilters("logs", options);
    expect(selected.toString()).toBe("source=AI&range=6h&inference=LATE");
    expect(advancedKeys("logs", "SURICATA", true)).toContain("tx_id");
    const clock = "2026-12-03T06:00:00.000Z";
    const page = pageQuery(selected, clock, 1, clock);
    expect(page.get("offset")).toBe("25");
    expect(page.get("snapshot")).toBe(clock);
    expect(page.get("from")).toBe("2026-12-03T00:00:00.000Z");
    expect(() =>
      pageQuery(
        new URLSearchParams(
          "range=custom&from=2026-12-04T00%3A00&to=2026-12-03T00%3A00",
        ),
        clock,
        0,
      ),
    ).toThrow();
  });

  it("does not turn observations into alerts and does not infer a score for errors", () => {
    expect(aiOutcome({ status: "SCORED", anomalous: true })).toBe(
      "Vượt ngưỡng",
    );
    expect(aiOutcome({ status: "SCORED", anomalous: false, late: true })).toBe(
      "Không vượt ngưỡng · Đến muộn",
    );
    expect(aiOutcome({ status: "ABSTAIN" })).toBe("Từ chối đánh giá");
    expect(aiOutcome({ status: "INFERENCE_ERROR" })).toBe("Lỗi suy luận");
    const html = renderToStaticMarkup(
      <AiEvidence
        result={{
          request_id: "id",
          status: "ABSTAIN",
          score: null,
          hybrid: null,
        }}
      />,
    );
    expect(html).not.toMatch(/Interface|Severity|Điểm 0/);
  });

  it("keeps addresses whole and shows protocol and IDs only in their own context", () => {
    const tuple = renderToStaticMarkup(
      <ConnectionTuple
        network={{
          network_source_ip: "192.0.2.17",
          source_port: 9443,
          network_destination_ip: "2001:db8::9",
          destination_port: 0,
        }}
      />,
    );
    expect(tuple).toContain("192.0.2.17:9443");
    expect(tuple).toContain("[2001:db8::9]:0");
    const html = renderToStaticMarkup(
      <DirectObservation
        source="SURICATA"
        network={{ protocol: "TCP" }}
        canonical={{ flow_id: "18446744073709551615" }}
        txId="0"
      />,
    );
    expect(html).toContain("18446744073709551615");
    expect(html).toContain("Transaction ID");
    expect(html).not.toMatch(/Yêu cầu HTTP|Vai trò|Proxy/);
    const student = renderToStaticMarkup(
      <DirectObservation
        source="STUDENT_AUDIT"
        canonical={{
          uri_path: "/api/status",
          transport: "HTTP/1.1",
          role: "ADMIN",
        }}
      />,
    );
    expect(student).toContain("ADMIN");
    expect(student).toContain("HTTP/1.1");
    expect(student).not.toContain("Giao thức mạng");
  });

  it("renders source colors through stable tokens and refuses to infer Auto Ban", () => {
    expect(
      renderToStaticMarkup(<SourceLabel source="APPLICATION" />),
    ).toContain("source-STUDENT_AUDIT");
    expect(renderToStaticMarkup(<SourceLabel source="AI" />)).toContain(
      "source-AI",
    );
    const checked_at = "2026-12-03T06:00:00Z";
    const live = Date.parse(checked_at);
    expect(
      runtimeBadges({ checked_at, enforcement_mode: "MANUAL" }, live)[1][1],
    ).toBe("Chưa xác minh");
    expect(
      runtimeBadges({ checked_at, auto_block_enabled: false }, live)[1][1],
    ).toBe("Tắt");
    expect(
      runtimeBadges(
        { checked_at, auto_block_enabled: false },
        live + 130000,
      )[1][1],
    ).toBe("Chưa xác minh");
  });

  it("keeps exact calendar formatting, original UTC in CSV and neutralizes formula cells", () => {
    expect(localTime("2026-12-03T06:00:00Z")).toBe("03/12/2026 13:00:00");
    expect(csvText([["2026-12-03T06:00:00Z", "=SUM(2)", "x,y"]])).toBe(
      '"2026-12-03T06:00:00Z","\'=SUM(2)","x,y"',
    );
  });
});
