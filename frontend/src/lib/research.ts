/** Subset of the frozen 7.9.v1 contract consumed by the local research lab. */
export const models = ["rocket", "clean", "robust"] as const;
export type Model = typeof models[number];
export type Days = 365 | 1035;
export type Track = `${"development" | "confirmation" | "historical"}_${Days}` | "external_365";
export const scenarioNames = {
  clean: "Intact history", recent7: "Recent 7 days", recent30: "Recent 30 days",
  recent60: "Recent 60 days", recent90: "Recent 90 days", early90: "Earlier 90 days",
};
export type Scenario = keyof typeof scenarioNames;
export const modelName: Record<Model, string> = {
  rocket: "MiniROCKET", clean: "Clean blend", robust: "Robust blend",
};
export const colors: Record<Model, string> = {rocket: "#60a5fa", clean: "#2dd4bf", robust: "#b49aff"};
export const metricNames = {ap: "AP", roc: "ROC-AUC", f1: "F1", precision: "Precision", recall: "Recall"};
export type Metric = keyof typeof metricNames;
export type Measure = number | null | undefined;

export interface Panel {
  track: Track;
  history_days: Days;
  stage: "development" | "final";
  proxy: "FLAG" | "CHK_STATE";
  source: string;
  scenarios: Scenario[];
}
export interface Population extends Panel {
  scored: number;
  positives: number;
  prevalence: number;
  decision: string;
  coverage: {source_rows: number; history_eligible: number; linked_excluded: number; fraction: number} | null;
}
export interface Fit {
  model: Model;
  phase: string;
  history_days: Days;
  training_folds: string;
  training_rows: number;
  threshold: number;
  cnn_arm: "stats" | "clean" | "augmented" | null;
  cnn_weight: number;
  rocket_weight: number;
  calibration: string;
  tree_sha256: string;
  cnn_sha256: string | null;
}
export interface Errors {
  n: number;
  positives: number;
  true_positives: number;
  false_positives: number;
  false_negatives: number;
  true_negatives: number;
  false_positive_rate: number | null;
  precision: number | null;
  recall: number | null;
  f1: number | null;
}
export interface Performance extends Errors {
  ap: number;
  roc: number;
  p50: number;
  p100: number;
  p500: number;
}
export interface Interval {
  metric: string; model: string; reference: string; estimate: number; low: number; high: number;
}
export interface Budget {
  model: Model; inspections: number; positives_found: number; other_flags: number;
  precision: number; recall: number; lift: number;
}
export interface Gap {
  model: Model; scenario: Scenario; mean_removed: number; mean_observed: number | null;
  unchanged: number | null; ap: number; ap_change: number; fp: number; fp_change: number;
  fn: number; alerts: number; fp35: number; p500: number;
}
export interface Check {
  track: Track; criterion: string; measure: string; actual: number;
  comparison: ">=" | ">" | "<="; limit: number; passed: boolean; panel_status: string;
}
export interface Report {
  schema_version: string;
  protocol_id: string;
  disclosure: string;
  artifacts: Record<string, string>;
  deployment_ready: boolean;
  automatic_enforcement: boolean;
  research_only: boolean;
  label_type: string;
}
export type Overview = Report & {panels: Population[]; limitations: string[]};
export type Policies = Report & {
  models: Record<Model, string>; fits: Fit[]; verified_input_count: number; python: string;
};
export type Scores = Report & {
  panel: Panel; scenario: Scenario;
  items: (Performance & {model: Model; alerts: number; fp35: number})[];
  intervals: Interval[];
};
export type Matched = Report & {
  panel: Panel;
  items: (Performance & {model: string; original_test: string; matched_n: number; matched_id_sha256: string})[];
  intervals: (Interval & {original_test: string})[];
};
export type Slices = Errors & {model: Model; subgroup: string; negatives: number};
export type Acceptance = Report & {
  checks: Check[]; limitations: string[];
  p500_feasibility: {track: Track; target: number; ceiling: number; observed: number; explanation: string};
};
export type Prediction = Report & {
  panel: Panel; scenario: Scenario; consumer_id: string; readings_removed: number;
  items: {fit: Fit; score: number; saved_flag: boolean; score_key: string}[];
};
export interface Reports {
  overview: Overview;
  models: Policies;
  metrics: Scores;
  comparisons: Matched;
  budgets: Report & {panel: Panel; scenario: Scenario; items: Budget[]};
  robustness: Report & {panel: Panel; items: Gap[]};
  subgroups: Report & {panel: Panel; scenario: Scenario; items: Slices[]};
  acceptance: Acceptance;
  predictions: Prediction;
}
export type Query =
  | {endpoint: "models" | "overview" | "acceptance"}
  | {endpoint: "robustness" | "comparisons"; track: Track}
  | {endpoint: "metrics" | "budgets" | "subgroups"; track: Track; scenario: Scenario}
  | {endpoint: "predictions"; track: Track; scenario: Scenario; id: string};

