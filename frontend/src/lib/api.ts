const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
  });

  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const errBody = await res.json();
      if (errBody?.detail) {
        detail = typeof errBody.detail === "string" ? errBody.detail : JSON.stringify(errBody.detail);
      }
    } catch {
      // ignore parse errors
    }
    throw new ApiError(res.status, detail);
  }

  return (await res.json()) as T;
}

export interface HealthResponse {
  status: string;
  app_name: string;
  app_version: string;
  environment: string;
}

export interface ConsumerRankingItem {
  consumer_id: string;
  source_dataset?: string | null;
  anomaly_score: number;
  anomaly_rank?: number | null;
  anomaly_severity?: string | null;
  review_priority?: string | null;
  candidate_label?: number | null;
  candidate_label_agreement?: string | null;
  mean_consumption?: number | null;
  valid_days_count?: number | null;
}

export interface ConsumerRankingsResponse {
  disclosure: string;
  total_count: number;
  global_total_count: number;
  priority_counts: Record<string, number>;
  global_priority_counts: Record<string, number>;
  items: ConsumerRankingItem[];
}

export interface ConsumerProfileResponse {
  disclosure: string;
  consumer_id: string;
  in_evaluated_cohort: boolean;
  cohort_status: string;
  source_dataset?: string | null;
  mean_consumption?: number | null;
  median_consumption?: number | null;
  valid_days_count?: number | null;
  missing_reading_ratio?: number | null;
}

export interface TimeSeriesPoint {
  timestamp: string;
  consumption_value: number | null;
  data_quality_flags?: string | null;
}

export interface ConsumerTimeSeriesResponse {
  disclosure: string;
  consumer_id: string;
  total_points: number;
  mean_baseline?: number | null;
  points: TimeSeriesPoint[];
}

export interface InvestigationReportData {
  report_id: string;
  consumer_id: string;
  source_dataset: string;
  observation_window: string;
  evaluation_timestamp: string;
  anomaly_score: number;
  anomaly_severity: string;
  candidate_label: number | null;
  candidate_label_agreement: string;
  actual_vs_baseline_summary: Record<string, unknown>;
  contributing_features: Array<Record<string, unknown>>;
  data_quality_warnings: string[];
  observed_facts: string[];
  competing_hypotheses: string[];
  contradicting_evidence: string[];
  probable_cause: string;
  cause_confidence: string;
  cause_confidence_explanation: string;
  inspection_priority: string;
  priority_score: number;
  priority_rationale: string;
  recommended_diagnostic_action: string;
  report_version?: string;
}

export interface InvestigationResponse {
  disclosure: string;
  report: InvestigationReportData;
  pdf_path?: string | null;
  pdf_filename?: string | null;
}

export interface TopologyMeterNode {
  consumer_id: string;
  total_kwh: number;
  has_readings: boolean;
}

export interface TopologyTransformerNode {
  transformer: {
    transformer_id: string;
    feeder_id: string;
    substation_id?: string;
    rated_capacity_kva: number;
    consumer_ids: string[];
  };
  simulated_input_kwh: number;
  window_start: string;
  window_end: string;
  reconciliation: Record<string, unknown>;
  meters: TopologyMeterNode[];
}

export interface TopologyResponse {
  disclosure: string;
  simulation_notice: string;
  topology: {
    feeder_id: string;
    transformer_count: number;
    transformers: TopologyTransformerNode[];
  };
}

export interface ReconcileRequest {
  transformer_id?: string;
  feeder_id?: string;
  num_meters?: number;
  input_energy_kwh: number;
  technical_loss_method?: string;
  technical_loss_rate?: number;
  seed?: number;
}

export interface ReconcileResponse {
  disclosure: string;
  simulation_notice: string;
  reconciliation: Record<string, unknown>;
}

export interface StreamSimulateRequest {
  num_meters?: number;
  num_steps?: number;
  scenario?: string;
  target_meter_id?: string | null;
  severity?: number;
  seed?: number;
}

export interface StreamingAssessmentItem {
  consumer_id: string;
  timestamp: string;
  consumption_value: number | null;
  window_size: number;
  valid_days_in_window: number;
  anomaly_score: number;
  review_priority: string;
  priority_score: number;
  probable_cause: string;
  cause_confidence: string;
  contributing_signals: string[];
  data_quality_warnings: string[];
  latency_ms: number;
  is_simulated: boolean;
}

export interface StreamAlertItem {
  alert_id: string;
  timestamp: string;
  consumer_id: string;
  severity: string;
  category: string;
  anomaly_score: number;
  title: string;
  summary: string;
  evidence: string[];
  recommended_action: string;
  is_suppressed: boolean;
  is_simulated: boolean;
}

export interface StreamSimulateResponse {
  disclosure: string;
  simulation_notice: string;
  readings_processed: number;
  injection_start_step?: number | null;
  assessments: StreamingAssessmentItem[];
  alerts_triggered: StreamAlertItem[];
}

export interface ModelMetricsBlock {
  threshold_used: number;
  total_evaluated: number;
  actual_positives: number;
  actual_negatives: number;
  predicted_positives: number;
  predicted_negatives: number;
  precision: number;
  recall: number;
  f1_score: number;
  roc_auc: number;
  pr_auc: number;
  confusion_matrix: {
    true_negatives: number;
    false_positives: number;
    false_negatives: number;
    true_positives: number;
  };
}

