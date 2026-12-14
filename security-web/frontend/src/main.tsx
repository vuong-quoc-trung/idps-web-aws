import { Timestamp } from "./InvestigationDrawer";
import { vietnamInput } from "./presentation";
import { ThemeSwitch } from "./ThemeSwitch";
import { RealtimeClock } from "./RealtimeClock";
import { followAlerts, type StreamState } from "./alertStream";
import { FirewallSync, type SyncReport } from "./FirewallSync";
import { sourceIpLabel } from "./sourceIp";
import {
  coverageLabels,
  freshness,
  triageLabels,
  ruleDeployment,
  type Verification,
} from "./operations";
import { applicationEvidence } from "./applicationEvidence";
import {
  Component,
  StrictMode,
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import { createRoot } from "react-dom/client";
import "./style.css";
import { AlertDetail } from "./AlertDetail";
import { ActivityCenter } from "./ActivityCenter";
import { AuditDetail } from "./ApplicationAudit";
import { AiDetail } from "./Ai";
import type { DetailTarget } from "./relatedActivity";
import type { RelatedNavigation, RelatedView } from "./RelatedActivity";
import { autoBlockWindow, navigation, readView, type View } from "./activity";
import { RuntimeStatus } from "./RuntimeStatus";
import { BlockEvidence, type BlockContext } from "./BlockEvidence";
import { SourceLabel } from "./SourceLabel";
import { Icon } from "./Icon";
import { EmptyState } from "./UiState";
import { AlertTrend, type TrendPoint } from "./AlertTrend";
import { createAlertTracker, type AlertUpdates } from "./alertUpdates";

const securityLogo = new URL("./assets/logo-security.png", import.meta.url)
  .href;
const dedicatedPeer = "10.254.63.2";

type User = { username: string; role: "admin" | "viewer" };
type Alert = {
  triage_status?: string;
  id: number;
  occurred_at: string;
  source: string;
  src_ip: string | null;
  client_ip?: string | null;
  network_src_ip?: string | null;
  client_ip_verified?: boolean | null;
  suricata_post_proxy?: boolean | null;
  dest_ip: string | null;
  rule_name: string;
  severity: number;
  action: string;
  evidence: string;
};
type IpSummary = {
  ip_kind?: string;
  ip: string;
  count: number;
  severity: number;
  last_seen: string;
};
type Stats = {
  alert_updates?: AlertUpdates;
  range: string;
  from: string;
  to: string;
  unknown_destinations: number;
  unique_sources: number;
  sources: { name: string; count: number }[];
  observation_counts?: Record<string, number>;
  severities: { severity: number; count: number }[];
  source_ips: IpSummary[];
  destination_ips: IpSummary[];
  recent: Alert[];
  jobs: { status: string; count: number }[];
  total_alerts: number;
  critical_alerts: number;
  blocked_attacks: number;
  trend: TrendPoint[];
  types: { name: string; count: number }[];
  system: {
    hostname?: string | null;
    interface?: string | null;
    sampled_at?: string;
    interface_tx_bytes?: number | null;
    rx_bytes_per_second?: number | null;
    tx_bytes_per_second?: number | null;
    network_error?: string | null;
    disk_path?: string;
    disk?: { total_bytes: number; available_bytes: number } | null;
    disk_error?: string | null;
    load_average_1m: number | null;
    cpu_percent?: number | null;
    memory_percent: number | null;
    interface_rx_bytes: number | null;
    established_tcp_connections: number | null;
  };
};
type Blocked = {
  database:
    | (BlockContext & {
        ip: string;
        reason: string;
        blocked_at: string;
        expires_at?: string | null;
      })[]
    | null;
  kernel: string[] | null;
  pending_jobs?: number;
  checked_at?: string;
  sync?: SyncReport;
  error: string | null;
};
function LeaseCountdown({ expiresAt, onExpire }: {
  expiresAt: string;
  onExpire: () => void;
}) {
  const deadline = Date.parse(expiresAt);
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    if (!Number.isFinite(deadline)) return;
    const update = () => {
      const current = Date.now();
      setNow(current);
      if (current >= deadline) {
        clearInterval(timer);
        onExpire();
      }
    };
    const timer = setInterval(update, 1000);
    update();
    return () => clearInterval(timer);
  }, [deadline, onExpire]);
  if (!Number.isFinite(deadline)) return null;
  const remaining = Math.max(0, Math.ceil((deadline - now) / 1000));
  return <small>{remaining ? `Còn ${remaining} giây` : "Đang đối chiếu hết hạn"}</small>;
}
function auditSource(source: string) {
  return (
    (
      {
        AUTO: "Hệ thống tự động",
        AUTO_PUBLIC: "Chính sách tự động",
        AUTO_POLICY: "Chính sách tự động",
        RESTORE: "Hệ thống khôi phục",
        UI: "Quản trị viên",
        API: "Quản trị viên qua API",
        MANUAL: "Thủ công",
      } as Record<string, string>
    )[source] ?? source
  );
}
type Audit = BlockContext & {
  source: string;
  completed_at: string | null;
  event_id: number | null;
  id: number;
  ip: string;
  action: string;
  actor: string;
  reason: string;
  status: string;
  details: string | null;
  created_at: string;
};
type Rule = {
  registry?: { declared?: boolean; engine_validation?: string; pipeline_validation?: string; applicable?: string; system_coverage?: string; scope_limit?: string };
  verification?: Verification;
  sid: number | null;
  code: string;
  source: string;
  action_mode: string;
  threshold?: number;
  window_seconds?: number;
  name: string;
  severity: number;
  auto_block_eligible: boolean;
};
type UnitStatus = { active: string; load: string; sub: string };
type Health = {
  checked_at?: string;
  dataset_collection?: boolean;
  operations?: {
    sampled_at?: string;
    profile?: string;
    receiver?: UnitStatus;
    suricata?: UnitStatus;
    services?: Record<string, UnitStatus>;
    hybrid_last_success_at?: string | null;
  };
  healthy: boolean;
  monitoring_ready?: boolean;
  enforcement_mode?: string;
  auto_block_enabled?: boolean;
  prevention_state?: "DISABLED" | "UNAVAILABLE" | "READY" | "BLOCKED";
  database: boolean;
  firewall: boolean;
  kernel_blocked_count?: number | null;
  firewall_status?: string;
  sync?: SyncReport;
  watchers: Record<
    string,
    {
      state: string;
      last_success_at: string | null;
      last_data_at: string | null;
      pending_bytes: number | null;
      error: string | null;
    }
  >;
  collection: Record<
    string,
    {
      last_ingested_at?: string | null;
      last_ingested_event_at?: string | null;
      last_alert_at: string | null;
      error_count: number;
      last_error: { at: string; reason: string } | null;
    }
  > | null;
  ingestion_errors: number | null;
};
class Boundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? (
      <main>
        <h1>Không thể hiển thị dashboard</h1>
        <button onClick={() => location.reload()}>Tải lại trang</button>
      </main>
    ) : (
      this.props.children
    );
  }
}
function firewallMessage(code?: string | null, publicManual = false) {
  if (
    code === "Target outside ENFORCE_ALLOWED_SUBNETS" ||
    code === "IP ngoài phạm vi chặn thủ công AWS"
  )
    return publicManual
      ? "Địa chỉ nằm ngoài phạm vi chặn IPv4 được cấu hình."
      : "IP nằm ngoài phạm vi chặn đã được phép.";
  if (code === "FIREWALL_SCOPE_UNVERIFIED")
    return "Bảng đã khởi tạo, chưa xác minh cấu hình";
  if (code === "FIREWALL_SCOPE_MISMATCH")
    return "Bảng đã khởi tạo, cấu hình khác phạm vi đã duyệt";
  if (code === "ACTUATOR_OFFLINE") return "Dịch vụ chặn IP chưa kết nối";
  if (code === "FIREWALL_UNINITIALIZED") return "Chưa khởi tạo bảng chặn";
  return code;
}

function preventionMessage(state: Health["prevention_state"]) {
  if (state === "DISABLED") return "Đang tắt";
  if (state === "BLOCKED") return "Tạm khóa";
  if (state === "READY") return "Đã kích hoạt";
  return "Chưa sẵn sàng";
}

function serviceLabel(status?: UnitStatus) {
  if (!status || status.active === "unknown") return "Chưa xác minh";
  if (status.load === "not-found") return "Chưa cài đặt";
  if (status.active === "active" && status.sub === "running")
    return "Đang chạy";
  if (status.active === "failed") return "Lỗi";
  if (status.active === "inactive") return "Đã dừng";
  return `${status.active} / ${status.sub}`;
}

