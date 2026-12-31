const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export class TelemetryApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "TelemetryApiError";
    this.status = status;
    this.detail = detail;
  }
}

async function telemetryRequest<T>(path: string, token: string): Promise<T> {
  if (!token) {
    throw new TelemetryApiError(401, "Operator key required in memory.");
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    method: "GET",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
    },
    cache: "no-store",
  });

  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const errBody = await res.json();
      if (errBody?.detail) {
        detail =
          typeof errBody.detail === "string"
            ? errBody.detail
            : JSON.stringify(errBody.detail);
      }
    } catch {
      // ignore parse errors
    }
    throw new TelemetryApiError(res.status, detail);
  }

  return (await res.json()) as T;
}

export interface FleetDevice {
  device_id: string;
  session_id: string;
  source: string;
  origin: string;
  interval_ms: number;
  state: string;
  last_contact_ms: number | null;
  last_heartbeat_ms: number | null;
  last_usable_ms: number | null;
  heartbeat_overdue: boolean;
  data_stale: boolean;
  next_sequence: number;
  buffered: number;
  missing: number;
}

export interface FleetSnapshot {
  source: string;
  is_simulated: boolean;
  as_of_ms: number;
  devices: FleetDevice[];
  queued: number;
  counts: Record<string, number>;
}

export interface MeasurementItem {
  kind: "reading" | "gap";
  source_id: number;
  first_seq: number;
  last_seq: number;
  start_ms: number;
  end_ms: number;
  flags: string[];
  missing?: number;
  timestamp_ms?: number;
  effective_ms?: number;
  received_ms?: number;
  packet_sha256?: string;
  values?: Record<string, number | null>;
  units?: Record<string, string>;
  mean_active_kw?: number | null;
  voltage?: { delta: number | null; percent: number | null; status: string };
  frequency?: { delta: number | null; percent: number | null; status: string };
}

export interface DiagnosticEventItem {
  id: number;
  device: string;
  kind: string;
  hypothesis: string | null;
  start_ms: number;
  end_ms: number;
  status: string;
  severity: string;
  first_report: number;
  last_report: number;
  closed_by: number | null;
}

export interface DiagnosticAlertItem {
  id: number;
  device: string;
  hypothesis: string;
  state: string;
  severity: string;
  opened_ms: number;
  active_since_ms: number;
  last_seen_ms: number;
  hits: number;
  first_report: number;
  last_report: number;
  recovered_ms: number | null;
  recovery_report: number | null;
}

export interface InvestigationSummaryItem {
  id: number;
  start_ms: number;
  end_ms: number;
  quality: string;
  outcome: string;
}

export interface InvestigationDetail {
  id: number;
  device_id: string;
  session_id: string;
  source: string;
  origin: string;
  interval_ms: number;
  is_simulated: boolean;
  slot: {
    start_ms: number;
    end_ms: number;
    evidence_start_ms: number;
    slots: number;
    expected: number;
    usable_times: number;
    quality: string;
    issues: string[];
    values: Record<string, number>;
    trace: string;
    screens: string[];
  };
  case: {
    scope: {
      source: string;
      run: string;
      equipment: string;
      provenance: string;
      start: string;
      end_exclusive: string;
      is_simulated: boolean;
    };
    outcome: string;
    limitations: string[];
    measurements: Record<string, { value: number | boolean | null; unit: string }>;
    hypotheses: Array<{
      hypothesis: string;
      rank: number | null;
      severity: string;
      supporting_evidence: string[];
      contradictory_evidence: string[];
      missing_measurements: string[];
      alternative_explanations: string[];
      engineering_verification: string;
      strength: {
        family: string;
        basis: string;
        persistence_minutes: number | null;
        uncertainty: string;
        band: string;
        points: number;
      };
    }>;
    verification: Array<{
      priority: number;
      action: string;
      hypotheses: string[];
    }>;
  };
  report: string;
}

export interface DiagnosticPage<T> {
  device_id: string;
  session_id: string;
  source: string;
  origin: string;
  interval_ms: number;
  is_simulated: boolean;
  progress: {
    cursor: number;
    pending_journal_events: number;
    as_of_ms: number;
  };
  items: T[];
  next_after: number;
}

export const telemetryApi = {
  getFleet: (token: string) =>
    telemetryRequest<FleetSnapshot>("/api/v1/telemetry/simulated/devices", token),

  getMeasurements: (token: string, deviceId: string, after = 0, limit = 25) =>
    telemetryRequest<DiagnosticPage<MeasurementItem>>(
      `/api/v1/telemetry/simulated/devices/${encodeURIComponent(deviceId)}/measurements?after=${after}&limit=${limit}`,
      token
    ),

  getDiagnosticEvents: (token: string, deviceId: string, after = 0, limit = 25) =>
    telemetryRequest<DiagnosticPage<DiagnosticEventItem>>(
      `/api/v1/telemetry/simulated/devices/${encodeURIComponent(deviceId)}/diagnostic-events?after=${after}&limit=${limit}`,
      token
    ),

  getAlerts: (token: string, deviceId: string, after = 0, limit = 25) =>
    telemetryRequest<DiagnosticPage<DiagnosticAlertItem>>(
      `/api/v1/telemetry/simulated/devices/${encodeURIComponent(deviceId)}/alerts?after=${after}&limit=${limit}`,
      token
    ),

  getInvestigations: (token: string, deviceId: string, after = 0, limit = 25) =>
    telemetryRequest<DiagnosticPage<InvestigationSummaryItem>>(
      `/api/v1/telemetry/simulated/devices/${encodeURIComponent(deviceId)}/investigations?after=${after}&limit=${limit}`,
      token
    ),

  getInvestigationDetail: (token: string, deviceId: string, reportId: number) =>
    telemetryRequest<InvestigationDetail>(
      `/api/v1/telemetry/simulated/devices/${encodeURIComponent(deviceId)}/investigations/${reportId}`,
      token
    ),
};
