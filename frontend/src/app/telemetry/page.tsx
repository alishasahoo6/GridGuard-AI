"use client";

import React, { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Cpu,
  Gauge,
  Radio,
  RefreshCw,
  ShieldAlert,
  Zap,
} from "lucide-react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  checkIdentity,
  readPages,
  type FleetDevice,
  type InvestigationDetail,
  type TelemetrySnapshot,
  telemetryApi,
  TelemetryApiError,
  type TransitionItem,
} from "@/lib/telemetryApi";
import { useTelemetrySnapshot } from "@/lib/useTelemetrySnapshot";
import { useOperatorAuth } from "@/components/layout/OperatorAuthContext";
import { OperatorKeyBar } from "@/components/layout/OperatorKeyBar";
import { KpiCard } from "@/components/ui/KpiCard";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ChartContainer } from "@/components/ui/ChartContainer";
import { StatePanel } from "@/components/ui/StatePanel";

type TabId = "telemetry" | "power-quality" | "diagnostics" | "investigations" | "mqtt";

function formatUtc(ms: number | null | undefined): string {
  if (typeof ms !== "number" || !Number.isFinite(ms)) return "—";
  return new Date(ms).toISOString().replace("T", " ").slice(0, 19) + " UTC";
}

export default function LiveTelemetryPage() {
  const { token } = useOperatorAuth();
  const [tab, setTab] = useState<TabId>("telemetry");
  const [autoRefresh, setAutoRefresh] = useState(false);
  const {
    snapshot, loading, stale, error, refresh: triggerRefresh, selectDevice,
  } = useTelemetrySnapshot(100, autoRefresh);
  const { fleet, device: activeDevice, measurements = [], alerts = [], episodes = [] } = snapshot ?? {};

  const chartData = measurements.map((m) => ({
    seq: m.first_seq,
    kind: m.kind,
    voltage: m.kind === "reading" ? (m.values?.voltage ?? null) : null,
    current: m.kind === "reading" ? (m.values?.current ?? null) : null,
    frequency: m.kind === "reading" ? (m.values?.frequency ?? null) : null,
    kw: m.kind === "reading" ? (m.mean_active_kw ?? null) : null,
  }));

  const readingsOnly = measurements.filter((m) => m.kind === "reading");
  const gapSlots = measurements.filter((m) => m.kind === "gap");

  return (
    <div className="space-y-4">
      <div className="gg-banner-cyan flex flex-wrap items-center justify-between gap-2 rounded-lg px-3.5 py-2 text-[11px]">
        <span>
          <strong>SIMULATED AC TELEMETRY:</strong> Source <code className="font-mono-telemetry">simulated_stream_meter</code> · Origin <code className="font-mono-telemetry">{activeDevice?.origin ?? "—"}</code>. Missing channels and gaps remain unavailable (never substituted with zeros).
        </span>
        <div className="flex items-center gap-2">
          {stale && <StatusBadge label="Stale Snapshot" status="warning" />}
          <StatusBadge label="Simulated" status="info" />
        </div>
      </div>

      <OperatorKeyBar />

      {stale && error && (
        <div role="alert" className="gg-banner-amber flex flex-wrap items-center justify-between gap-2 rounded-lg px-3.5 py-2 text-xs">
          <span>
            Connection interrupted — keeping previous readings and alerts visibly stale ({error}).
          </span>
          <button
            type="button"
            onClick={triggerRefresh}
            className="rounded border border-[var(--border-light)] bg-[var(--bg-surface)] px-2.5 py-1 text-[11px] font-medium text-[var(--text-primary)]"
          >
            Retry
          </button>
        </div>
      )}

      {!token ? (
        <StatePanel
          state="empty"
          title="Operator authentication required"
          message="Enter GRIDGUARD_RESEARCH_TOKEN above to inspect live simulated smart-meter telemetry, power quality, and fault investigations."
        />
      ) : !fleet && !error ? (
        <StatePanel state="loading" title="Loading simulated meters" />
      ) : error && !fleet ? (
        <StatePanel state="error" message={error} onRetry={triggerRefresh} />
      ) : (
        <>
          {/* Device & Polling Controls */}
          <div
            style={{ boxShadow: "var(--shadow-card)" }}
            className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3"
          >
            <div className="flex min-w-0 flex-wrap items-center gap-3">
              <div>
                <label
                  htmlFor="simulated-device-select"
                  className="block text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]"
                >
                  Simulated Device
                </label>
                <select
                  id="simulated-device-select"
                  value={activeDevice?.device_id ?? ""}
                  onChange={(e) => selectDevice(e.target.value)}
                  className="mt-1 max-w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-input)] px-2.5 py-1.5 font-mono-telemetry text-xs text-[var(--text-primary)]"
                >
                  {(fleet?.devices ?? []).map((d) => (
                    <option key={d.device_id} value={d.device_id}>
                      {d.device_id} ({d.state})
                    </option>
                  ))}
                </select>
              </div>
              {activeDevice && (
                <div className="flex flex-wrap items-center gap-2 pt-3">
                  <StatusBadge
                    label={stale ? "Last: " + activeDevice.state : activeDevice.state}
                    status={!stale && activeDevice.state === "online" ? "success" : "warning"}
                  />
                  <StatusBadge
                    label={stale ? "Heartbeat unknown" : activeDevice.heartbeat_overdue ? "Heartbeat Overdue" : "Heartbeat OK"}
                    status={stale ? "warning" : activeDevice.heartbeat_overdue ? "critical" : "success"}
                  />
                  <StatusBadge
                    label={stale || activeDevice.data_stale ? "Data Stale" : "Data Fresh"}
                    status={stale || activeDevice.data_stale ? "warning" : "info"}
                  />
                </div>
              )}
            </div>

            <div className="flex items-center gap-2">
              <label className="inline-flex items-center gap-1.5 text-xs text-[var(--text-secondary)]">
                <input
                  type="checkbox"
                  checked={autoRefresh}
                  onChange={(e) => setAutoRefresh(e.target.checked)}
                  className="accent-[var(--accent-cyan)]"
                />
                Auto-refresh ({Math.max(error ? 10 : 2, (activeDevice?.interval_ms ?? 0) / 1000)}s)
              </label>
              <button
                type="button"
                onClick={triggerRefresh}
                disabled={loading}
                className="inline-flex items-center gap-1 rounded border border-[var(--border-light)] bg-[var(--bg-elevated)] px-2.5 py-1.5 text-xs text-[var(--text-primary)] hover:border-[var(--accent-cyan)]"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
                Refresh
              </button>
            </div>
          </div>

          {!activeDevice && <StatePanel state="empty" title="No simulated meters registered" message="Start the local simulated fleet, then refresh." />}
          {activeDevice && (
            <p className="wrap-anywhere font-mono-telemetry text-[11px] text-[var(--text-secondary)]">
              Session {activeDevice.session_id} · {activeDevice.interval_ms} ms · Snapshot {formatUtc(fleet?.as_of_ms)}
              {" "}· {snapshot?.pending} journal events pending
            </p>
          )}

          {/* Device KPIs */}
          {activeDevice && (
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <KpiCard
                label="Next Sequence"
                value={activeDevice.next_sequence}
                accent="cyan"
                icon={<Radio className="h-3.5 w-3.5" />}
                subtext={`Interval: ${activeDevice.interval_ms} ms`}
              />
              <KpiCard
                label="Buffered Readings"
                value={activeDevice.buffered}
                accent="blue"
                icon={<Activity className="h-3.5 w-3.5" />}
                subtext="Awaiting sequence order"
              />
              <KpiCard
                label="Missing / Gap Slots"
                value={activeDevice.missing}
                accent={activeDevice.missing > 0 ? "amber" : "green"}
                icon={<AlertTriangle className="h-3.5 w-3.5" />}
                subtext={`${gapSlots.length} gap record(s) in page`}
              />
              <KpiCard
                label="Active Alerts"
                value={alerts.filter((a) => a.state === "active").length}
                accent={alerts.some((a) => a.state === "active") ? "red" : "green"}
                icon={<ShieldAlert className="h-3.5 w-3.5" />}
                subtext={`${alerts.length} total · ${episodes.length} ${episodes.length === 1 ? "episode" : "episodes"}`}
              />
            </div>
          )}

          {/* Sub-navigation Tabs */}
          <div className="flex flex-wrap gap-2 border-b border-[var(--border-subtle)] pb-2">
            {(
              [
                ["telemetry", "Live Telemetry"],
                ["power-quality", "Power Quality"],
                ["diagnostics", "Episodes & Alerts"],
                ["investigations", "Fault Reasoning & Reports"],
                ["mqtt", "MQTT, IoT & ESP32 Status"],
              ] as const
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                onClick={() => setTab(id)}
                style={
                  tab === id
                    ? {
                        backgroundColor: "var(--badge-info-bg)",
                        borderColor: "var(--accent-cyan)",
                        color: "var(--accent-cyan)",
                      }
                    : undefined
                }
                className={`rounded-md border px-3 py-1.5 text-xs font-medium transition-colors ${
                  tab === id
                    ? ""
                    : "border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {tab === "telemetry" && (
            <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
              <div className="xl:col-span-6">
                <ChartContainer
                  title="Voltage (V) & Frequency (Hz)"
                  subtitle="Gaps remain disconnected (never interpolated as 0)"
                >
                  {!chartData.some(p => p.voltage !== null || p.frequency !== null) ? (
                    <StatePanel state="empty" title="No voltage or frequency available" />
                  ) : (
                    <div className="h-64 w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={chartData} margin={{ top: 8, right: 16, bottom: 20, left: 8 }}>
                          <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="3 3" />
                          <XAxis dataKey="seq" tick={{ fill: "var(--chart-tick)", fontSize: 10 }} stroke="var(--chart-axis)" />
                          <YAxis domain={["auto", "auto"]} yAxisId="v" tick={{ fill: "var(--accent-cyan)", fontSize: 10 }} stroke="var(--chart-axis)" width={46} />
                          <YAxis domain={["auto", "auto"]} yAxisId="hz" orientation="right" tick={{ fill: "var(--accent-green)", fontSize: 10 }} stroke="var(--chart-axis)" width={42} />
                          <Tooltip
                            contentStyle={{
                              backgroundColor: "var(--chart-tooltip-bg)",
                              borderColor: "var(--chart-tooltip-border)",
                              fontSize: "11px",
                              color: "var(--chart-tooltip-text)",
                            }}
                          />
                          <Legend wrapperStyle={{ fontSize: "11px", paddingTop: "8px" }} />
                          <Line yAxisId="v" type="linear" dataKey="voltage" name="Voltage (V)" stroke="var(--accent-cyan)" strokeWidth={1.8} dot={chartData.length < 3} connectNulls={false} isAnimationActive={false} />
                          <Line yAxisId="hz" type="linear" dataKey="frequency" name="Frequency (Hz)" stroke="var(--accent-green)" strokeWidth={1.8} dot={chartData.length < 3} connectNulls={false} isAnimationActive={false} />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  )}
                </ChartContainer>
              </div>

              <div className="xl:col-span-6">
                <ChartContainer
                  title="Current (A) & Mean Active Power (kW)"
                  subtitle="Mean active power = interval kWh / duration hours"
                >
                  {!chartData.some(p => p.current !== null || p.kw !== null) ? (
                    <StatePanel state="empty" title="No current or mean power available" />
                  ) : (
                    <div className="h-64 w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={chartData} margin={{ top: 8, right: 16, bottom: 20, left: 8 }}>
                          <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="3 3" />
                          <XAxis dataKey="seq" tick={{ fill: "var(--chart-tick)", fontSize: 10 }} stroke="var(--chart-axis)" />
                          <YAxis domain={["auto", "auto"]} yAxisId="a" tick={{ fill: "var(--accent-amber)", fontSize: 10 }} stroke="var(--chart-axis)" width={46} />
                          <YAxis domain={["auto", "auto"]} yAxisId="kw" orientation="right" tick={{ fill: "var(--accent-blue)", fontSize: 10 }} stroke="var(--chart-axis)" width={42} />
                          <Tooltip
                            contentStyle={{
                              backgroundColor: "var(--chart-tooltip-bg)",
                              borderColor: "var(--chart-tooltip-border)",
                              fontSize: "11px",
                              color: "var(--chart-tooltip-text)",
                            }}
                          />
                          <Legend wrapperStyle={{ fontSize: "11px", paddingTop: "8px" }} />
                          <Line yAxisId="a" type="linear" dataKey="current" name="Current (A)" stroke="var(--accent-amber)" strokeWidth={1.8} dot={chartData.length < 3} connectNulls={false} isAnimationActive={false} />
                          <Line yAxisId="kw" type="linear" dataKey="kw" name="Mean Active Power (kW)" stroke="var(--accent-blue)" strokeWidth={1.8} dot={chartData.length < 3} connectNulls={false} isAnimationActive={false} />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  )}
                </ChartContainer>
              </div>
            </div>
          )}

          {tab === "power-quality" && (
            <ChartContainer
              title="Power Quality Deviations & Missing Slots"
              subtitle="Server-computed voltage/frequency deviations against nominal baselines (no client fabrication)"
            >
              {measurements.length === 0 ? (
                <StatePanel state="empty" title="No power-quality records available" />
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full border-collapse text-left text-xs">
                    <thead>
                      <tr
                        style={{ backgroundColor: "var(--bg-table-head)" }}
                        className="border-b border-[var(--border-subtle)] text-[10px] font-semibold uppercase tracking-wider text-[var(--text-secondary)]"
                      >
                        <th className="px-3 py-2">Seq</th>
                        <th className="px-3 py-2">Kind</th>
                        <th className="px-3 py-2 text-right">Voltage (V)</th>
                        <th className="px-3 py-2">V Status</th>
                        <th className="px-3 py-2 text-right">Freq (Hz)</th>
                        <th className="px-3 py-2">F Status</th>
                        <th className="px-3 py-2 text-right">Current (A)</th>
                        <th className="px-3 py-2 text-right">Energy (kWh)</th>
                        <th className="px-3 py-2 text-right">Mean kW</th>
                        <th className="px-3 py-2">Flags</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border-subtle)] font-mono-telemetry">
                      {measurements.slice(-25).reverse().map((m) => (
                        <tr key={`${m.kind}-${m.source_id}`}>
                          <td className="px-3 py-2 text-[var(--text-primary)]">{m.first_seq}{m.last_seq !== m.first_seq && `–${m.last_seq}`}</td>
                          <td className="px-3 py-2">
                            <StatusBadge label={m.kind} status={m.kind === "gap" ? "warning" : "info"} />
                          </td>
                          <td className="px-3 py-2 text-right text-[var(--text-primary)]">
                            {m.kind === "reading" && typeof m.values?.voltage === "number"
                              ? m.values.voltage.toFixed(2)
                              : "—"}
                          </td>
                          <td className="px-3 py-2">
                            {m.voltage ? (
                              <StatusBadge
                                label={m.voltage.status}
                                status={m.voltage.status === "within" ? "success" : "warning"}
                              />
                            ) : (
                              "—"
                            )}
                          </td>
                          <td className="px-3 py-2 text-right text-[var(--text-primary)]">
                            {m.kind === "reading" && typeof m.values?.frequency === "number"
                              ? m.values.frequency.toFixed(2)
                              : "—"}
                          </td>
                          <td className="px-3 py-2">
                            {m.frequency ? (
                              <StatusBadge
                                label={m.frequency.status}
                                status={m.frequency.status === "within" ? "success" : "warning"}
                              />
                            ) : (
                              "—"
                            )}
                          </td>
                          <td className="px-3 py-2 text-right">
                            {m.kind === "reading" ? m.values?.current?.toFixed(5) ?? "—" : "—"}
                          </td>
                          <td className="px-3 py-2 text-right">
                            {m.kind === "reading" ? m.values?.energy ?? "—" : "—"}
                          </td>
                          <td className="px-3 py-2 text-right text-[var(--text-secondary)]">
                            {m.kind === "reading" && typeof m.mean_active_kw === "number" ? m.mean_active_kw.toFixed(3) : "—"}
                          </td>
                          <td className="px-3 py-2 font-sans text-[11px] text-[var(--text-muted)]">
                            {m.flags.length ? m.flags.join(", ") : "—"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              <div className="mt-2.5 text-[11px] text-[var(--text-muted)]">
                Showing latest {Math.min(25, measurements.length)} of {readingsOnly.length} readings and {gapSlots.length} gap records.
              </div>
            </ChartContainer>
          )}

          {snapshot && activeDevice && (tab === "diagnostics" || tab === "investigations") && (
            <Diagnostics
              key={JSON.stringify([activeDevice.device_id, activeDevice.session_id, tab])}
              device={activeDevice}
              snapshot={snapshot}
              tab={tab}
            />
          )}

          {tab === "mqtt" && (
            <ChartContainer
              title="MQTT, IoT & ESP32 Firmware Status"
              subtitle="Phase 10.1–10.5 integration boundaries & known reliability limitations"
            >
              <div className="grid grid-cols-1 gap-3 text-xs md:grid-cols-3">
                <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3">
                  <div className="flex items-center gap-2 font-semibold text-[var(--accent-cyan)]">
                    <Zap className="h-4 w-4" /> Simulated AC Fleet
                  </div>
                  <p className="mt-1.5 text-[var(--text-secondary)]">
                    Publishes <code className="font-mono-telemetry">gridguard.telemetry.v1</code> over authenticated loopback MQTT (<code className="font-mono-telemetry">simulated_stream_meter</code>).
                  </p>
                </div>
                <div
                  style={{
                    backgroundColor: "var(--banner-amber-bg)",
                    borderColor: "var(--banner-amber-border)",
                  }}
                  className="rounded border p-3"
                >
                  <div className="flex items-center gap-2 font-semibold text-[var(--accent-amber)]">
                    <Cpu className="h-4 w-4" /> Physical ESP32 Hardware
                  </div>
                  <p className="mt-1.5 text-[var(--text-primary)]">
                    Status: <strong>Pending Physical Hardware</strong>. Firmware (Phase 10.4) targets DC bench validation; no DC measurement API is registered.
                  </p>
                </div>
                <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3">
                  <div className="flex items-center gap-2 font-semibold text-[var(--text-primary)]">
                    <Gauge className="h-4 w-4" /> Known IoT Limitations
                  </div>
                  <p className="mt-1.5 text-[var(--text-secondary)]">
                    Heartbeat freshness does not certify measurement freshness. Clock-error bounds (<code className="font-mono-telemetry">off_grid</code>, <code className="font-mono-telemetry">stale_on_release</code>) can withhold samples.
                  </p>
                </div>
              </div>
            </ChartContainer>
          )}
        </>
      )}
    </div>
  );
}

function Diagnostics({ device, snapshot, tab }: {
  device: FleetDevice;
  snapshot: TelemetrySnapshot;
  tab: "diagnostics" | "investigations";
}) {
  const { token, clearToken } = useOperatorAuth();
  const { alerts, episodes, investigations } = snapshot;
  const [reportId, setReportId] = useState<number>();
  const [alertId, setAlertId] = useState<number>();
  const [detail, setDetail] = useState<InvestigationDetail>();
  const [history, setHistory] = useState<{ id: number; rows: TransitionItem[] }>();
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const selectedDetail = detail?.id === reportId ? detail : undefined;
  const transitions = history?.id === alertId ? history?.rows : undefined;

  const { device_id, session_id, source, origin, interval_ms } = device;
  useEffect(() => {
    let active = true;
    async function load() {
      if (!token || (!reportId && !alertId)) return;
      setError("");
      const identity = { device_id, session_id, source, origin, interval_ms };
      try {
        if (reportId) {
          const report = await telemetryApi.getInvestigationDetail(token, device_id, reportId);
          checkIdentity(identity, report);
          if (report.id !== reportId || !report.case.scope.is_simulated) throw new Error("Report identity mismatch.");
          if (active) setDetail(report);
        } else if (alertId) {
          const rows = await readPages(identity, (after, limit) =>
            telemetryApi.getAlertTransitions(token, device_id, alertId, after, limit));
          if (active) setHistory({ id: alertId, rows });
        }
      } catch (err) {
        if (!active) return;
        if (err instanceof TelemetryApiError && err.status === 401) clearToken("Access expired. Enter the local key again.");
        else setError(err instanceof Error ? err.message : "Diagnostic detail unavailable");
      }
    }
    void load();
    return () => { active = false; };
  }, [token, clearToken, device_id, session_id, source, origin, interval_ms, reportId, alertId, attempt]);

  return (
    <>
      {error && <StatePanel state="error" message={error} onRetry={() => setAttempt(n => n + 1)} />}
      {tab === "diagnostics" && (
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          <ChartContainer title="Diagnostic Alerts" subtitle="Active, unverified, and recovered alerts">
            {alerts.length === 0 ? (
              <StatePanel state="empty" title="No alerts recorded" />
            ) : (
              <div className="space-y-2">
                {alerts.map((a) => (
                  <div key={a.id} className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-1.5">
                      <span className="font-semibold text-[var(--text-primary)]">{a.hypothesis}</span>
                      <div className="flex flex-wrap gap-1.5">
                        <StatusBadge label={a.severity} status={a.severity === "high" ? "critical" : "warning"} />
                        <StatusBadge label={a.state} status={a.state === "recovered" ? "success" : "info"} />
                      </div>
                    </div>
                    <div className="mt-1 flex flex-wrap items-center justify-between gap-2 font-mono-telemetry text-[11px] text-[var(--text-muted)]">
                      <span>Hits: {a.hits} · Report #{a.first_report} → #{a.last_report}</span>
                      <button
                        type="button"
                        onClick={() => setAlertId(a.id)}
                        className="font-sans text-[var(--accent-cyan)] hover:underline"
                      >
                        View transitions
                      </button>
                    </div>
                    {alertId === a.id && transitions && (
                      <ul className="mt-2 space-y-1 border-t border-[var(--border-subtle)] pt-2 font-mono-telemetry text-[10px] text-[var(--text-secondary)]">
                        {transitions.map((t) => (
                          <li key={`${t.alert_id}-${t.source_id}`}>
                            {formatUtc(t.at_ms)} · {t.state} ({t.severity})
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                ))}
              </div>
            )}
          </ChartContainer>

          <ChartContainer title="Screen Episodes" subtitle="180s window diagnostic episodes">
            {episodes.length === 0 ? (
              <StatePanel state="empty" title="No screen episodes recorded" />
            ) : (
              <div className="space-y-2">
                {episodes.map((ep) => (
                  <div key={ep.id} className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-[var(--text-primary)]">{ep.hypothesis ?? ep.kind}</span>
                      <StatusBadge label={ep.status} status={ep.status === "active" ? "warning" : "neutral"} />
                    </div>
                    <div className="mt-1 font-mono-telemetry text-[11px] text-[var(--text-muted)]">
                      Severity: {ep.severity} · Episode #{ep.id} · {formatUtc(ep.start_ms)}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </ChartContainer>
        </div>
      )}

      {tab === "investigations" && (
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
          <div className="xl:col-span-5">
            <ChartContainer title="Window Investigation Summaries" subtitle="Newest first · Select a report to inspect its evidence">
              {investigations.length === 0 ? (
                <StatePanel state="empty" title="No investigation summaries yet" />
              ) : (
                <div className="max-h-96 space-y-2 overflow-y-auto pr-1">
                  {investigations.map((inv) => (
                    <button
                      key={inv.id}
                      type="button"
                      onClick={() => setReportId(inv.id)}
                      aria-pressed={reportId === inv.id}
                      className="aria-pressed:border-[var(--accent-cyan)] flex w-full flex-wrap items-center justify-between gap-2 rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3 text-left text-xs transition-colors hover:border-[var(--accent-cyan)]"
                    >
                      <div>
                        <div className="font-mono-telemetry font-semibold text-[var(--accent-cyan)]">
                          Report #{inv.id}
                        </div>
                        <div className="font-mono-telemetry text-[10px] text-[var(--text-muted)]">
                          {formatUtc(inv.start_ms)}
                        </div>
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        <StatusBadge label={inv.quality} status={inv.quality === "complete" ? "success" : "warning"} />
                        <StatusBadge label={inv.outcome} status="info" />
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </ChartContainer>
          </div>
          <div className="xl:col-span-7">
            <ChartContainer title="Fault Reasoning & Engineering Report" subtitle="Hypotheses, limitations, and verification checks">
              {reportId && !selectedDetail && !error ? (
                <StatePanel state="loading" title="Loading investigation report" />
              ) : !selectedDetail ? (
                <StatePanel
                  state="empty"
                  title="Select an investigation summary"
                  message={
                    investigations.length > 0
                      ? "Choose a window summary from the list to inspect its diagnostic outcome, hypotheses, and verification steps."
                      : "No sealed 180s window summaries have been emitted for this meter yet."
                  }
                />
              ) : (
                <div className="space-y-3 text-xs">
                  <div className="flex flex-wrap gap-2">
                    <strong>Report #{selectedDetail.id}</strong>
                    <StatusBadge label={`Quality: ${selectedDetail.slot.quality}`} status="info" />
                    <StatusBadge label={`Outcome: ${selectedDetail.case.outcome}`} status="warning" />
                  </div>
                  <p>{formatUtc(selectedDetail.slot.start_ms)} – {formatUtc(selectedDetail.slot.end_ms)}</p>
                  <p>Usable readings {selectedDetail.slot.usable_times} / {selectedDetail.slot.expected}
                    {selectedDetail.slot.issues.length > 0 && ` · ${selectedDetail.slot.issues.join(", ")}`}
                  </p>
                  {selectedDetail.case.limitations.length > 0 && (
                    <div className="gg-banner-amber rounded p-2.5 text-[11px]">
                      {selectedDetail.case.limitations.join(" ")}
                    </div>
                  )}
                  {selectedDetail.case.hypotheses.map((h, i) => (
                    <div key={i} className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-[var(--text-primary)]">{h.hypothesis}</span>
                        <StatusBadge label={h.severity} status={h.severity === "high" ? "critical" : "warning"} />
                      </div>
                      <p className="mt-1 text-[var(--text-secondary)]">{h.engineering_verification}</p>
                      {h.alternative_explanations.length > 0 && (
                        <p className="mt-1 text-[11px] text-[var(--text-muted)]">
                          Alternatives: {h.alternative_explanations.join("; ")}
                        </p>
                      )}
                    </div>
                  ))}
                  <pre className="max-h-96 overflow-auto whitespace-pre-wrap break-words rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3 font-mono-telemetry text-[11px] text-[var(--text-secondary)]">
                    {selectedDetail.report}
                  </pre>
                </div>
              )}
            </ChartContainer>
          </div>
        </div>
      )}
    </>
  );
}