function App() {
  // Session token is memory-only: never localStorage or an automatically sent cookie.
  const [session, setSession] = useState<{ token: string; user: User } | null>(
    null,
  );
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loginBusy, setLoginBusy] = useState(false);
  const [route, setRoute] = useState(() => readView(window.location.hash));
  const [overviewAlert, setOverviewAlert] = useState<number | null>(null);
  const [detailTrail, setDetailTrail] = useState<{
    root: string;
    entries: { target: DetailTarget; returnTab: number; returnHistory?: RelatedView }[];
    initialTab: number;
    initialHistory?: RelatedView;
  } | null>(null);
  useEffect(() => {
    if (!session) setDetailTrail(null);
  }, [session]);
  const tab = route.view;
  function navigate(view: View, filters = new URLSearchParams()) {
    const hash = "#/" + view + (filters.size ? "?" + filters : "");
    if (window.location.hash !== hash) history.pushState(null, "", hash);
    setDetailTrail(null);
    setOverviewAlert(null);
    setRoute({ view, filters });
  }
  const setTab = (view: View) => navigate(view);
  useEffect(() => {
    const sync = () => {
      setDetailTrail(null);
      setOverviewAlert(null);
      setRoute(readView(window.location.hash));
    };
    window.addEventListener("popstate", sync);
    window.addEventListener("hashchange", sync);
    return () => {
      window.removeEventListener("popstate", sync);
      window.removeEventListener("hashchange", sync);
    };
  }, []);
  const recordInRoute = route.filters.get("record");
  const numericRecord = recordInRoute && /^[1-9]\d{0,18}$/.test(recordInRoute);
  const rootDetail: DetailTarget | null =
    (tab === "alerts" || tab === "logs") &&
    recordInRoute &&
    (numericRecord || (tab === "logs" && /^[0-9a-f]{32}$/.test(recordInRoute)))
      ? { kind: tab, ref: recordInRoute }
      : overviewAlert === null
        ? null
        : { kind: "alerts", ref: String(overviewAlert) };
  const rootKey = rootDetail
    ? `${tab}/${rootDetail.kind}/${rootDetail.ref}`
    : "";
  const trail = detailTrail?.root === rootKey ? detailTrail : null;
  const detail = trail?.entries.at(-1)?.target ?? rootDetail;
  const selectedAlert = detail?.kind === "alerts" ? detail.ref : null;
  function closeInvestigation() {
    setDetailTrail(null);
    setOverviewAlert(null);
    if (recordInRoute && (tab === "alerts" || tab === "logs")) {
      const params = new URLSearchParams(route.filters);
      params.delete("record");
      navigate(tab, params);
    }
  }
  function openDetail(target: DetailTarget, returnTab = 2, history?: RelatedView) {
    if (!rootKey || (detail?.kind === target.kind && detail.ref === target.ref))
      return;
    setDetailTrail({
      root: rootKey,
      entries: [...(trail?.entries ?? []), { target, returnTab, returnHistory: history }],
      initialTab: history ? 2 : 0,
      initialHistory: history ? { ...history, page: 0 } : undefined,
    });
  }
  const relatedNavigation: RelatedNavigation = {
    initialTab: trail?.initialTab,
    initialHistory: trail?.initialHistory,
    onOpen: (target, history) => openDetail(target, 2, history),
    onViewAll: navigate,
    onBack: trail?.entries.length
      ? () => {
          const last = trail.entries.at(-1)!;
          setDetailTrail({
            ...trail,
            entries: trail.entries.slice(0, -1),
            initialTab: last.returnTab,
            initialHistory: last.returnHistory,
          });
        }
      : undefined,
  };
  const setSelectedAlert = (id: number | null) => {
    if (id === null) {
      closeInvestigation();
      return;
    }
    setDetailTrail(null);
    if (tab !== "alerts") {
      setOverviewAlert(id);
      return;
    }
    const filters = new URLSearchParams(route.filters);
    filters.set("record", String(id));
    navigate(tab, filters);
  };
  const [range, setRange] = useState("24h");
  const [stats, setStats] = useState<Stats | null>(null);
  const [blocked, setBlocked] = useState<Blocked | null>(null);
  const auditEvent = tab === "audit" ? route.filters.get("event_id") : null;
  const autoWindow = tab === "audit" && route.filters.has("from") && route.filters.has("to");
  const auditQuery = tab === "audit" ? route.filters.toString() : "";
  const [audit, setAudit] = useState<Audit[]>([]);
  const [activityRefresh, setActivityRefresh] = useState(0);
  const [rules, setRules] = useState<Rule[]>([]);
  const [ruleSearch, setRuleSearch] = useState("");
  const [ruleSeverity, setRuleSeverity] = useState("");
  const [menuOpen, setMenuOpen] = useState(false);
  const [ruleSource, setRuleSource] = useState("SURICATA");
  const [health, setHealth] = useState<Health | null>(null);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [pendingActionId, setPendingActionId] = useState<number | null>(null);
  const [streamState, setStreamState] = useState<StreamState>("connecting");
  const [ip, setIp] = useState("");
  const [reason, setReason] = useState("");
  const [ttl, setTtl] = useState("60");
  const tracker = useRef(createAlertTracker());
  const [alertFeedback, setAlertFeedback] = useState<AlertUpdates | null>(null);
  const feedbackCooldown = useRef(0);
  const [effectsEnabled, setEffectsEnabled] = useState(true);
  useEffect(() => {
    if (!alertFeedback) return;
    const timer = setTimeout(() => setAlertFeedback(null), 6000);
    return () => clearTimeout(timer);
  }, [alertFeedback]);
  const refreshing = useRef(false);
  const requestKey = `${session?.token ?? ""}:${range}:${auditQuery}`;
  const latestKey = useRef(requestKey);
  latestKey.current = requestKey;
  const api = useCallback(
    async (path: string, options: RequestInit = {}) => {
      const response = await fetch(path, {
        ...options,
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${session?.token ?? ""}`,
          ...options.headers,
        },
      });
      if (response.status === 401) {
        setSession(null);
        throw new Error("Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.");
      }
      if (
        !response.ok &&
        !(path === "/api/status" && response.status === 503)
      ) {
        const body = await response.json().catch(() => null);
        throw new Error(
          body?.message ?? `Yêu cầu thất bại (${response.status})`,
        );
      }
      return response.status === 204 ? null : response.json();
    },
    [session],
  );
  const refreshAlerts = useCallback(
    async (liveIds: Set<number>) => {
      if (!session) return;

      try {
        const result: Stats = await api(
          `/api/stats?range=${range}${tracker.current.cursor() === null ? "" : `&after_alert_id=${tracker.current.cursor()}`}`,
        );
        if (latestKey.current !== requestKey) return;
        setStats(result);
        const updates = result.alert_updates;
        tracker.current.accept(updates);
        const items = (updates?.items ?? []).filter((item) =>
          liveIds.has(item.id),
        );
        const incoming = liveIds.size
          ? {
              watermark: updates?.watermark ?? 0,
              count: liveIds.size,
              severity: items.length
                ? Math.min(...items.map((item) => item.severity))
                : null,
              items,
            }
          : null;
        if (incoming && effectsEnabled) {
          if (Date.now() >= feedbackCooldown.current) {
            setAlertFeedback(incoming);
            feedbackCooldown.current = Date.now() + 6000;
          } else {
            setAlertFeedback((previous) =>
              previous
                ? {
                    ...incoming,
                    count: previous.count + incoming.count,
                    severity: Math.min(
                      previous.severity ?? 5,
                      incoming.severity ?? 5,
                    ),
                    items: [...previous.items, ...incoming.items].slice(-200),
                  }
                : incoming,
            );
          }
        }
        setError("");
      } catch (e) {
        setError((e as Error).message);
      }
    },
    [session, range, api, requestKey, effectsEnabled],
  );
  const loadAlerts = useRef(refreshAlerts);
  loadAlerts.current = refreshAlerts;
  const queued = useRef(false);
  const liveQueue = useRef(new Set<number>());
  const scheduleAlerts = useCallback(async (liveId?: number) => {
    if (liveId !== undefined) liveQueue.current.add(liveId);
    queued.current = true;
    if (refreshing.current) return;
    refreshing.current = true;
    try {
      while (queued.current) {
        queued.current = false;
        const ids = liveQueue.current;
        liveQueue.current = new Set();
        await loadAlerts.current(ids);
        setActivityRefresh((value) => value + 1);
      }
    } finally {
      refreshing.current = false;
    }
  }, []);
  const blockedApi = useRef(api);
  blockedApi.current = api;
  const preventionRefreshRunning = useRef(false);
  const preventionRefreshQueued = useRef(false);
  const refreshPrevention = useCallback(async () => {
    preventionRefreshQueued.current = true;
    if (preventionRefreshRunning.current) return;
    preventionRefreshRunning.current = true;
    try {
      while (preventionRefreshQueued.current) {
        preventionRefreshQueued.current = false;
        const fetchBlocked = blockedApi.current;
        try {
          const result: Blocked = await fetchBlocked("/api/blocked-ips");
          if (blockedApi.current === fetchBlocked) setBlocked(result);
        } catch (e) {
          if (blockedApi.current === fetchBlocked) setError((e as Error).message);
        }
      }
    } finally {
      preventionRefreshRunning.current = false;
    }
  }, []);
  const auditSerial = useRef(0);
  const healthSerial = useRef(0);
  const refreshAudit = useCallback(async () => {
    if (!session) return;
    const serial = ++auditSerial.current;
    try {
      const rows = await api(`/api/audit${auditQuery ? "?" + auditQuery : ""}`);
      if (serial === auditSerial.current && latestKey.current === requestKey) setAudit(rows);
    } catch (e) {
      if (serial === auditSerial.current) setError((e as Error).message);
    }
  }, [session, api, auditQuery, requestKey]);
  const refreshHealth = useCallback(async () => {
    if (!session) return;
    const serial = ++healthSerial.current;
    try {
      const current = await api("/api/status");
      if (serial === healthSerial.current && latestKey.current === requestKey) setHealth(current);
    } catch (e) {
      if (serial === healthSerial.current) setError((e as Error).message);
    }
  }, [session, api, requestKey]);
  const refreshOther = useCallback(async () => {
    if (!session) return;
    try {
      const [registry] = await Promise.all([
        api("/api/rules"), refreshPrevention(), refreshAudit(), refreshHealth(),
      ]);
      if (latestKey.current === requestKey) setRules(registry);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [session, api, requestKey, refreshPrevention, refreshAudit, refreshHealth]);
  const refresh = useCallback(async () => {
    await Promise.all([scheduleAlerts(), refreshOther()]);
  }, [scheduleAlerts, refreshOther]);
  useEffect(() => {
    void scheduleAlerts();
  }, [refreshAlerts, scheduleAlerts]);
  // Keep a single stream per session. Read the latest panel and filters at
  // flush time, including after a reconnect, without remounting the drawer.
  const live = useRef({ tab, refreshAudit, refreshHealth });
  live.current = { tab, refreshAudit, refreshHealth };
  useEffect(() => {
    if (!session) return;
    const ctl = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    let logs = false, alerts = false, prevention = false, reset = false;
    function flush() {
      clearTimeout(timer);
      timer = undefined;
      const panel = live.current;
      if (reset || prevention) {
        void refreshPrevention();
        if (panel.tab === "audit") void panel.refreshAudit();
      }
      if (reset || prevention || (panel.tab === "status" && (logs || alerts))) {
        void panel.refreshHealth();
      }
      if (reset || alerts || (panel.tab === "overview" && (prevention || logs))) {
        void scheduleAlerts();
      } else if (logs && panel.tab === "logs") {
        setActivityRefresh(v => v + 1);
      }
      logs = alerts = prevention = reset = false;
    }
    function queue() {
      timer ??= setTimeout(flush, 320);
    }
    void followAlerts(
      session.token,
      ctl.signal,
      (id) => {
        if (id === null) { reset = true; flush(); return; }
        liveQueue.current.add(id);
        alerts = true;
        queue();
      },
      () => { if (!ctl.signal.aborted) setSession(null); },
      setStreamState,
      () => { prevention = true; queue(); },
      () => { logs = true; queue(); },
    );
    const reconcile = setInterval(() => { reset = true; flush(); }, 30000);
    return () => {
      clearInterval(reconcile);
      clearTimeout(timer);
      ctl.abort();
      liveQueue.current.clear();
    };
  }, [session, scheduleAlerts, refreshPrevention]);
  useEffect(() => {
    if (!session) return;
    if (tab === "audit") void refreshAudit();
    if (tab === "overview") void scheduleAlerts();
    if (tab === "status") void refreshHealth();
    // Service failures and quiet periods can occur without a database commit.
    const timer = setInterval(() => {
      if (document.hidden) return;
      if (tab === "status") void refreshHealth();
      if (streamState !== "connected") {
        if (tab === "audit") void refreshAudit();
        if (tab === "overview" || tab === "alerts") void scheduleAlerts();
        if (tab === "logs") setActivityRefresh(v => v + 1);
      }
    }, 2000);
    return () => clearInterval(timer);
  }, [session, tab, streamState, refreshAudit, refreshHealth, scheduleAlerts]);
  useEffect(() => {
    void refreshOther();
    const timer = setInterval(() => void refreshOther(), 60000);
    return () => clearInterval(timer);
  }, [refreshOther]);
  const preventionActive = !!(blocked?.database?.length || blocked?.kernel?.length || blocked?.pending_jobs);
  useEffect(() => {
    if (!session || tab !== "blocked") return;
    void refreshPrevention();
  }, [session, tab, refreshPrevention]);
  useEffect(() => {
    if (!session || tab !== "blocked" || (!preventionActive && streamState === "connected")) return;
    const timer = setInterval(() => void refreshPrevention(), 2000);
    return () => clearInterval(timer);
  }, [session, tab, preventionActive, streamState, refreshPrevention]);
  useEffect(() => {
    if (!session || pendingActionId === null) return;
    const controller = new AbortController();
    const signal = controller.signal;
    let timer: ReturnType<typeof setTimeout>;
    const stop = setTimeout(() => {
      controller.abort();
      setPendingActionId(null);
      setNotice(
        `Chưa nhận được kết quả cuối của yêu cầu #${pendingActionId}. Xem Nhật ký thao tác.`,
      );
    }, 20000);
    async function checkAction() {
      let record: Audit | undefined;
      try {
        const rows: Audit[] = await api("/api/audit", { signal });
        record = rows.find((row) => row.id === pendingActionId);
      } catch {
        // Keep the queue state until a terminal result is observed or polling times out.
      }
      if (signal.aborted) return;
      if (record?.status === "SUCCESS" || record?.status === "ERROR") {
        clearTimeout(stop);
        setPendingActionId(null);
        if (record.status === "SUCCESS") {
          setNotice(
            `Yêu cầu #${pendingActionId} đã hoàn tất. Xem trạng thái đối chiếu DB và kernel để kiểm tra hiệu lực hiện tại.`,
          );
        } else {
          setNotice("");
          setError(
            `Yêu cầu #${pendingActionId} thất bại. ${firewallMessage(record.details) ?? "Xem Nhật ký thao tác."}`,
          );
        }
        void refreshOther();
      } else {
        timer = setTimeout(() => void checkAction(), 1000);
      }
    }
    void checkAction();
    return () => {
      clearTimeout(stop);
      clearTimeout(timer);
      controller.abort();
    };
  }, [api, pendingActionId, refreshOther, session]);
  async function login(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setLoginBusy(true);
    setError("");
    const data = new FormData(e.currentTarget);
    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username: data.get("username"),
          password: data.get("password"),
        }),
      });
      if (!res.ok)
        throw new Error(
          res.status === 429
            ? "Đăng nhập quá nhiều lần. Thử lại sau một phút."
            : "Tên đăng nhập hoặc mật khẩu không đúng.",
        );
      const responseData = await res.json();
      tracker.current.reset();
      setAlertFeedback(null);
      feedbackCooldown.current = 0;
      setSession(responseData);
      setNotice("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoginBusy(false);
    }
  }
  async function logout() {
    try {
      await api("/api/auth/logout", { method: "POST" });
    } catch (e) {
      setError(
        `Đã xóa phiên trên trình duyệt, nhưng chưa xác nhận thu hồi trên server: ${(e as Error).message}`,
      );
    } finally {
      tracker.current.reset();
      setAlertFeedback(null);
      setSession(null);
      setStats(null);
      setBlocked(null);
      setAudit([]);
      setPendingActionId(null);
      setHealth(null);
      setStreamState("connecting");
    }
  }
  async function action(address: string, unblock = false) {
    const minimumTtl = scopedAws ? 60 : 1;
    if (!unblock && dedicatedIngress && address !== dedicatedPeer) {
      setError(`Ingress riêng chỉ cho phép chặn ${dedicatedPeer}.`);
      return;
    }
    if (
      !unblock &&
      (!Number.isInteger(Number(ttl)) ||
        Number(ttl) < minimumTtl ||
        Number(ttl) > (scopedAws ? 86400 : 300))
    ) {
      setError(
        `Thời hạn chặn phải từ ${minimumTtl} đến ${scopedAws ? 86400 : 300} giây.`,
      );
      return;
    }
    if (unblock && !window.confirm(`Bỏ chặn ${address}?`)) return;
    if (
      !unblock &&
      publicManual &&
      address !== dedicatedPeer &&
      !window.confirm(
        `Chặn ${address} truy cập cả hai website AWS trong ${ttl} giây?`,
      )
    )
      return;
    setBusy(true);
    setNotice("");
    setError("");
    try {
      const result = await api(
        unblock
          ? `/api/blocked-ips/${encodeURIComponent(address)}`
          : "/api/blocked-ips",
        {
          method: unblock ? "DELETE" : "POST",
          ...(!unblock
            ? {
                body: JSON.stringify({
                  ip: address,
                  reason,
                  ttl_seconds: Number(ttl),
                }),
              }
            : {}),
        },
      );
      setNotice(`Yêu cầu #${result.id} đang chờ xác nhận từ firewall.`);
      setPendingActionId(result.id);
      if (!unblock) {
        setIp("");
        setReason("");
      }
      await refresh();
    } catch (e) {
      const message = (e as Error).message;
      setError(firewallMessage(message, publicManual) ?? message);
    } finally {
      setBusy(false);
    }
  }
  if (!session)
    return (
      <main className="login">
        <div className="login-theme">
          <ThemeSwitch />
        </div>
        <form onSubmit={login}>
          <div className="login-emblem">
            <img src={securityLogo} alt="WebSentinel" width="64" height="64" />
          </div>
          <h1>Đăng nhập giám sát</h1>
          <label>
            Tên đăng nhập
            <input
              name="username"
              autoComplete="username"
              required
              autoFocus
              maxLength={128}
            />
          </label>
          <label>
            Mật khẩu
            <input
              name="password"
              type="password"
              autoComplete="current-password"
              required
              maxLength={1024}
            />
          </label>
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
          <button className="primary" disabled={loginBusy}>
            {loginBusy ? "Đang xác thực…" : "Đăng nhập"}
            <Icon name="arrow" />
          </button>
        </form>
      </main>
    );
  const feedbackClass = (id: number) => {
    const item = alertFeedback?.items.find((a) => a.id === id);
    return effectsEnabled && item
      ? `new-alert new-alert-s${item.severity}`
      : "";
  };
  const admin = session.user.role === "admin";
  const monitoringReady = health?.monitoring_ready ?? health?.healthy;
  const preventionReady = health?.prevention_state === "READY";
  const cloud = health?.operations?.profile === "aws-staging";
  const dedicatedIngress =
    (health?.sync?.scope ?? blocked?.sync?.scope) === "aws-private-ingress";
  const publicManual =
    (health?.sync?.scope ?? blocked?.sync?.scope) === "aws-manual-web-ingress";
  const scopedAws = cloud || dedicatedIngress || publicManual;
  const hybridSample = health?.operations?.hybrid_last_success_at;
  const hybridAge =
    Date.parse(health?.checked_at ?? "") - Date.parse(hybridSample ?? "");
  const hybridCurrent = hybridAge >= 0 && hybridAge < 15_000;
  const openManualFromEvidence =
    admin && preventionReady && (dedicatedIngress || publicManual)
      ? (source: string | null, reason: string) => {
          setSelectedAlert(null);
          setError("");
          setIp(source ?? "");
          setReason(reason);
          setTab("blocked");
        }
      : undefined;
  const tabs = navigation;
  const fmt = (v: number | null | undefined, suffix = "") =>
    v == null ? "Chưa có dữ liệu" : `${v.toLocaleString("vi-VN")}${suffix}`;
  return (
    <div className="shell">
      <a className="skip-link" href="#dashboard-content">
        Đi tới nội dung chính
      </a>
      <aside>
        <a
          className="brand"
          href="#"
          onClick={(e) => {
            e.preventDefault();
            setTab("overview");
          }}
        >
          <span className="brand-mark">
            <img src={securityLogo} alt="" width="46" height="46" />
          </span>
          <span className="brand-wordmark">
            WebSentinel<small>Security Operations</small>
          </span>
        </a>
        <button
          className="mobile-menu"
          aria-expanded={menuOpen}
          aria-controls="dashboard-navigation"
          onClick={() => setMenuOpen(!menuOpen)}
        >
          <Icon name="overview" /> Điều hướng
        </button>
        <nav
          id="dashboard-navigation"
          className={menuOpen ? "menu-open" : ""}
          aria-label="Điều hướng"
        >
          {tabs.map(([id, label, icon]) => (
            <button
              key={id}
              aria-current={tab === id ? "page" : undefined}
              onClick={() => {
                setTab(id);
                setMenuOpen(false);
              }}
            >
              <Icon name={icon} />
              <span>{label}</span>
            </button>
          ))}
        </nav>
        <div className="account">
          <div className="account-profile">
            <span className="avatar" aria-hidden="true">
              {session.user.username.slice(0, 1).toUpperCase()}
            </span>
            <div>
              <strong>{session.user.username}</strong>
              <p>{admin ? "Quản trị viên" : "Chỉ xem"}</p>
            </div>
          </div>
          <button onClick={() => void logout()}>
            <Icon name="logout" />
            Đăng xuất
          </button>
        </div>
      </aside>
      <main id="dashboard-content" tabIndex={-1}>
        <div className="command-bar">
          <RuntimeStatus health={health} syncSnapshot={blocked} stream={streamState} />
          <div className="command-user">
            <ThemeSwitch />
            <span title={admin ? "Quản trị viên" : "Chỉ xem"}>
              {session.user.username} · {admin ? "Quản trị viên" : "Chỉ xem"}
            </span>
          </div>
        </div>
        <header>
          <div>
            <h1>
              <span className="heading-icon">
                <Icon name={tabs.find(([id]) => id === tab)?.[2] ?? tab} />
              </span>
              {tabs.find(([id]) => id === tab)?.[1]}
            </h1>
          </div>
          <div className="header-actions">
            <label className="effects-toggle">
              <input
                type="checkbox"
                checked={effectsEnabled}
                onChange={(e) => {
                  setEffectsEnabled(e.target.checked);
                  setAlertFeedback(null);
                }}
              />
              Hiệu ứng cảnh báo mới
            </label>
            <span
              className={`badge status-badge ${streamState === "connected" && monitoringReady ? "good" : "warn"}`}
            >
              {streamState === "disconnected"
                ? "Mất kết nối / dữ liệu có thể cũ"
                : monitoringReady
                  ? "Giám sát sẵn sàng"
                  : "Cần kiểm tra giám sát"}
            </span>
            <div className="realtime-header">
              <RealtimeClock />
            </div>
            <button
              onClick={() => {
                setLoading(true);
                void refresh().finally(() => setLoading(false));
              }}
              disabled={loading}
            >
              <Icon name="refresh" className={loading ? "is-spinning" : ""} />
              {loading ? "Đang tải…" : "Làm mới"}
            </button>
          </div>
        </header>
        {alertFeedback && effectsEnabled && (
          <div
            className={`alert-toast new-alert-s${alertFeedback.severity ?? 3}`}
            role="status"
            aria-live="polite"
          >
            <strong>
              {alertFeedback.severity === 1
                ? "Phát hiện cảnh báo nghiêm trọng"
                : "Có cảnh báo mới"}
            </strong>
            <p>
              {alertFeedback.count} cảnh báo mới toàn hệ thống · Mức cao nhất: S
              {alertFeedback.severity ?? "—"}
            </p>
            <button onClick={() => setAlertFeedback(null)}>
              Đóng thông báo
            </button>
          </div>
        )}
        {error && (
          <p role="alert" className="error">
            {error}
          </p>
        )}
        {notice && (
          <p role="status" className="notice">
            {notice}
          </p>
        )}
        {(tab === "alerts" || tab === "logs") && (
          <ActivityCenter
            key={tab}
            kind={tab}
            params={route.filters}
            navigate={(params) => navigate(tab, params)}
            api={api}
            refresh={activityRefresh}
            watchers={health?.watchers}
          />
        )}
        {tab === "overview" && (
          <div className="overview-layout">
            <section className="panel overview-toolbar">
              <label>
                Khoảng thời gian
                <select
                  value={range}
                  onChange={(e) => {
                    setStats(null);
                    setRange(e.target.value);
                  }}
                >
                  <option value="1h">1 giờ gần nhất</option>
                  <option value="24h">24 giờ gần nhất</option>
                  <option value="7d">7 ngày gần nhất</option>
                <option value="30d">30 ngày gần nhất</option>
                </select>
              </label>
              <p className="muted">
                {stats && (
                  <small>
                    <Timestamp value={stats.from} /> →{" "}
                    <Timestamp value={stats.to} />{" "}
                  </small>
                )}
                {!stats && (
                  <small>
                    {loading ? "Đang tải dữ liệu…" : "Chưa tải được dữ liệu."}
                  </small>
                )}
              </p>
            </section>
            <section className="cards" aria-label="Thống kê">
              {[
                ["Tổng cảnh báo", stats?.total_alerts],
                ["Mức nghiêm trọng 1", stats?.critical_alerts],
                ["Sự kiện auto-block thành công", stats?.blocked_attacks],
                ["Nguồn IP (client / mạng)", stats?.unique_sources],
              ].map(([label, value], index) => (
                <article
                  className={`metric-card metric-${index} ${index === 1 && effectsEnabled && alertFeedback?.severity === 1 ? "new-alert new-alert-s1" : ""}`}
                  key={String(label)}
                >
                  <div className="metric-heading">
                    <p>{label}</p>
                    <span className="metric-icon">
                      <Icon
                        name={["status", "alerts", "blocked", "network"][index]}
                      />
                    </span>
                  </div>
                  <strong>{fmt(value as number | undefined)}</strong>
                  <button
                    className="metric-link"
                    onClick={() => {
                      if (index === 2) {
                        if (stats) {
                          setAudit([]);
                          navigate("audit", autoBlockWindow(stats));
                        }
                        return;
                      }
                      const params = new URLSearchParams();
                      if (index === 1) params.set("severity", "1");
                      if (stats?.from && stats.to) {
                        params.set("range", "custom");
                        params.set("from", vietnamInput(stats.from));
                        params.set("to", vietnamInput(stats.to));
                      }
                      navigate("alerts", params);
                    }}
                  >
                    {index === 2 ? "Xem nhật ký thao tác →" : "Xem cảnh báo →"}
                  </button>
                </article>
              ))}
            </section>
            <section className="panel overview-trend">
              <h2>
                <Icon name="status" />
                Diễn biến cảnh báo
              </h2>
              <p className="muted">
                Số cảnh báo đã lưu trong khoảng thời gian đã chọn
              </p>
              <AlertTrend points={stats?.trend} range={range} />
            </section>
            <section className="panel overview-recent">
              <h2>10 cảnh báo mới nhất trong khoảng đã chọn</h2>
              {stats?.recent.map((a) => (
                <details
                  className={`overview-alert ${feedbackClass(a.id)}`}
                  key={a.id}
                >
                  <summary>
                    <span className="recent-alert-title">{a.rule_name}</span>
                    <span className="recent-alert-meta">
                      <span>
                        #{a.id} · <Timestamp value={a.occurred_at} />
                      </span>
                      <SourceLabel source={a.source} />
                      <span
                        className={`badge ${a.severity === 1 ? "danger" : a.severity === 2 ? "warn" : ""}`}
                      >
                        {a.severity === 1
                          ? "Cao · S1"
                          : a.severity === 2
                            ? "Trung bình · S2"
                            : `Thấp · S${a.severity}`}
                      </span>
                    </span>
                  </summary>
                  <p>
                    Nguồn: {a.source} · IP: {sourceIpLabel(a)} →{" "}
                    {a.dest_ip ?? "Không có"} · Hành động: {a.action}
                  </p>
                  <button onClick={() => setSelectedAlert(a.id)}>
                    Mở chi tiết điều tra
                  </button>
                </details>
              ))}
              {stats?.recent.length === 0 && (
                <EmptyState title="Chưa có cảnh báo trong khoảng này." />
              )}
            </section>
            <section className="panel overview-types">
              <h2>
                <Icon name="overview" />
                Nhóm cảnh báo phổ biến
              </h2>
              {!stats?.types.length ? (
                <p>Chưa có cảnh báo.</p>
              ) : (
                stats.types.map((t) => (
                  <div className="type-row attack-row" key={t.name}>
                    <div className="type-main">
                      <span>{t.name}</span>
                      <div className="type-track" aria-hidden="true">
                        <div
                          style={{
                            width: `${(t.count / Math.max(1, ...stats.types.map((item) => item.count))) * 100}%`,
                          }}
                        />
                      </div>
                    </div>
                    <strong className="count-pill">{t.count}</strong>
                  </div>
                ))
              )}
            </section>
            <section className="panel overview-sources">
              <h2>Pipeline quan sát</h2>
              {["SURICATA", "NGINX", "STUDENT_AUDIT"].map((source) => {
                const w = health?.watchers[source];
                return (
                  <div className="source-summary" key={source}>
                    <strong className={`source-label source-${source}`}>
                      {source === "STUDENT_AUDIT" ? "Student Audit" : source}
                    </strong>
                    <span
                      className={`badge ${w?.state === "error" ? "danger" : ""}`}
                    >
                      {w?.state === "watching"
                        ? w.last_data_at
                          ? "Đọc được file"
                          : "Chưa có dữ liệu"
                        : w?.state === "NOT_STARTED"
                          ? "NGINX Edge chưa khởi động"
                          : w?.state === "error"
                            ? "Lỗi đọc log"
                            : "Chưa xác định"}
                    </span>
                    <small>
                      {stats ? fmt(stats.observation_counts?.[source]) : "—"}{" "}
                      quan sát
                    </small>
                    <small>
                      Dữ liệu gần nhất:{" "}
                      {w?.last_data_at ? (
                        <Timestamp value={w.last_data_at} />
                      ) : (
                        "Chưa ghi nhận"
                      )}
                    </small>
                  </div>
                );
              })}
              <section className="pipeline-advisory">
                <strong>AI tư vấn · tối đa ALERT</strong>
                <span>
                  Worker Hybrid ·{" "}
                  {hybridCurrent
                    ? "Có lần cập nhật gần đây"
                    : "Chưa xác minh hoạt động gần đây"}
                </span>
                <button
                  type="button"
                  onClick={() =>
                    navigate("logs", new URLSearchParams({ source: "AI" }))
                  }
                >
                  Xem nhật ký AI
                </button>
              </section>
              <button onClick={() => setTab("status")}>
                Xem trạng thái hệ thống
              </button>
            </section>
            <div className="overview-grid">
              {(
                [
                  ["IP nguồn nổi bật", stats?.source_ips],
                  ["Đích bị nhắm tới", stats?.destination_ips],
                ] as const
              ).map(([title, rows]) => (
                <section className="panel" key={title}>
                  <h2>{title}</h2>
                  <p className="muted">
                    Top 5 · mức độ cao nhất là số severity nhỏ nhất. IP mạng và
                    Client được thống kê riêng.
                  </p>
                  {rows?.map((row) => (
                    <div className="type-row" key={`${row.ip_kind}:${row.ip}`}>
                      <div>
                        <strong>
                          {row.ip}{" "}
                          {row.ip_kind === "network"
                            ? "(IP mạng / lịch sử)"
                            : row.ip_kind === "client"
                              ? "(Client)"
                              : ""}
                        </strong>
                        <small>
                          Severity {row.severity} · Gần nhất:{" "}
                          <Timestamp value={row.last_seen} />
                        </small>
                      </div>
                      <span className="count-pill">{row.count}</span>
                    </div>
                  ))}
                  {rows?.length === 0 && (
                    <p>Không có IP được ghi nhận trong khoảng này.</p>
                  )}
                  {title === "Đích bị nhắm tới" && (
                    <p className="muted">
                      {fmt(stats?.unknown_destinations)} cảnh báo không có IP
                      đích; không tính vào bảng này.
                    </p>
                  )}
                </section>
              ))}
              <section className="panel">
                <h2>Phân bố mức độ</h2>
                <p className="muted">
                  1 là mức ưu tiên cao nhất; số càng lớn, ưu tiên càng thấp theo
                  rule nguồn.
                </p>
                {[1, 2, 3, 4, 5].map((level) => (
                  <div className="type-row" key={level}>
                    <span className={`badge ${level === 1 ? "danger" : ""}`}>
                      Severity {level}
                    </span>
                    <strong>
                      {stats
                        ? (stats.severities.find((x) => x.severity === level)
                            ?.count ?? 0)
                        : "—"}
                    </strong>
                  </div>
                ))}
                {stats?.severities
                  .filter((x) => x.severity < 1 || x.severity > 5)
                  .map((x) => (
                    <p key={x.severity}>
                      Mức khác ({x.severity}): {x.count}
                    </p>
                  ))}
              </section>
              <section className="panel">
                <h2>Nguồn phát hiện</h2>
                {Array.from(
                  new Set([
                    "NGINX",
                    "SURICATA",
                    "STUDENT_AUDIT",
                    ...(stats?.sources.map((x) => x.name) ?? []),
                  ]),
                ).map((name) => (
                  <div className="type-row" key={name}>
                    <strong>
                      {name === "STUDENT_AUDIT" ? "Student Audit" : name}
                    </strong>
                    <span className="count-pill">
                      {stats
                        ? (stats.sources.find((x) => x.name === name)?.count ??
                          0)
                        : "—"}
                    </span>
                  </div>
                ))}
                <p className="muted">
                  Không có cảnh báo không đồng nghĩa nguồn đang ngừng hoạt động.
                </p>
              </section>
            </div>
            <section className="panel">
              <h2>Tác vụ chặn</h2>
              <p className="muted">
                Trạng thái hiện tại của yêu cầu BLOCK được tạo trong khoảng đã
                chọn, gồm tự động và thủ công.
              </p>
              <div className="overview-jobs">
                {[
                  ["PENDING", "Đang chờ"],
                  ["SUCCESS", "Thành công"],
                  ["ERROR", "Thất bại"],
                ].map(([status, label]) => (
                  <button
                    key={status}
                    onClick={() => {
                      setAudit([]);
                      setTab("audit");
                    }}
                  >
                    <span>{label}</span>
                    <strong>
                      {stats
                        ? (stats.jobs.find((x) => x.status === status)?.count ??
                          0)
                        : "—"}
                    </strong>
                    <small>Xem audit gần nhất →</small>
                  </button>
                ))}
              </div>
            </section>
          </div>
        )}
        {tab === "blocked" && (
          <>
            <section className="panel">
              <h2>
                <Icon name="blocked" />
                Trạng thái Prevention
              </h2>
              <RuntimeStatus health={health} syncSnapshot={blocked} />
              <div className="blocked-kpis">
                <span>
                  <strong>{blocked?.kernel?.length ?? "—"}</strong> IP trong
                  kernel
                </span>
                <span>
                  <strong>
                    {blocked?.pending_jobs ?? "—"}
                  </strong>{" "}
                  tác vụ chờ
                </span>
              </div>
              {blocked?.error && health?.prevention_state !== "DISABLED" && (
                <p role="status">{firewallMessage(blocked.error)}</p>
              )}
            </section>
            <section className="panel prevention-form">
              <h2>Chặn thủ công</h2>
              {(!admin || !preventionReady) && (
                <p className="muted">
                  {!admin
                    ? "Chức năng dành cho quản trị viên."
                    : "Chưa sẵn sàng tiếp nhận yêu cầu."}
                </p>
              )}
              {admin &&
                preventionReady &&
                (!scopedAws || dedicatedIngress || publicManual) && (
                  <form
                    className="filters manual-form"
                    onSubmit={(e) => {
                      e.preventDefault();
                      void action(dedicatedIngress ? dedicatedPeer : ip);
                    }}
                  >
                    <label>
                      IP cần chặn
                      <input
                        value={dedicatedIngress ? dedicatedPeer : ip}
                        onChange={(e) => setIp(e.target.value)}
                        readOnly={dedicatedIngress}
                        placeholder="Địa chỉ IPv4"
                        required
                      />
                    </label>
                    <label>
                      Lý do
                      <input
                        value={reason}
                        onChange={(e) => setReason(e.target.value)}
                        maxLength={500}
                        required
                      />
                    </label>
                    <label>
                      {scopedAws
                        ? "Thời hạn (60–86.400 giây)"
                        : "Thời hạn (giây)"}
                      <input
                        type="number"
                        min={scopedAws ? 60 : 1}
                        max={scopedAws ? 86400 : 300}
                        step={1}
                        value={ttl}
                        onChange={(e) => setTtl(e.target.value)}
                        required
                      />
                    </label>
                    <div
                      className="ttl-options"
                      role="group"
                      aria-label="Chọn nhanh thời hạn"
                    >
                      {[
                        ["60", "1 phút"],
                        ["300", "5 phút"],
                        ["900", "15 phút"],
                        ["3600", "1 giờ"],
                        ["86400", "24 giờ"],
                      ]
                        .filter(
                          ([seconds]) => scopedAws || Number(seconds) <= 300,
                        )
                        .map(([seconds, label]) => (
                          <button
                            key={seconds}
                            type="button"
                            aria-pressed={ttl === seconds}
                            onClick={() => setTtl(seconds)}
                          >
                            {label}
                          </button>
                        ))}
                    </div>
                    <button className="primary" disabled={busy}>
                      Gửi yêu cầu chặn
                    </button>
                  </form>
                )}
            </section>
            <section className="panel">
              <h2>
                <Icon name="network" />
                IP đang bị chặn
              </h2>
              {blocked && !blocked.database && (
                <p>Chưa đọc được danh sách DB.</p>
              )}
              {Array.from(
                new Set([
                  ...(blocked?.database?.map((b) => b.ip) ?? []),
                  ...(blocked?.kernel ?? []),
                ]),
              ).map((address) => {
                const row = blocked?.database?.find((b) => b.ip === address);
                return (
                  <div className="type-row blocked-row" key={address}>
                    <div>
                      <div className="lease-heading">
                        <strong>{address}</strong>
                        {row?.block_origin && <span className={`badge ${row.block_origin === "AUTO_POLICY" ? "warn" : ""}`}>
                          {row.block_origin === "AUTO_POLICY" ? "Tự động chặn" : "Chặn thủ công"}
                        </span>}
                      </div>
                      <p>
                        {blocked?.kernel == null
                          ? "Có trong DB · Chưa xác định trong kernel"
                          : blocked.database == null
                            ? "Có trong kernel · Chưa đọc được DB"
                            : row && blocked.kernel.includes(address)
                              ? "Đã đối chiếu DB và kernel"
                              : row
                                ? "Chỉ có trong DB · chưa xác minh hiệu lực"
                                : "Chỉ có trong kernel · chưa đối soát DB"}
                      </p>
                      {row ? <BlockEvidence record={row} open={setSelectedAlert} lease /> : <p>Không có bản ghi DB</p>}
                      {row?.expires_at && (
                        <p>
                          Hết hạn <Timestamp value={row.expires_at} />
                          <LeaseCountdown expiresAt={row.expires_at} onExpire={refreshPrevention} />
                        </p>
                      )}
                      <small>
                        Thời điểm chặn:{" "}
                        {row ? (
                          <Timestamp value={row.blocked_at} />
                        ) : (
                          "Không xác định"
                        )}
                      </small>
                    </div>
                    {admin && preventionReady && (
                      <button
                        disabled={busy}
                        onClick={() => void action(address, true)}
                      >
                        Bỏ chặn
                      </button>
                    )}
                  </div>
                );
              })}
              {blocked?.kernel == null ? (
                <p>Chưa xác định được trạng thái firewall.</p>
              ) : blocked.database?.length === 0 && !blocked.kernel.length ? (
                <EmptyState title="Chưa có IP bị chặn." />
              ) : null}
            </section>
          </>
        )}
        {tab === "audit" && (
          <section className="panel">
            <h2>
              <Icon name="audit" />
              {autoWindow ? "Chặn tự động thành công trong khoảng đã chọn" : auditEvent === null
                ? "100 thao tác gần nhất"
                : `Tác vụ liên quan cảnh báo #${auditEvent.padStart(5, "0")}`}
            </h2>
            {autoWindow && <p className="muted">
              <Timestamp value={route.filters.get("from")!} /> → <Timestamp value={route.filters.get("to")!} />
            </p>}
            {(auditEvent !== null || autoWindow) && (
              <button
                onClick={() => {
                  setAudit([]);
                  setTab("audit");
                }}
              >
                Xem tất cả thao tác
              </button>
            )}
            <div
              className="table-wrap"
              tabIndex={0}
              role="region"
              aria-label="Bảng dữ liệu, có thể cuộn"
            >
              <table>
                <thead>
                  <tr>
                    <th scope="col">ID / Thời gian</th>
                    <th scope="col">Người thực hiện / Nguồn yêu cầu</th>
                    <th scope="col">Thao tác được cấp quyền</th>
                    <th scope="col">Quyết định liên kết / Lý do</th>
                    <th scope="col">Kết quả thực thi</th>
                    <th scope="col">Hiệu lực đã xác minh</th>
                  </tr>
                </thead>
                <tbody>
                  {audit.map((a) => (
                    <tr key={a.id}>
                      <td>
                        #{a.id}
                        <small>
                          <Timestamp value={a.created_at} />
                        </small>
                      </td>
                      <td>
                        {a.actor}
                        <small>{auditSource(a.source)}</small>
                      </td>
                      <td>
                        {a.action} <code>{a.ip}</code>
                      </td>
                      <td>
                        <BlockEvidence record={a} open={setSelectedAlert} />
                      </td>
                      <td>
                        <span
                          className={`badge ${a.status === "SUCCESS" ? "good" : a.status === "ERROR" ? "danger" : "warn"}`}
                        >
                          {a.status}
                        </span>
                        <small>
                          Hoàn tất:{" "}
                          {a.completed_at ? (
                            <Timestamp value={a.completed_at} />
                          ) : a.status === "PENDING" ? (
                            "Đang chờ"
                          ) : (
                            "Chưa có dữ liệu"
                          )}
                        </small>
                        {a.details && <p>{a.details}</p>}
                      </td>
                      <td>
                        <span className="muted">Chưa xác minh theo tác vụ</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {autoWindow && audit.length === 100 && (
              <button onClick={() => {
                const params = new URLSearchParams(route.filters);
                params.set("before", String(audit[audit.length - 1].id));
                setAudit([]);
                navigate("audit", params);
              }}>Thao tác cũ hơn</button>
            )}
            {!audit.length && <EmptyState title="Chưa có thao tác." />}
          </section>
        )}
        {tab === "rules" && (
          <section className="panel">
            <h2>
              <Icon name="rules" />
              Luật và chính sách hiện tại
            </h2>
            <div
              className="rule-source-picker"
              role="group"
              aria-label="Chọn tầng phát hiện"
            >
              {[
                {
                  source: "SURICATA",
                  title: "Mạng",
                  label: "Suricata · Quan sát lưu lượng mạng",
                },
                {
                  source: "NGINX",
                  title: "Web/Proxy",
                  label: "NGINX · Lưu lượng web",
                },
                {
                  source: "STUDENT_AUDIT",
                  title: "Ứng dụng",
                  label: "Student Audit · Phân tích hành vi request",
                },
              ].map((group) => (
                <button
                  key={group.source}
                  className={`source-${group.source}`}
                  type="button"
                  aria-pressed={ruleSource === group.source}
                  aria-controls="rule-source-list"
                  onClick={() => setRuleSource(group.source)}
                >
                  <span>
                    <strong>{group.title}</strong>
                    <small>{group.label}</small>
                  </span>
                  <span className="badge">
                    {
                      rules.filter(
                        (r) =>
                          (r.source === "APPLICATION"
                            ? "STUDENT_AUDIT"
                            : r.source) === group.source,
                      ).length
                    }{" "}
                    luật
                  </span>
                </button>
              ))}
            </div>
            <div className="rule-tools">
              <label>
                Tìm luật
                <input
                  value={ruleSearch}
                  onChange={(e) => setRuleSearch(e.target.value)}
                  placeholder="Tên luật hoặc mã rule…"
                />
              </label>
              <label>
                Mức độ
                <select
                  value={ruleSeverity}
                  onChange={(e) => setRuleSeverity(e.target.value)}
                >
                  <option value="">Tất cả mức độ</option>
                  <option value="1">Cao · S1</option>
                  <option value="2">Trung bình · S2</option>
                  <option value="3">Thấp · S3</option>
                </select>
              </label>
            </div>
            <div id="rule-source-list">
              <h3>
                {ruleSource === "SURICATA"
                  ? "Mạng — Suricata"
                  : ruleSource === "NGINX"
                    ? "Web/Proxy — NGINX"
                    : "Ứng dụng — Student Audit"}
              </h3>
              {!rules.some(
                (r) =>
                  (r.source === "APPLICATION" ? "STUDENT_AUDIT" : r.source) ===
                    ruleSource &&
                  (!ruleSeverity || String(r.severity) === ruleSeverity) &&
                  `${r.name} ${r.code}`
                    .toLowerCase()
                    .includes(ruleSearch.toLowerCase().trim()),
              ) && (
                <p className="muted">
                  Không có luật khớp nguồn, tên và mức độ đã chọn.
                </p>
              )}
              {rules
                .filter(
                  (r) =>
                    (r.source === "APPLICATION"
                      ? "STUDENT_AUDIT"
                      : r.source) === ruleSource,
                )
                .filter(
                  (r) =>
                    (!ruleSeverity || String(r.severity) === ruleSeverity) &&
                    `${r.name} ${r.code}`
                      .toLowerCase()
                      .includes(ruleSearch.toLowerCase().trim()),
                )
                .map((r) => (
                  <div className="type-row rule-row" key={r.code}>
                    <div>
                      <strong>{r.name}</strong>
                      <p>
                        {r.source} · {r.code} · Severity {r.severity}
                        {r.threshold
                          ? ` · ${r.threshold}/${r.window_seconds}s`
                          : ""}
                      </p>
                      <p className="muted">{ruleDeployment(r.verification)}</p>
                      {r.source === "SURICATA" && (
                        <small>
                          {r.registry?.declared ? "Đã khai báo" : "Khai báo chưa xác minh"} ·
                          {" Engine: "}{r.registry?.engine_validation === "OFFLINE_ENGINE_VERIFIED" ? "đã kiểm thử ngoại tuyến" : "chưa đủ bằng chứng"} ·
                          {" Pipeline: "}{r.registry?.pipeline_validation === "OFFLINE_PIPELINE_VERIFIED" ? "đã kiểm chứng trong lab" : "chưa đủ bằng chứng"} ·
                          {" Phạm vi sensor: "}{r.registry?.applicable === "SENSOR_APPLICABLE" ? "áp dụng theo đầu vào" : r.registry?.applicable === "NOT_APPLICABLE" ? "ngoài điểm quan sát" : "chưa xác minh"}
                        </small>
                      )}
                      {r.registry?.system_coverage && (
                        <p className="muted">
                          {coverageLabels[r.registry.system_coverage] ?? r.registry.system_coverage}
                          {r.registry.scope_limit && ` · ${r.registry.scope_limit}`}
                        </p>
                      )}
                      {r.verification?.last_alert ? (
                        <p>
                          <button
                            onClick={() =>
                              setSelectedAlert(
                                r.verification!.last_alert!.alert_id,
                              )
                            }
                          >
                            Xem bằng chứng #{r.verification.last_alert.alert_id}
                          </button>
                          <small>
                            {" "}
                            Đã lưu lúc{" "}
                            <Timestamp
                              value={r.verification.last_alert.ingested_at}
                            />
                            . Đây là lịch sử, không xác nhận bản triển khai hiện
                            tại đã qua kiểm thử.
                          </small>
                        </p>
                      ) : (
                        <small>
                          {r.verification?.evidence_available
                            ? "Chưa có cảnh báo đối chiếu được mã rule trong DB; không đồng nghĩa rule bị lỗi."
                            : "Chưa tải được bằng chứng từ DB."}
                        </small>
                      )}
                    </div>
                    <span className="badge">
                      {r.auto_block_eligible
                        ? "Cho phép auto-block"
                        : "Chỉ cảnh báo"}
                    </span>
                  </div>
                ))}
            </div>
          </section>
        )}
        {tab === "status" && (
          <>
            <section className="panel">
              <h2>
                <Icon name="status" />
                Dịch vụ
              </h2>
              <div className="service-summary">
                {[
                  [
                    "Database",
                    health?.database,
                    "Kết nối được",
                    "Chưa sẵn sàng",
                  ],
                  [
                    "Firewall",
                    health?.firewall,
                    `Đang hoạt động · ${health?.kernel_blocked_count ?? "?"} IP đang chặn`,
                    health?.prevention_state === "DISABLED"
                      ? "Đang tắt"
                      : (firewallMessage(health?.firewall_status) ??
                        "Chưa sẵn sàng"),
                  ],
                ].map(([label, ready, yes, no]) => (
                  <div className="service-item" key={String(label)}>
                    <span>{label}</span>
                    <span className={`badge ${ready ? "good" : "warn"}`}>
                      {ready ? yes : no}
                    </span>
                  </div>
                ))}
                <div className="service-item">
                  <span>Prevention</span>
                  <span
                    className={`badge ${health?.prevention_state === "READY" ? "good" : "warn"}`}
                  >
                    {preventionMessage(health?.prevention_state)}
                  </span>
                </div>
                {dedicatedIngress && (
                  <small>Chặn thủ công trên ingress riêng.</small>
                )}
                {publicManual && (
                  <small>Chặn thủ công IPv4 trên HTTP/HTTPS của AWS.</small>
                )}
                <div className="service-item">
                  <span>DB / Firewall</span>
                  <FirewallSync compact report={health?.sync} />
                </div>
              </div>
              {cloud ? (
                <article className="panel">
                  <h3>Dịch vụ giám sát</h3>
                  <dl className="detail-fields">
                    {[
                      ["nginx", "NGINX"],
                      ["suricata", "Suricata"],
                      ["student", "Student Web"],
                      ["postgresql", "PostgreSQL"],
                      ["correlator", "Correlator"],
                      ["ai", "AI"],
                    ].map(([key, label]) => (
                      <div key={key}>
                        <dt>{label}</dt>
                        <dd>
                          {serviceLabel(health?.operations?.services?.[key])}
                        </dd>
                      </div>
                    ))}
                    <div>
                      <dt>Hybrid</dt>
                      <dd>
                        {hybridCurrent
                          ? "Đã xử lý thành công gần đây"
                          : hybridSample
                            ? "Mẫu xử lý đã cũ"
                            : "Chưa ghi nhận xử lý thành công"}
                      </dd>
                    </div>
                  </dl>
                </article>
              ) : null}
              <div className="source-health-grid">
                {["NGINX", "SURICATA", "STUDENT_AUDIT"].map((name) => {
                  const watcher = health?.watchers[name];
                  const collection = health?.collection?.[name];
                  const time = (value: string | null | undefined) =>
                    value ? <Timestamp value={value} /> : "Chưa ghi nhận";
                  return (
                    <article
                      className={`panel source-health source-${name}`}
                      key={name}
                    >
                      <h3 className="source-label">
                        {name === "STUDENT_AUDIT"
                          ? "Student Audit — Tầng ứng dụng"
                          : name}
                      </h3>
                      <p
                        className={`badge ${watcher?.state === "error" ? "danger" : watcher?.state === "watching" ? "good" : "warn"}`}
                      >
                        {watcher?.state === "error"
                          ? "Lỗi đọc / xử lý nguồn log"
                          : watcher?.state === "watching"
                            ? watcher.last_data_at
                              ? "Đọc log thành công"
                              : "Chưa có dữ liệu"
                            : watcher?.state === "NOT_STARTED"
                              ? "NGINX Edge chưa khởi động"
                              : name === "STUDENT_AUDIT" && health && !watcher
                                ? "Chưa cấu hình nguồn log"
                                : "Chưa có kết quả kiểm tra"}
                      </p>
                      {watcher?.error && (
                        <p className="error">Không đọc được nhật ký nguồn.</p>
                      )}
                      <p role="status">
                        {freshness(watcher?.last_data_at, health?.checked_at)}
                      </p>
                      <dl className="detail-fields">
                        <div>
                          <dt>Lần lưu quan sát</dt>
                          <dd>{time(collection?.last_ingested_at)}</dd>
                        </div>
                        <div>
                          <dt>Lần đọc thành công</dt>
                          <dd>{time(watcher?.last_success_at)}</dd>
                        </div>
                        <div>
                          <dt>Lần thấy dữ liệu mới</dt>
                          <dd>{time(watcher?.last_data_at)}</dd>
                        </div>
                        <div>
                          <dt>Lần lưu cảnh báo</dt>
                          <dd>{time(collection?.last_alert_at)}</dd>
                        </div>
                        <div>
                          <dt>Dòng sai định dạng</dt>
                          <dd>
                            {collection
                              ? fmt(collection.error_count)
                              : "Chưa tải được"}
                          </dd>
                        </div>
                        <div>
                          <dt>Lỗi phân tích gần nhất</dt>
                          <dd>
                            {collection?.last_error ? (
                              <>
                                {time(collection.last_error.at)}
                                <br />
                                {collection.last_error.reason}
                              </>
                            ) : collection ? (
                              "Chưa ghi nhận"
                            ) : (
                              "Chưa tải được"
                            )}
                          </dd>
                        </div>
                      </dl>
                    </article>
                  );
                })}
              </div>
            </section>
            <section className="panel">
              <h2>Tài nguyên hệ thống</h2>
              <p>
                Máy:{" "}
                <strong>{stats?.system.hostname ?? "Chưa xác định"}</strong> ·
                Interface:{" "}
                <strong>{stats?.system.interface ?? "Chưa xác định"}</strong>
              </p>
              <p className="muted">
                Mẫu mạng/đĩa:{" "}
                {stats?.system.sampled_at ? (
                  <Timestamp value={stats.system.sampled_at} />
                ) : (
                  "Đang chờ mẫu đầu tiên"
                )}{" "}
              </p>
              {stats?.system.network_error && (
                <p className="error">{stats.system.network_error}.</p>
              )}
              {stats?.system.disk_error && (
                <p className="error">{stats.system.disk_error}</p>
              )}
              <div className="cards">
                <article>
                  <p>CPU đang dùng</p>
                  <strong>{fmt(stats?.system.cpu_percent, "%")}</strong>
                  <small>
                    Tải trung bình 1 phút: {fmt(stats?.system.load_average_1m)}
                  </small>
                </article>
                <article>
                  <p>Bộ nhớ đang dùng</p>
                  <strong>{fmt(stats?.system.memory_percent, "%")}</strong>
                </article>
                <article>
                  <p>RX — tốc độ nhận</p>
                  <strong>
                    {stats?.system.rx_bytes_per_second == null
                      ? "Chưa đo được"
                      : `${fmt(stats.system.rx_bytes_per_second / 1024)} KiB/s`}
                  </strong>
                </article>
                <article>
                  <p>TX — tốc độ gửi</p>
                  <strong>
                    {stats?.system.tx_bytes_per_second == null
                      ? "Chưa đo được"
                      : `${fmt(stats.system.tx_bytes_per_second / 1024)} KiB/s`}
                  </strong>
                </article>
                <article>
                  <p>RX tích lũy</p>
                  <strong>
                    {stats?.system.interface_rx_bytes == null
                      ? "—"
                      : `${fmt(stats.system.interface_rx_bytes / 1048576)} MiB`}
                  </strong>
                  <small>Từ lúc interface khởi động/reset</small>
                </article>
                <article>
                  <p>TX tích lũy</p>
                  <strong>
                    {stats?.system.interface_tx_bytes == null
                      ? "—"
                      : `${fmt(stats.system.interface_tx_bytes / 1048576)} MiB`}
                  </strong>
                  <small>Từ lúc interface khởi động/reset</small>
                </article>
                <article>
                  <p>Đĩa khả dụng: {stats?.system.disk_path ?? "—"}</p>
                  <strong>
                    {stats?.system.disk
                      ? `${fmt(stats.system.disk.available_bytes / 1073741824)} GiB`
                      : "Chưa đo được"}
                  </strong>
                  <small>
                    Tổng:{" "}
                    {stats?.system.disk
                      ? `${fmt(stats.system.disk.total_bytes / 1073741824)} GiB`
                      : "—"}
                  </small>
                </article>
                <article>
                  <p>Kết nối TCP đang mở</p>
                  <strong>
                    {fmt(stats?.system.established_tcp_connections)}
                  </strong>
                </article>
              </div>
            </section>
          </>
        )}
        {selectedAlert !== null && (
          <AlertDetail
            key={selectedAlert}
            id={selectedAlert}
            runtimePrevention={{ mode: health?.enforcement_mode, autoBlock: health?.auto_block_enabled }}
            relatedNavigation={relatedNavigation}
            admin={admin}
            onChanged={() => void refresh()}
            api={api}
            manualReady={admin && publicManual && preventionReady}
            onBlock={
              admin && preventionReady && !scopedAws
                ? async (alert) => {
                    if (!alert.src_ip) return;
                    const reason = window.prompt(
                      `Lý do chặn ${alert.src_ip} từ cảnh báo #${alert.id}:`,
                      alert.rule_name,
                    );
                    if (!reason?.trim()) return;
                    const result = await api("/api/blocked-ips", {
                      method: "POST",
                      body: JSON.stringify({
                        ip: alert.src_ip,
                        reason,
                        event_id: alert.id,
                      }),
                    });
                    setNotice(
                      `Yêu cầu #${result.id} đang chờ xử lý; xem Nhật ký thao tác.`,
                    );
                    await refresh();
                  }
                : undefined
            }
            onClose={closeInvestigation}
            onSelect={(id) =>
              openDetail({ kind: "alerts", ref: String(id) }, 1)
            }
            onAudit={(id) => {
              setSelectedAlert(null);
              setAudit([]);
              navigate("audit", new URLSearchParams({ event_id: id }));
            }}
          />
        )}
        {detail?.kind === "logs" &&
          (/^[0-9a-f]{32}$/.test(detail.ref) ? (
            <AiDetail
              key={detail.ref}
              id={detail.ref}
              runtimePrevention={{ mode: health?.enforcement_mode, autoBlock: health?.auto_block_enabled }}
              api={api}
              relatedNavigation={relatedNavigation}
              onClose={closeInvestigation}
              onManualBlock={
                openManualFromEvidence
                  ? (ip, rid) =>
                      openManualFromEvidence(ip, `Rà soát request ${rid}`)
                  : undefined
              }
            />
          ) : (
            <AuditDetail
              key={detail.ref}
              id={detail.ref}
              api={api}
              runtimePrevention={{ mode: health?.enforcement_mode, autoBlock: health?.auto_block_enabled }}
              relatedNavigation={relatedNavigation}
              onClose={closeInvestigation}
              onSelect={(id) => openDetail({ kind: "logs", ref: id }, 1)}
              onCorrelate={(id) =>
                navigate(
                  "logs",
                  new URLSearchParams({ request_id: id, range: "custom" }),
                )
              }
              onManualBlock={
                openManualFromEvidence
                  ? (ip, id) =>
                      openManualFromEvidence(ip, `Rà soát sự kiện audit #${id}`)
                  : undefined
              }
            />
          ))}
      </main>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Boundary>
      <App />
    </Boundary>
  </StrictMode>,
);
