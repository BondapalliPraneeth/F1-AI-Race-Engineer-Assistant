/* Typed client for the ApexMind REST API. Every page reads real backend data through these functions. */
const BASE = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, "") ?? "";
export const API = `${BASE}/api/v1`;

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API}${path}`, init);
  } catch {
    throw new ApiError(0, "Cannot reach the API. Is the backend running?");
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const j = await res.json();
      detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail ?? j);
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

const post = <T,>(path: string, body: unknown) =>
  request<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
const qs = (o: Record<string, string | number | boolean | undefined | null>) => {
  const p = new URLSearchParams();
  Object.entries(o).forEach(([k, v]) => v !== undefined && v !== null && v !== "" && p.set(k, String(v)));
  const s = p.toString();
  return s ? `?${s}` : "";
};

// ---- types
export interface SessionRef { id: number; session_type: string; source: string; total_laps: number | null; is_demo: boolean }
export interface EventItem { id: number; year: number; round_number: number; name: string; circuit: string; country: string | null; sessions: SessionRef[] }
export interface SessionInfo {
  id: number; session_type: string; source: string; is_demo: boolean; total_laps: number | null;
  event: { id: number; name: string; year: number; date: string | null } | null;
  circuit: { name: string; country: string | null; locality: string | null; pit_loss_s: number | null; pit_loss_source: string | null } | null;
  data_provenance: string; drivers: { code: string; name: string; number: number | null; team: string | null }[]; telemetry_drivers: string[];
}
export interface Kpis {
  fastest_lap: { driver: string; lap: number; time_s: number; compound: string | null; formatted: string };
  average_clean_lap_s: number | null; median_clean_lap_s: number | null;
  best_sectors: Record<string, { time_s: number; driver: string; lap: number }>;
  leaderboard: { driver: string; fastest_lap_s: number; fastest_lap_number: number; median_clean_lap_s: number | null; laps: number }[];
  laps_total: number; laps_clean: number; neutralised_laps: number; top_speed_kph: number | null;
}
export interface Summary { session: SessionInfo; kpis: Kpis | null; insights: { kind: string; text: string }[]; analysis_status: string }
export interface LapRow { driver: string; lap_number: number; lap_time_s: number | null; s1_s: number | null; s2_s: number | null; s3_s: number | null; compound: string | null; tyre_age: number | null; stint: number | null; clean: boolean; neutralised: boolean; is_pit_in: boolean; is_pit_out: boolean; track_temp_c: number | null }
export interface LapTelemetry {
  driver: string; lap: number; lap_time_s: number | null; lap_length_m: number; distance_m: number[]; time_s: number[];
  channels: Record<string, number[]>; corners: Record<string, unknown>[]; braking_zones: Record<string, unknown>[];
  cleaning_report: Record<string, unknown>; distance_note: string;
}
export interface CompareLaps {
  labels: { a: string; b: string }; lap_time_a_s: number; lap_time_b_s: number; lap_time_delta_s: number;
  minisectors: { index: number; start_m: number; end_m: number; time_delta_s: number }[];
  braking: { matched: number; later_a: number; earlier_a: number; zones?: Record<string, unknown>[] } & Record<string, unknown>;
  corners: Record<string, unknown>[]; explanations: string[];
  series: Record<string, number[]>; sector_delta?: Record<string, unknown> | null;
}
export interface DriverCompare {
  a: Record<string, any>; b: Record<string, any>; fastest_lap_delta_s: number; median_clean_pace_delta_s?: number;
  sector_best_delta_s: Record<string, number | null>; consistency_delta_s: number | null;
  telemetry: { fastest_laps: CompareLaps; profiles: Record<string, Record<string, any> | null> } | null; telemetry_unavailable_reason?: string;
}
export interface StintDeg { driver: string; stint: number; compound: string; laps_used: number; first_tyre_age: number; last_tyre_age: number; slope_s_per_lap: number; intercept_s: number; r2: number | null }
export interface Prediction {
  driver: string; lap: number; previous_lap_s: number; predicted_delta_s: number; predicted_lap_s: number; typical_error_s: number;
  interval_note: string; actual_lap_s: number | null; top_factors: { feature: string; value: number | null; shap_s: number }[];
}
export interface CvScore { mae_delta_s: number; rmse_delta_s: number; mae_lap_time_s: number; n: number }
export interface ModelInfo {
  task: string; data: { sessions: number; rows: number; drivers: number; source: string }; validation: string; features: string[];
  cv: { previous_lap: CvScore; ridge: CvScore; xgboost: CvScore; by_compound: Record<string, { n: number; xgboost_mae_s: number; previous_lap_mae_s: number }>; improvement_over_previous_lap_mae_s: number };
  shap_mean_abs: Record<string, number>; limitations: string[];
}
export interface StrategyResult {
  model: { base_lap_s: number; fuel_s_per_lap: number; degradation_s_per_lap: Record<string, number>; degradation_se: Record<string, number | null>; compound_offset_s: Record<string, number>; clean_laps_per_compound: Record<string, number>; residual_std_s: number };
  pit_loss: { seconds: number; source: string }; total_laps: number; safety_car_lap: number | null;
  ranked: { stints: { compound: string; laps: number }[]; n_stops: number; total_s: number; pit_laps: number[]; delta_to_best_s: number }[];
  recommended: { stints: { compound: string; laps: number }[]; pit_laps: number[]; n_stops: number; total_s: number };
  one_stop_vs_two_stop_delta_s: number | null;
  sensitivity: { scenario: string; best_strategy: { compound: string; laps: number }[]; total_s: number; same_as_baseline_best: boolean }[];
  assumptions: string[]; confidence_note: string;
}
export interface Weather {
  session_id: number; summary: Record<string, any>; series: Record<string, (number | string | null)[]>;
  sensitivity: Record<string, any>; wet_vs_dry: Record<string, any>; source_note: string;
}
export interface AiAnswer {
  conversation_id: number; answer: string; mode: "llm" | "demo_router";
  grounding: { checked: number; unsupported_numbers: string[]; grounded: boolean };
  tool_calls: { name: string; args: Record<string, unknown>; ok: boolean; result: Record<string, unknown> }[];
}
export interface ReportItem { id: number; session_id: number | null; title: string; status: "pending" | "ready" | "failed" | "expired"; created_at: string | null; download_url: string | null; error: string | null }

export const api = {
  health: () => request<{ status: string; database: string }>("/health"),
  events: (year?: number) => request<{ total: number; items: EventItem[] }>(`/events${qs({ limit: 100, year })}`),
  session: (id: number) => request<SessionInfo>(`/sessions/${id}`),
  summary: (id: number) => request<Summary>(`/sessions/${id}/summary`),
  laps: (id: number, o: { driver?: string; clean_only?: boolean; limit?: number; offset?: number }) =>
    request<{ total: number; items: LapRow[] }>(`/sessions/${id}/laps${qs(o)}`),
  telemetry: (id: number, driver: string, lap: number) => request<LapTelemetry>(`/telemetry/${id}${qs({ driver, lap })}`),
  upload: (file: File, label: string) => {
    const f = new FormData();
    f.append("file", file);
    f.append("label", label);
    return request<{ session_id: number; driver: string; laps: number[]; lap_times_s: Record<string, number>; cleaning_reports: Record<string, any> }>("/telemetry/upload", { method: "POST", body: f });
  },
  compareLaps: (a: { session_id: number; driver: string; lap: number }, b: { session_id: number; driver: string; lap: number }) =>
    post<CompareLaps>("/analysis/compare-laps", { a, b }),
  compareDrivers: (session_id: number, driver_a: string, driver_b: string) =>
    post<DriverCompare>("/analysis/compare-drivers", { session_id, driver_a, driver_b, include_telemetry: true }),
  tyres: (id: number, driver?: string) => request<{ stints: StintDeg[]; method: string }>(`/analysis/tyre-degradation${qs({ session_id: id, driver })}`),
  modelInfo: () => request<ModelInfo>("/predict/model-info"),
  predict: (session_id: number, driver: string, lap: number) => post<Prediction>("/predict/next-lap", { session_id, driver, lap }),
  strategy: (body: { session_id: number; total_laps?: number; pit_loss_s?: number; safety_car_lap?: number; max_stops?: number }) => post<StrategyResult>("/strategy/simulate", body),
  weather: (id: number) => request<Weather>(`/weather/${id}`),
  aiStatus: () => request<{ mode: string; provider: string | null; tools: string[]; note: string }>("/ai/status"),
  ask: (session_id: number, question: string, conversation_id?: number) => post<AiAnswer>("/ai/ask", { session_id, question, conversation_id }),
  reports: (session_id?: number) => request<{ items: ReportItem[] }>(`/reports${qs({ session_id })}`),
  report: (id: number) => request<ReportItem>(`/reports/${id}`),
  createReport: (body: { session_id: number; title?: string; driver_a?: string; driver_b?: string }) => post<ReportItem>("/reports", body),
  reportUrl: (id: number) => `${API}/reports/${id}/download`,
};
