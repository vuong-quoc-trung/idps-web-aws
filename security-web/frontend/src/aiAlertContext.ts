export type AiAlertContext = {
  request_id: string;
  scope: "INVESTIGATION_ONLY";
  prevention_eligible: false;
  basis: "NGINX_MAIN_REQUEST";
  attribution: "OBSERVED" | "UNAVAILABLE";
  client_ip: string | null;
  http_method: string | null;
  uri_path: string | null;
  score: number;
  threshold: number;
  operator: ">";
  model_id: string;
  leg: "SIGNED" | "DIRECT";
};

export function aiAlertContext(source?: string, context?: AiAlertContext | null) {
  if (
    source === "AI" &&
    context?.scope === "INVESTIGATION_ONLY" &&
    context.prevention_eligible === false &&
    context.basis === "NGINX_MAIN_REQUEST"
  ) return context;
}

export function aiAlertEndpoint(context?: AiAlertContext) {
  return context?.uri_path ? [context.http_method, context.uri_path].filter(Boolean).join(" ") : undefined;
}
