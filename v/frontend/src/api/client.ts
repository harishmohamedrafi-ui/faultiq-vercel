export interface ServiceInfo {
  id: number;
  name: string;
  display_name: string;
  domain: string;
  criticality: "P0" | "P1" | "P2";
  version: string;
  prev_version: string;
  replicas: number;
  optimal_replicas: number;
  cpu_pct: number;
  memory_pct: number;
  latency_ms: number;
  error_rate: number;
  rps: number;
  unreadable_scan_rate: number;
  idempotency_conflict_rate: number;
  status: "healthy" | "degraded" | "critical" | "isolated";
  shed_load: boolean;
  in_autonomous_scope: boolean;
  cost_per_replica_hour: number;
  dependencies: string[];
  feature_flags: Record<string, unknown>;
}

export interface IncidentInfo {
  id: number;
  title: string;
  scenario_id: string | null;
  service_name: string;
  status: string;
  severity: string;
  loop_stage: string;
  root_cause_summary: string;
  plain_english_explanation: string;
  confidence: number;
  ai_mode: string;
  fallback_reason: string;
  judge_verdict_json: Record<string, any>;
  timeline_json: Array<{ stage: string; ts: string; detail: string }>;
  evidence_json: Record<string, any>;
  hypotheses_json: Array<{ cause: string; confidence: number; evidence_citations?: string[] }>;
  recommended_actions_json: Array<{ action_type: string; parameters?: Record<string, any>; rationale?: string }>;
  digital_twin_json: Record<string, any>;
  ground_truth_root_cause: string;
  ground_truth_action: string;
  detected_at: string;
  investigated_at: string | null;
  resolved_at: string | null;
  mttd_seconds: number;
  mtti_seconds: number;
  mttr_seconds: number;
  outcome: string;
  cost_impact_monthly: number;
  report_markdown: string;
}

export interface ActionExecutionInfo {
  id: number;
  incident_id: number;
  service_name: string;
  action_type: string;
  parameters_json: Record<string, any>;
  risk_score: number;
  confidence: number;
  requires_approval: boolean;
  gate_reason: string;
  dry_run_preview: string;
  digital_twin_result_json: Record<string, any>;
  status: string;
  approved_by: string | null;
  rejected_reason: string | null;
  rollback_action_json: Record<string, any>;
  verification_result_json: Record<string, any>;
  simulate_regression: boolean;
  created_at: string;
  executed_at: string | null;
  verified_at: string | null;
}

export interface ScenarioMeta {
  id: string;
  name: string;
  domain: string;
  target_service: string;
  cascading_services: string[];
  description: string;
}

export interface ForecastItem {
  service_name: string;
  criticality: string;
  metric: string;
  current_value: number;
  predicted_threshold: number;
  eta_minutes: number;
  recommended_preventive_action: string;
  summary: string;
}

export interface OverviewResponse {
  system_status: "healthy" | "degraded" | "critical";
  status_label: string;
  active_faults: string[];
  services: ServiceInfo[];
  active_incidents: IncidentInfo[];
  pending_approvals_count: number;
  forecasts: ForecastItem[];
  scenarios: ScenarioMeta[];
}

const API_BASE = "";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Request failed: ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  overview: () => request<OverviewResponse>("/api/overview"),
  timeseries: (serviceName?: string, limit = 30) =>
    request<Array<Record<string, any>>>(
      `/api/metrics/timeseries?limit=${limit}${serviceName ? `&service_name=${encodeURIComponent(serviceName)}` : ""}`
    ),
  incidents: () => request<IncidentInfo[]>("/api/incidents"),
  incidentDetail: (id: number) =>
    request<{ incident: IncidentInfo; actions: ActionExecutionInfo[]; feedbacks: any[] }>(`/api/incidents/${id}`),
  submitFeedback: (id: number, rating: "up" | "down", correction_text: string) =>
    request(`/api/incidents/${id}/feedback`, {
      method: "POST",
      body: JSON.stringify({ rating, correction_text }),
    }),
  incidentReport: (id: number) => request<{ incident_id: number; markdown: string }>(`/api/incidents/${id}/report`),
  actions: (status?: string) =>
    request<ActionExecutionInfo[]>(`/api/actions${status ? `?status=${encodeURIComponent(status)}` : ""}`),
  approveAction: (id: number, actor_id = "operator@faultiq.io", simulate_regression?: boolean) =>
    request<{ status: string; action: ActionExecutionInfo; verification: Record<string, any> }>(
      `/api/actions/${id}/approve`,
      { method: "POST", body: JSON.stringify({ actor_id, simulate_regression }) }
    ),
  rejectAction: (id: number, reason: string, actor_id = "operator@faultiq.io") =>
    request(`/api/actions/${id}/reject`, {
      method: "POST",
      body: JSON.stringify({ actor_id, reason }),
    }),
  auditLog: (limit = 80) =>
    request<{ chain_verification: Record<string, any>; entries: any[] }>(`/api/audit-log?limit=${limit}`),
  liveEvents: () => request<{ events: Array<{ ts: string; event_type: string; message: string; data: any }> }>("/api/live-events"),
  injectFault: (scenario_id: string, simulate_regression = false) =>
    request<{ injected: any; incidents_created: number[] }>("/api/demo/inject-fault", {
      method: "POST",
      body: JSON.stringify({ scenario_id, simulate_regression }),
    }),
  resetDemo: () => request("/api/demo/reset", { method: "POST" }),
  evaluationMetrics: () => request<{ latest: any; history: any[] }>("/api/evaluation/metrics"),
  runEvaluation: () => request<any>("/api/evaluation/run", { method: "POST" }),
  settings: () => request<{ config: Record<string, any>; allow_list: Record<string, any>; services: any[] }>("/api/settings"),
  updateSettings: (payload: Record<string, any>) =>
    request("/api/settings", { method: "PUT", body: JSON.stringify(payload) }),
  topology: () => request<{ nodes: any[]; edges: Array<{ id: string; source: string; target: string }> }>("/api/topology"),
};
