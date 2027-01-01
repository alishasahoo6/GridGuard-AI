import { localOrigin } from "./research";

// Private reads must never follow the configurable operational API target.
const API_BASE_URL = "http://127.0.0.1:8000";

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
  if (!localOrigin(window.location.origin)) {
    throw new TelemetryApiError(403, "Open the local dashboard on port 3000.");
  }
  if (!token) {
    throw new TelemetryApiError(401, "Operator key required in memory.");
  }

  const res = await fetch(`${API_BASE_URL}${path}`, {
    method: "GET",
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
    credentials: "omit",
    redirect: "error",
    referrerPolicy: "no-referrer",
    signal: AbortSignal.timeout(15000),
  }).catch(() => {
    throw new TelemetryApiError(503, "Cannot reach the local telemetry API.");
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

  const data = JSON.parse(await res.text(), (name, value) => {
    if (typeof value === "number" && /^(id|source_id|alert_id|cursor|next_after|closed_by|.*_report)$/.test(name)
        && !Number.isSafeInteger(value)) {
      throw new Error("Telemetry identifier exceeds the supported range.");
    }
    return value;
  });
  if (data.is_simulated !== true || data.source !== "simulated_stream_meter") {
    throw new Error("Expected simulated AC telemetry.");
  }
  return data as T;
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

export interface TransitionItem {
  alert_id: number;
  source_id: number;
  at_ms: number;
  state: string;
  severity: string;
}

export interface JournalEventItem {
  id: number;
  device: string;
  kind: string;
  first_seq: number;
  last_seq: number;
  received_ms: number | null;
  effective_ms: number;
  finalized_ms: number;
  flags: string[];
  timestamp_ms?: number;
  clock_error_ms?: number | null;
}

export interface RawEventsPage {
  device_id: string;
  session_id: string;
  source: string;
  origin: string;
  interval_ms: number;
  is_simulated: boolean;
  events: JournalEventItem[];
  next_after: number;
}

type Identity = Pick<FleetDevice, "device_id" | "session_id" | "source" | "origin" | "interval_ms">;

export function checkIdentity(expected: Identity, actual: Identity) {
  if (actual.device_id !== expected.device_id || actual.session_id !== expected.session_id ||
      actual.origin !== expected.origin || actual.source !== expected.source ||
      actual.interval_ms !== expected.interval_ms) {
    throw new Error("Meter or session changed. Refresh the fleet.");
  }
}

// Mutable episodes must be read from the beginning on every refresh.
export async function readPages<T>(
  device: Identity, read: (after: number, limit: number) => Promise<DiagnosticPage<T>>,
) {
  const rows: T[] = [];
  let after = 0;
  while (true) {
    const page = await read(after, 100);
    checkIdentity(device, page);
    rows.push(...page.items);
    if (page.items.length < 100) return rows;
    if (page.next_after <= after) throw new Error("Telemetry cursor did not advance.");
    after = page.next_after;
  }
}

export const telemetryApi = {
  getFleet: (token: string) =>
    telemetryRequest<FleetSnapshot>("/api/v1/telemetry/simulated/devices", token),

  getEvents: (token: string, deviceId: string, after = 0, limit = 50) =>
    telemetryRequest<RawEventsPage>(
      `/api/v1/telemetry/simulated/devices/${encodeURIComponent(deviceId)}/events?after=${after}&limit=${limit}`,
      token
    ),

  getMeasurements: (token: string, deviceId: string, after = 0, limit = 25) =>
    telemetryRequest<DiagnosticPage<MeasurementItem>>(
      `/api/v1/telemetry/simulated/devices/${encodeURIComponent(deviceId)}/measurements?after=${after}&limit=${limit}`,
      token
    ),

  /** The journal cursor includes other devices and heartbeats. Widen sparse windows before paging forward. */
  getLatestMeasurements: async (token: string, deviceId: string, windowSize = 100) => {
    const probe = await telemetryApi.getMeasurements(token, deviceId, 0, 1);
    if (!probe.items.length) return probe;
    const cursor = probe.progress.cursor;
    let stride = windowSize * 6;
    let after: number;
    let page: DiagnosticPage<MeasurementItem>;
    do {
      after = Math.max(0, cursor - stride);
      page = await telemetryApi.getMeasurements(token, deviceId, after, 100);
      checkIdentity(probe, page);
      stride *= 2;
    } while (after > 0 && page.items.length < windowSize && page.items.length < 100);
    let collected = page.items;
    while (page.items.length === 100 && page.next_after < cursor) {
      if (page.next_after <= after) throw new Error("Measurement cursor did not advance.");
      after = page.next_after;
      page = await telemetryApi.getMeasurements(token, deviceId, after, 100);
      checkIdentity(probe, page);
      collected = collected.slice(-windowSize).concat(page.items);
    }
    return {
      ...page,
      items: collected.slice(-windowSize),
    };
  },

  getDiagnosticEvents: (token: string, deviceId: string, after = 0, limit = 25) =>
    telemetryRequest<DiagnosticPage<DiagnosticEventItem>>(
      `/api/v1/telemetry/simulated/devices/${encodeURIComponent(deviceId)}/diagnostic-events?after=${after}&limit=${limit}`,
      token
    ),

  getAlerts: (token: string, deviceId: string, after = 0, limit = 25, state?: string) => {
    const qs = new URLSearchParams({ after: String(after), limit: String(limit) });
    if (state) qs.set("state", state);
    return telemetryRequest<DiagnosticPage<DiagnosticAlertItem>>(
      `/api/v1/telemetry/simulated/devices/${encodeURIComponent(deviceId)}/alerts?${qs.toString()}`,
      token
    );
  },

  getAlertTransitions: (token: string, deviceId: string, alertId: number, after = 0, limit = 25) =>
    telemetryRequest<DiagnosticPage<TransitionItem>>(
      `/api/v1/telemetry/simulated/devices/${encodeURIComponent(deviceId)}/alerts/${alertId}/transitions?after=${after}&limit=${limit}`,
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

export async function readSnapshot(token: string, selectedId = "", windowSize = 100) {
  const fleet = await telemetryApi.getFleet(token);
  const device = fleet.devices.find(d => d.device_id === selectedId) ?? fleet.devices[0];
  if (!device) return { fleet, device, measurements: [], episodes: [], alerts: [], investigations: [], pending: 0 };
  const id = device.device_id;
  const [page, episodes, alerts, investigations] = await Promise.all([
    telemetryApi.getLatestMeasurements(token, id, windowSize),
    readPages(device, (after, limit) => telemetryApi.getDiagnosticEvents(token, id, after, limit)),
    readPages(device, (after, limit) => telemetryApi.getAlerts(token, id, after, limit)),
    readPages(device, (after, limit) => telemetryApi.getInvestigations(token, id, after, limit)),
  ]);
  checkIdentity(device, page);
  return {
    fleet, device, measurements: page.items, episodes: episodes.reverse(), alerts: alerts.reverse(),
    investigations: investigations.reverse(), pending: page.progress.pending_journal_events,
  };
}

export type TelemetrySnapshot = Awaited<ReturnType<typeof readSnapshot>>;