export const localOrigin = (origin: string) =>
  origin === "http://127.0.0.1:3000" || origin === "http://localhost:3000";
export const validId = (id: string) => /^[a-zA-Z0-9_-]{1,64}$/.test(id);

export class ResearchAuthError extends Error {}

export async function readResearch<Q extends Query>(
  query: Q, key: string, signal: AbortSignal, protocol?: string,
): Promise<Reports[Q["endpoint"]]> {
  if (!localOrigin(window.location.origin) || !key) throw new Error("Local access required.");
  // Keep research traffic on loopback, independent of the operational API target.
  const url = new URL(`http://127.0.0.1:8000/api/v1/research/${query.endpoint}`);
  if (query.endpoint === "predictions") {
    if (!validId(query.id)) throw new Error("Enter the exact saved consumer ID.");
    url.pathname += "/" + encodeURIComponent(query.id);
  }
  if ("track" in query) url.searchParams.set("track", query.track);
  if ("scenario" in query) url.searchParams.set("scenario", query.scenario);

  const response = await fetch(url, {
    headers: { Authorization: `Bearer ${key}` }, signal: AbortSignal.any([signal, AbortSignal.timeout(15000)]),
    cache: "no-store", credentials: "omit", referrerPolicy: "no-referrer", redirect: "error",
  }).catch(() => { throw new Error("Cannot reach the local research API. Check that it is running on port 8000."); });
  if (response.status === 401) throw new ResearchAuthError("The research key was rejected. Check the key and unlock again.");
  if (response.status === 403) throw new Error("Local access is disabled. Check the API key configuration and local address.");
  if (response.status === 404 && query.endpoint === "predictions")
    throw new Error("No saved prediction for this ID in the selected cohort and history.");
  if (response.status === 422) throw new Error("This selection is invalid for the research archive.");
  if (!response.ok) throw new Error("Research evidence unavailable. Check the local archive and its checksums.");

  const data: Reports[Q["endpoint"]] = await response.json();
  if (data.schema_version !== "7.9.v1" || !data.protocol_id || (protocol && protocol !== data.protocol_id)
      || !data.research_only || data.automatic_enforcement !== false || data.deployment_ready !== false
      || data.label_type !== "retrospective_proxy"
      || ("track" in query && (!("panel" in data) || data.panel.track !== query.track))
      || ("scenario" in query && (!("scenario" in data) || data.scenario !== query.scenario))
      || ("id" in query && (!("consumer_id" in data) || data.consumer_id !== query.id))) {
    throw new Error("The returned evidence does not match the requested frozen study.");
  }
  if (("items" in data && !data.items?.length) || ("panels" in data && !data.panels?.length)
      || ("checks" in data && !data.checks?.length)) throw new Error("No saved results are available for this view.");
  return data;
}

export function number(value: Measure, decimals = 0) {
  return typeof value === "number" && Number.isFinite(value)
    ? value.toLocaleString("en-US", {minimumFractionDigits: decimals, maximumFractionDigits: decimals})
    : "Unavailable";
}
export function percent(value: Measure, decimals = 1) {
  return typeof value === "number" && Number.isFinite(value) ? number(value * 100, decimals) + "%" : "Unavailable";
}
export function metric(value: Measure, name: Metric) {
  return name === "precision" || name === "recall" ? percent(value, 2) : number(value, 4);
}
export function switchHistory(panels: Population[], panel: Population, days: Days) {
  return panels.find(p => p.track === panel.track.replace(/_\d+$/, "_" + days))
    ?? panels.find(p => p.track === "confirmation_" + days);
}
