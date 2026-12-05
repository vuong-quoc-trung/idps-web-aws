import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { Icon } from "./Icon";
import { localTime, presentField, type FieldState } from "./presentation";

export function Timestamp({ value }: { value?: string | null }) {
  return value ? (
    <time className="timestamp" dateTime={value} title={value}>
      {localTime(value)}
    </time>
  ) : (
    "—"
  );
}

export function EvidenceGrid({
  values,
  states = {},
  compact = false,
}: {
  values: Record<string, unknown>;
  states?: Record<string, FieldState | undefined>;
  compact?: boolean;
}) {
  const fields = Object.entries(values).filter(
    ([label, value]) =>
      !compact || (value != null && value !== "") || Boolean(states[label]),
  );
  if (!fields.length) return null;
  return (
    <dl className="detail-fields">
      {fields.map(([label, value]) => {
        const field = presentField(value, states[label]);
        return (
          <div key={label}>
            <dt>{label}</dt>
            <dd>
              {typeof value === "string" &&
              /(^|\s)(ID|Instance|Hash)(\s|$)/i.test(label) &&
              value.length > 16 ? (
                <CopyValue value={value} label={label} />
              ) : /^(?:\d{1,3}\.){3}\d{1,3}$/.test(field.text) ? (
                <span className="ip-address">{field.text}</span>
              ) : (
                field.text
              )}
              {field.reason && <small>{field.reason}</small>}
            </dd>
          </div>
        );
      })}
    </dl>
  );
}

export function CopyValue({ value, label }: { value: string; label: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <span className="copy-value">
      <code title={value} tabIndex={0}>
        {value}
      </code>
      <button
        type="button"
        aria-label={`Sao chép ${label}`}
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(value);
            setCopied(true);
          } catch {
            setCopied(false);
          }
        }}
      >
        {copied ? "Đã sao chép" : "Sao chép"}
      </button>
    </span>
  );
}

export function TechnicalJson({
  records,
}: {
  records: { title: string; text?: string | null }[];
}) {
  const [feedback, setFeedback] = useState("");
  const seen = new Set<string>();
  const unique = records.flatMap(({ title, text }) => {
    if (!text) return [];
    // Whitespace outside JSON strings is formatting. Keep the original text for copy.
    const key = text.replace(/"(?:[^"\\]|\\.)*"|\s+/g, (token) =>
      token.startsWith('"') ? token : "",
    );
    if (seen.has(key)) return [];
    seen.add(key);
    return [{ title, text }];
  });
  if (!unique.length)
    return <p className="muted">API chưa cung cấp JSON cho bản ghi này.</p>;
  return (
    <div className="technical-json">
      {unique.map(({ title, text }, index) => (
        <details className="json-evidence" key={title + index}>
          <summary>{title}</summary>
          <button
            type="button"
            onClick={async () => {
              try {
                await navigator.clipboard.writeText(text);
                setFeedback("Đã sao chép: " + title);
              } catch {
                setFeedback("Chọn văn bản bên dưới để sao chép.");
              }
            }}
          >
            Sao chép JSON
          </button>
          <pre tabIndex={0} aria-label={title}>
            {text}
          </pre>
        </details>
      ))}
      <p role="status">{feedback}</p>
    </div>
  );
}

export const investigationTabs = [
  ["Quan sát trực tiếp", "network"],
  ["Bằng chứng liên kết", "application-audit"],
  ["Hoạt động liên quan", "clock"],
  ["Hybrid & Prevention", "blocked"],
  ["JSON kỹ thuật", "audit"],
] as const;

export function InvestigationDrawer({
  title,
  subtitle,
  occurredAt,
  meta,
  action,
  actionForm,
  actionNotice,
  onClose,
  onBack,
  initialTab = 0,
  error,
  panels,
}: {
  title: string;
  subtitle?: string;
  occurredAt?: string | null;
  meta?: ReactNode;
  action?: ReactNode;
  actionForm?: ReactNode;
  actionNotice?: string;
  onClose: () => void;
  onBack?: () => void;
  initialTab?: number;
  error?: string;
  panels?: [ReactNode, ReactNode, ReactNode, ReactNode, ReactNode];
}) {
  const id = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const close = useRef<HTMLButtonElement>(null);
  const tabButtons = useRef<(HTMLButtonElement | null)[]>([]);
  const [selected, setSelected] = useState(initialTab);
  const [expanded, setExpanded] = useState(false);
  useEffect(() => {
    const node = dialog.current;
    const previous = document.activeElement;
    node?.showModal();
    close.current?.focus();
    return () => {
      if (node?.open) node.close();
      if (previous instanceof HTMLElement && previous.isConnected)
        previous.focus();
    };
  }, []);
  return (
    <dialog
      ref={dialog}
      className={`alert-drawer investigation${expanded ? " expanded" : ""}`}
      aria-labelledby={id}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
    >
      <div className="investigation-top">
        <div className="drawer-heading">
          <div>
            <h2 id={id}>{title}</h2>
          </div>
          <div className="drawer-controls">
            {action}
            {onBack && (
              <button type="button" onClick={onBack}>
                ← Quay lại
              </button>
            )}
            <button
              type="button"
              className="drawer-expand"
              aria-pressed={expanded}
              onClick={() => setExpanded(!expanded)}
            >
              {expanded ? "Thu gọn" : "Mở rộng"}
            </button>
            <button ref={close} type="button" onClick={onClose}>
              Đóng <kbd>Esc</kbd>
            </button>
          </div>
        </div>
        {subtitle && <p className="drawer-subtitle">{subtitle}</p>}
        <div className="investigation-meta">
          {meta}
          {occurredAt && <Timestamp value={occurredAt} />}
        </div>
        {actionForm}
        {actionNotice && <p role="status">{actionNotice}</p>}
        {panels && (
          <div
            role="tablist"
            aria-label="Góc nhìn điều tra"
            className="investigation-tabs"
          >
            {investigationTabs.map(([label, icon], i) => (
              <button
                key={label}
                ref={(node) => {
                  tabButtons.current[i] = node;
                }}
                type="button"
                role="tab"
                id={id + "-tab-" + i}
                aria-selected={selected === i}
                aria-controls={id + "-panel"}
                tabIndex={selected === i ? 0 : -1}
                onClick={() => setSelected(i)}
                onKeyDown={(event) => {
                  const positions: Record<string, number> = {
                    ArrowLeft:
                      (i + investigationTabs.length - 1) %
                      investigationTabs.length,
                    ArrowRight: (i + 1) % investigationTabs.length,
                    Home: 0,
                    End: investigationTabs.length - 1,
                  };
                  const next = positions[event.key];
                  if (next === undefined) return;
                  event.preventDefault();
                  setSelected(next);
                  tabButtons.current[next]?.focus();
                }}
              >
                <Icon name={icon} />
                {label}
              </button>
            ))}
          </div>
        )}
      </div>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {!panels && !error && <p role="status">Đang tải chi tiết…</p>}
      {panels && (
        <div
          className="investigation-body"
          key={selected}
          role="tabpanel"
          id={id + "-panel"}
          aria-labelledby={id + "-tab-" + selected}
          tabIndex={0}
        >
          {panels[selected]}
        </div>
      )}
    </dialog>
  );
}
