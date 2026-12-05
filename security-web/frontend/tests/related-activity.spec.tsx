import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { aiAlertContext, aiAlertEndpoint, type AiAlertContext } from "../src/aiAlertContext";
import { AlertConnection, logConnectionIp, logDetailLabel } from "../src/ActivityCenter";
import { manualIPv4 } from "../src/AlertDetail";
import {
  investigationTabs,
  InvestigationDrawer,
} from "../src/InvestigationDrawer";
import { RelatedActivity, LinkedEvidenceEmpty } from "../src/RelatedActivity";
import {
  activityFilters,
  activityIdentity,
  aiSeed,
  aiAlertSeed,
  auditGroupSeed,
  directInvestigationSeed,
  linkedEvidenceState,
  networkSeed,
} from "../src/relatedActivity";
import { navigation, normalizeFilters, pageQuery } from "../src/activity";
import type { AiResult } from "../src/hybridLookup";

const noNavigation = { onOpen: () => {}, onViewAll: () => {} };
const record = { kind: "alerts", source: "SURICATA", ref: "226" } as const;
const ip = "192.0.2.14";
const seed = {
  ip,
  role: "IP nguồn mạng quan sát tại Suricata",
  status: "OBSERVED",
} as const;

describe("same-IP investigation", () => {
  it("retains seven sidebar targets and the five drawer tabs in order", () => {
    expect(navigation).toHaveLength(7);
    expect(investigationTabs.map(([label]) => label)).toEqual([
      "Quan sát trực tiếp",
      "Bằng chứng liên kết",
      "Hoạt động liên quan",
      "Hybrid & Prevention",
      "JSON kỹ thuật",
    ]);
    const body = renderToStaticMarkup(
      <InvestigationDrawer
        title="test"
        panels={[1, 2, 3, 4, 5]}
        onClose={() => {}}
      />,
    );
    expect(body.match(/role="tab"/g)).toHaveLength(5);
  });

  it("separates observed network source from verified client and refuses proxy or aggregate fallback", () => {
    const tcp = {
      observation_point: "SURICATA",
      basis: "FLOW_CONTEXT",
      status: "NOT_APPLICABLE",
      network_source_ip: ip,
    };
    expect(networkSeed(tcp, true)).toEqual(seed);
    expect(networkSeed(tcp, false)).toBeUndefined();
    expect(networkSeed(tcp)).toBeUndefined();
    expect(networkSeed({ ...tcp, proxy_ip: ip }, true)).toBeUndefined();
    expect(
      networkSeed({ ...tcp, network_source_ip: "::ffff:127.0.0.1" }, true),
    ).toBeUndefined();
    expect(
      networkSeed({ ...tcp, canonical_scope: "TRIGGER_REQUEST" }, true),
    ).toBeUndefined();
    expect(
      networkSeed({
        status: "VERIFIED",
        verified_client_ip: ip,
        observed_client_ip: "192.0.2.9",
      }),
    ).toEqual({ ip, role: "Client IP xác minh để điều tra", status: "VERIFIED" });
    expect(
      networkSeed({
        status: "OBSERVED",
        observed_client_ip: ip,
        observation_point: "STUDENT_AUDIT",
      })?.status,
    ).toBe("OBSERVED");
  });

  it("uses the persisted observed IP subject and discards actor, proxy and request-only attribution", () => {
    const group = {
      subject_scope: "IP_GROUP", subject_ip: ip, subject_status: "OBSERVED",
      subject_provenance: "STORED_ALERT_GROUP_ADDRESS", prevention_eligible: false,
      trigger_reason: null, trigger: { client_ip: "192.0.2.9" },
    } as const;
    expect(auditGroupSeed(group)).toMatchObject({ip, status: "OBSERVED"});
    expect(auditGroupSeed({...group, subject_scope: "ACTOR_GROUP"})).toBeUndefined();
    expect(auditGroupSeed({...group, subject_ip: null})).toBeUndefined();
    expect(auditGroupSeed({...group, subject_ip: "::ffff:127.0.0.1"})).toBeUndefined();
    expect(auditGroupSeed({...group, subject_provenance: "TRIGGER_REQUEST"})).toBeUndefined();
    const link = directInvestigationSeed({
      scope: "INVESTIGATION_ONLY", status: "VERIFIED",
      basis: "DIRECT_EDGE_WITNESS_AND_AUDIT", client_ip: ip,
    });
    const markup = renderToStaticMarkup(<RelatedActivity api={async () => {}} seed={link}
      record={record} navigation={noNavigation} />);
    expect(markup).toContain("Client IP xác minh để điều tra");
    expect(markup).not.toContain("· Đã xác minh");
  });

  it("treats AI edge values as observations until proof is for the current request and matches", () => {
    const result: AiResult = {
      request_id: "receipt",
      status: "SCORED",
      score: 0.3,
      hybrid: null,
      client_ip: ip,
      request_evidence: {
        status: "VERIFIED",
        basis: "SIGNED_REQUEST_TRANSACTION",
        request_id: "other",
        flow_id: "1",
        tx_id: "0",
        edge: { client_ip: ip },
        rules: [],
        execution_history: [],
      },
    };
    expect(aiSeed(result)?.status).toBe("OBSERVED");
    expect(
      aiSeed({ ...result, correlation_status: "AMBIGUOUS" }),
    ).toBeUndefined();
    expect(
      aiSeed({
        ...result,
        request_evidence: {
          ...result.request_evidence!,
          request_id: result.request_id,
        },
      })?.status,
    ).toBe("VERIFIED");
  });

  it("bounds time and translates exact IP, identity exclusion, source and snapshot into existing list queries", () => {
    const end = "2026-12-03T06:00:00.000Z";
    for (const [hours, expected] of [
      [1, "2026-12-03T05:00:00.000Z"],
      [24, "2026-12-02T06:00:00.000Z"],
      [168, "2026-11-26T06:00:00.000Z"],
    ] as const) {
      const route = activityFilters(
        seed,
        record,
        "alerts",
        "NGINX",
        hours,
        end,
      );
      route.set("snapshot", end);
      const query = pageQuery(normalizeFilters("alerts", route), end, 1);
      expect(query.get("same_ip")).toBe(ip);
      expect(query.get("from")).toBe(expected);
      expect(query.get("to")).toBe(end);
      expect(query.get("snapshot")).toBe(end);
      expect(query.get("omit")).toBe("SURICATA:226");
      expect(query.get("source")).toBe("NGINX");
      expect(query.get("offset")).toBe("25");
      expect(query.has("search")).toBe(false);
    }
    expect(activityFilters(seed, record, "logs", "", 24, end).has("omit")).toBe(
      false,
    );
    expect(activityIdentity(record)).not.toBe(
      activityIdentity({ ...record, source: "NGINX" }),
    );
    expect(activityIdentity(record)).not.toBe(
      activityIdentity({ ...record, kind: "logs" }),
    );
  });

  it("avoids requests and confirmed counts on initial server rendering and without an IP", () => {
    const api = async () => {
      throw new Error("A render must not fetch data");
    };
    const withIp = renderToStaticMarkup(
      <RelatedActivity
        api={api}
        seed={seed}
        record={record}
        navigation={noNavigation}
      />,
    );
    expect(withIp.match(/class="source-card source-/g)).toHaveLength(4);
    expect(withIp).toContain("Đang tra cứu lịch sử");
    expect(withIp).not.toContain(">0</strong>");
    const missing = renderToStaticMarkup(
      <RelatedActivity api={api} record={record} navigation={noNavigation} />,
    );
    expect(missing).toContain("Chưa đủ dữ liệu");
    expect(missing).not.toContain("Đang tra cứu");
  });

  it("uses flow context only when confirmed, with separate conflict and availability states", () => {
    const flow = renderToStaticMarkup(
      <LinkedEvidenceEmpty basis="FLOW_CONTEXT" attribution="NOT_APPLICABLE" />,
    );
    expect(flow).toContain("cấp giao dịch HTTP");
    expect(flow).toContain("Hoạt động liên quan");
    expect(
      linkedEvidenceState({
        basis: "FLOW_CONTEXT",
        hasHttp: true,
        hasEvidence: true,
      }),
    ).toBeUndefined();
    expect(
      linkedEvidenceState({ basis: "FLOW_CONTEXT", attribution: "CONFLICT" })
        ?.title,
    ).toBe("Bằng chứng mâu thuẫn");
    expect(linkedEvidenceState({ attribution: "UNAVAILABLE" })?.title).toBe(
      "Dữ liệu không khả dụng",
    );
    expect(linkedEvidenceState({ attribution: "UNVERIFIED" })?.title).toBe(
      "Chưa xác minh",
    );
    expect(linkedEvidenceState({})?.title).toBe("Chưa có bằng chứng liên kết");
  });
});
it("uses the AI alert's own observed request for investigation only", () => {
  const context: AiAlertContext = {
    request_id: "a".repeat(32), scope: "INVESTIGATION_ONLY", prevention_eligible: false,
    basis: "NGINX_MAIN_REQUEST", attribution: "OBSERVED", client_ip: "192.0.2.22",
    http_method: "GET", uri_path: "/api/classes", score: 0.99,
    threshold: 0.9492753148078918, operator: ">", model_id: "v4-hgb-uri100-utf8", leg: "DIRECT",
  };
  const view = aiAlertContext("AI", context);
  expect(aiAlertEndpoint(view)).toBe("GET /api/classes");
  expect(view?.score).toBe(0.99);
  expect(view?.threshold).toBe(context.threshold);
  expect(aiAlertSeed(view)).toMatchObject({ ip: "192.0.2.22", status: "OBSERVED" });
  expect(aiAlertSeed(aiAlertContext("NGINX", context))).toBeUndefined();
  expect(aiAlertSeed({ ...context, client_ip: "127.0.0.1" })).toBeUndefined();
  expect(aiAlertSeed({ ...context, attribution: "UNAVAILABLE" })).toBeUndefined();
  const row = {
    id: 575, source: "AI", occurred_at: "2026-12-05T03:50:00Z", rule_name: "AI Advisory",
    severity: 3, src_ip: null, dest_ip: null, action: "ALERT", ai_context: context,
  };
  const connection = renderToStaticMarkup(<AlertConnection row={row} />);
  expect(connection).toContain("192.0.2.22");
  expect(connection).toBe("<code>192.0.2.22</code>");
  expect(renderToStaticMarkup(<AlertConnection row={{ ...row, ai_context: null }} />)).toBe("<code>—</code>");
});

it("renders only real IPs and keeps the full decimal AI receipt label", () => {
  expect(logConnectionIp("SURICATA", {})).toBeNull();
  expect(logConnectionIp("AI", { client_ip: "127.0.0.1" })).toBeNull();
  expect(logConnectionIp("STUDENT_AUDIT", { client_ip: "192.0.2.12" })).toBe("192.0.2.12");
  expect(logDetailLabel("f".repeat(32), "340282366920938463463374607431768211455"))
    .toBe("Chi tiết #340282366920938463463374607431768211455");
  expect(manualIPv4("44.43.42.17")).toBe("44.43.42.17");
  for (const ip of ["127.77.0.1", "172.31.1.1", "203.0.113.250", "::1"]) {
    expect(manualIPv4(ip)).toBeNull();
  }
});