export interface ModelBenchmarkResponse {
  disclosure: string;
  evaluation_results: {
    execution_timestamp: string;
    random_state: number;
    split_summary: Record<string, number>;
    models: Record<
      string,
      {
        version: string;
        val_optimal_threshold: number;
        val_f1_score: number;
        test_metrics: ModelMetricsBlock;
        transfer_metrics_dataset_b: ModelMetricsBlock;
      }
    >;
  };
  curves: {
    available: boolean;
    reason?: string;
    provenance?: string;
    cohort?: string;
    sample_count?: number;
    roc_auc?: number;
    average_precision?: number;
    trapezoidal_pr_auc?: number;
    pr_auc?: number;
    roc_points?: Array<{ fpr: number; tpr: number }>;
    pr_points?: Array<{ recall: number; precision: number }>;
  };
}

export interface FalsePositiveResponse {
  disclosure: string;
  false_positive_analysis: {
    threshold_used: number;
    total_evaluated: number;
    confusion_counts: {
      true_positives: number;
      false_positives: number;
      true_negatives: number;
      false_negatives: number;
    };
    false_positive_rate: number;
    precision: number;
    recall: number;
    f1_score: number;
    driver_breakdown: Record<string, { count: number; percentage: number }>;
    segment_distributions: Record<
      string,
      Record<string, { median: number; iqr: number; mean: number }>
    >;
    threshold_sensitivity: Array<{
      threshold: number;
      precision: number;
      recall: number;
      f1_score: number;
      false_positive_rate: number;
      fp_count: number;
      tp_count: number;
    }>;
  };
}

export interface DataHealthResponse {
  dataset_inspection: Record<string, Record<string, unknown>>;
  dataset_compatibility: Record<string, unknown>;
  data_quality_report: Array<Record<string, unknown>> | Record<string, unknown>;
  quarantined_records: Array<Record<string, unknown>>;
}

export interface ReportFileItem {
  filename: string;
  category: string;
  format: string;
  size_bytes: number;
  modified_at: string;
}

export interface ReportsListResponse {
  total_count: number;
  reports: ReportFileItem[];
}

export const gridGuardApi = {
  health: () => request<HealthResponse>("/api/v1/health"),
  getConsumerRankings: (opts?: {
    limit?: number;
    offset?: number;
    sourceDataset?: string;
    search?: string;
    priority?: string;
  }) => {
    const params = new URLSearchParams({
      limit: String(opts?.limit ?? 20),
      offset: String(opts?.offset ?? 0),
    });
    if (opts?.sourceDataset) params.set("source_dataset", opts.sourceDataset);
    if (opts?.search) params.set("search", opts.search);
    if (opts?.priority) params.set("priority", opts.priority);
    return request<ConsumerRankingsResponse>(`/api/v1/consumers/rankings?${params.toString()}`);
  },
  getConsumerTimeSeries: (consumerId: string, maxPoints = 365) =>
    request<ConsumerTimeSeriesResponse>(
      `/api/v1/consumers/${encodeURIComponent(consumerId)}/timeseries?max_points=${maxPoints}`
    ),
  getConsumerProfile: (consumerId: string) =>
    request<ConsumerProfileResponse>(
      `/api/v1/consumers/${encodeURIComponent(consumerId)}/profile`
    ),
  createInvestigation: (consumerId: string, includePdfExport = false) =>
    request<InvestigationResponse>(`/api/v1/consumers/${encodeURIComponent(consumerId)}/investigation`, {
      method: "POST",
      body: JSON.stringify({ include_pdf_export: includePdfExport }),
    }),
  getTopology: (maxMetersPerTransformer = 15) =>
    request<TopologyResponse>(
      `/api/v1/accounting/topology?max_meters_per_transformer=${maxMetersPerTransformer}`
    ),
  reconcileEnergy: (payload: ReconcileRequest) =>
    request<ReconcileResponse>("/api/v1/accounting/reconcile", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  simulateStream: (payload: StreamSimulateRequest) =>
    request<StreamSimulateResponse>("/api/v1/streaming/simulate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getModelBenchmark: () => request<ModelBenchmarkResponse>("/api/v1/models/benchmark"),
  getFalsePositives: () => request<FalsePositiveResponse>("/api/v1/models/false-positives"),
  getDataHealth: () => request<DataHealthResponse>("/api/v1/governance/data-health"),
  listReports: (search?: string) => {
    const qs = search ? `?search=${encodeURIComponent(search)}` : "";
    return request<ReportsListResponse>(`/api/v1/governance/reports${qs}`);
  },
  getReportPreview: async (filename: string): Promise<string> => {
    const res = await fetch(
      `${API_BASE_URL}/api/v1/governance/reports/${encodeURIComponent(filename)}/preview`,
      { cache: "no-store" }
    );
    if (!res.ok) {
      throw new ApiError(res.status, `Preview failed (HTTP ${res.status})`);
    }
    return await res.text();
  },
  getReportDownloadUrl: (filename: string, inline = false) =>
    `${API_BASE_URL}/api/v1/governance/reports/${encodeURIComponent(filename)}${inline ? "?inline=true" : ""}`,
};
