"use client";

import React, { useCallback, useEffect, useState } from "react";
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
  DiagnosticAlertItem,
  DiagnosticEventItem,
  FleetSnapshot,
  InvestigationDetail,
  InvestigationSummaryItem,
  MeasurementItem,
  telemetryApi,
  TelemetryApiError,
} from "@/lib/telemetryApi";
import { useOperatorAuth } from "@/components/layout/OperatorAuthContext";
import { OperatorKeyBar } from "@/components/layout/OperatorKeyBar";
import { KpiCard } from "@/components/ui/KpiCard";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ChartContainer } from "@/components/ui/ChartContainer";
import { StatePanel } from "@/components/ui/StatePanel";

type TabId = "telemetry" | "diagnostics" | "investigations" | "mqtt";

export default function LiveTelemetryPage() {
  const { token, clearToken } = useOperatorAuth();
  const [tab, setTab] = useState<TabId>("telemetry");
  const [fleet, setFleet] = useState<FleetSnapshot | null>(null);
  const [selectedDeviceId, setSelectedDeviceId] = useState<string>("");
  const [autoRefresh, setAutoRefresh] = useState<boolean>(false);

  const [measurements, setMeasurements] = useState<MeasurementItem[]>([]);
  const [episodes, setEpisodes] = useState<DiagnosticEventItem[]>([]);
  const [alerts, setAlerts] = useState<DiagnosticAlertItem[]>([]);
  const [investigations, setInvestigations] = useState<InvestigationSummaryItem[]>([]);
  const [selectedDetail, setSelectedDetail] = useState<InvestigationDetail | null>(null);

  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const fetchAll = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const f = await telemetryApi.getFleet(token);
      setFleet(f);
      const devId =
        selectedDeviceId && f.devices.some((d) => d.device_id === selectedDeviceId)
          ? selectedDeviceId
          : f.devices[0]?.device_id ?? "";
      if (devId !== selectedDeviceId) setSelectedDeviceId(devId);

      if (devId) {
        const [mRes, eRes, aRes, iRes] = await Promise.all([
          telemetryApi.getMeasurements(token, devId, 0, 50),
          telemetryApi.getDiagnosticEvents(token, devId, 0, 25),
          telemetryApi.getAlerts(token, devId, 0, 25),
          telemetryApi.getInvestigations(token, devId, 0, 25),
        ]);
        setMeasurements(mRes.items);
        setEpisodes(eRes.items);
        setAlerts(aRes.items);
        setInvestigations(iRes.items);
      }
    } catch (err) {
      if (err instanceof TelemetryApiError && err.status === 401) {
        clearToken();
      }
      setError(err instanceof Error ? err.message : "Failed to load telemetry");
    } finally {
      setLoading(false);
    }
  }, [token, selectedDeviceId, clearToken]);

  useEffect(() => {
    if (token) void fetchAll();
  }, [token, fetchAll]);

  useEffect(() => {
    if (!autoRefresh || !token) return;
    const id = setInterval(() => {
      void fetchAll();
    }, 2000);
    return () => clearInterval(id);
  }, [autoRefresh, token, fetchAll]);

  const openReportDetail = async (reportId: number) => {
    if (!token || !selectedDeviceId) return;
    try {
      const detail = await telemetryApi.getInvestigationDetail(
        token,
        selectedDeviceId,
        reportId
      );
      setSelectedDetail(detail);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load report detail");
    }
  };

  const activeDevice = fleet?.devices.find((d) => d.device_id === selectedDeviceId);

  const chartData = measurements.map((m) => ({
    seq: m.first_seq,
    kind: m.kind,
    voltage: m.kind === "reading" ? m.values?.voltage ?? null : null,
    current: m.kind === "reading" ? m.values?.current ?? null : null,
    frequency: m.kind === "reading" ? m.values?.frequency ?? null : null,
    kw: m.kind === "reading" ? m.mean_active_kw ?? null : null,
  }));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-cyan-500/30 bg-cyan-500/10 px-3.5 py-2 text-[11px] text-cyan-200">
        <span>
          <strong>SIMULATED AC TELEMETRY:</strong> Source `simulated_stream_meter` • Origin `virtual_fleet`. Missing channels and gaps remain unavailable (never substituted with zeros).
        </span>
        <StatusBadge label="Simulated" status="info" />
      </div>

      <OperatorKeyBar />

      {!token ? (
        <StatePanel
          state="empty"
          title="Operator authentication required"
          message="Enter GRIDGUARD_RESEARCH_TOKEN above to inspect live simulated smart-meter telemetry, power quality, and fault investigations."
        />
      ) : error ? (
        <StatePanel state="error" message={error} onRetry={fetchAll} />
      ) : (
        <>
          {/* Device & Polling Controls */}
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3">
            <div className="flex flex-wrap items-center gap-3">
              <div>
                <label className="block text-[10px] font-semibold uppercase text-[var(--text-muted)]">
                  Simulated Device
                </label>
                <select
                  value={selectedDeviceId}
                  onChange={(e) => {
                    setSelectedDeviceId(e.target.value);
                    setSelectedDetail(null);
                  }}
                  aria-label="Simulated Device"
                  className="mt-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 font-mono-telemetry text-xs text-[var(--text-primary)]"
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
                    label={activeDevice.state}
                    status={activeDevice.state === "online" ? "success" : "warning"}
                  />
                  <StatusBadge
                    label={activeDevice.heartbeat_overdue ? "Heartbeat Overdue" : "Heartbeat OK"}
                    status={activeDevice.heartbeat_overdue ? "critical" : "success"}
                  />
                  <StatusBadge
                    label={activeDevice.data_stale ? "Data Stale" : "Data Fresh"}
                    status={activeDevice.data_stale ? "warning" : "info"}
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
                  className="accent-[#06B6D4]"
                />
                Auto-refresh (2s)
              </label>
              <button
                type="button"
                onClick={() => void fetchAll()}
                disabled={loading}
                className="inline-flex items-center gap-1 rounded border border-[var(--border-light)] bg-[var(--bg-elevated)] px-2.5 py-1.5 text-xs text-[var(--text-primary)] hover:border-[#06B6D4]"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
                Refresh
              </button>
            </div>
          </div>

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
                label="Buffered Out-of-Order"
                value={activeDevice.buffered}
                accent="blue"
                icon={<Activity className="h-3.5 w-3.5" />}
                subtext={`Session: ${activeDevice.session_id.slice(0, 8)}…`}
              />
              <KpiCard
                label="Missing / Gap Slots"
                value={activeDevice.missing}
                accent={activeDevice.missing > 0 ? "amber" : "green"}
                icon={<AlertTriangle className="h-3.5 w-3.5" />}
                subtext="Finalized absent slots"
              />
              <KpiCard
                label="Active Alerts"
                value={alerts.filter((a) => a.state === "active").length}
                accent={alerts.some((a) => a.state === "active") ? "red" : "green"}
                icon={<ShieldAlert className="h-3.5 w-3.5" />}
                subtext={`${alerts.length} total alerts`}
              />
            </div>
          )}

          {/* Sub-navigation Tabs */}
          <div className="flex flex-wrap gap-2 border-b border-[var(--border-subtle)] pb-2">
            {(
              [
                ["telemetry", "Live Telemetry & Power Quality"],
                ["diagnostics", "Diagnostic Episodes & Alerts"],
                ["investigations", "Fault Reasoning & Reports"],
                ["mqtt", "MQTT, IoT & ESP32 Status"],
              ] as const
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                onClick={() => setTab(id)}
                className={`rounded-md border px-3 py-1.5 text-xs font-medium transition-colors ${
                  tab === id
                    ? "border-[#06B6D4] bg-cyan-500/15 text-[#06B6D4]"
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
                  {chartData.length === 0 ? (
                    <StatePanel state="empty" title="No measurements yet" />
                  ) : (
                    <div className="h-64 w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={chartData} margin={{ top: 8, right: 16, bottom: 20, left: 8 }}>
                          <CartesianGrid stroke="#1E293B" strokeDasharray="3 3" />
                          <XAxis dataKey="seq" tick={{ fill: "#64748B", fontSize: 10 }} />
                          <YAxis yAxisId="v" tick={{ fill: "#06B6D4", fontSize: 10 }} width={46} />
                          <YAxis yAxisId="hz" orientation="right" tick={{ fill: "#10B981", fontSize: 10 }} width={42} />
                          <Tooltip
                            contentStyle={{
                              backgroundColor: "var(--bg-surface)",
                              borderColor: "var(--border-light)",
                              fontSize: "11px",
                            }}
                          />
                          <Legend wrapperStyle={{ fontSize: "11px", paddingTop: "8px" }} />
                          <Line yAxisId="v" type="monotone" dataKey="voltage" name="Voltage (V)" stroke="#06B6D4" dot={false} connectNulls={false} isAnimationActive={false} />
                          <Line yAxisId="hz" type="monotone" dataKey="frequency" name="Frequency (Hz)" stroke="#10B981" dot={false} connectNulls={false} isAnimationActive={false} />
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
                  {chartData.length === 0 ? (
                    <StatePanel state="empty" title="No measurements yet" />
                  ) : (
                    <div className="h-64 w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={chartData} margin={{ top: 8, right: 16, bottom: 20, left: 8 }}>
                          <CartesianGrid stroke="#1E293B" strokeDasharray="3 3" />
                          <XAxis dataKey="seq" tick={{ fill: "#64748B", fontSize: 10 }} />
                          <YAxis yAxisId="a" tick={{ fill: "#F59E0B", fontSize: 10 }} width={46} />
                          <YAxis yAxisId="kw" orientation="right" tick={{ fill: "#3B82F6", fontSize: 10 }} width={42} />
                          <Tooltip
                            contentStyle={{
                              backgroundColor: "var(--bg-surface)",
                              borderColor: "var(--border-light)",
                              fontSize: "11px",
                            }}
                          />
                          <Legend wrapperStyle={{ fontSize: "11px", paddingTop: "8px" }} />
                          <Line yAxisId="a" type="monotone" dataKey="current" name="Current (A)" stroke="#F59E0B" dot={false} connectNulls={false} isAnimationActive={false} />
                          <Line yAxisId="kw" type="monotone" dataKey="kw" name="Mean Active Power (kW)" stroke="#3B82F6" dot={false} connectNulls={false} isAnimationActive={false} />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  )}
                </ChartContainer>
              </div>
            </div>
          )}

          {tab === "diagnostics" && (
            <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
              <ChartContainer title="Diagnostic Alerts" subtitle="Active, unverified, and recovered alerts">
                {alerts.length === 0 ? (
                  <StatePanel state="empty" title="No alerts recorded" />
                ) : (
                  <div className="space-y-2">
                    {alerts.map((a) => (
                      <div key={a.id} className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3 text-xs">
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-[var(--text-primary)]">{a.hypothesis}</span>
                          <div className="flex gap-1.5">
                            <StatusBadge label={a.severity} status={a.severity === "high" ? "critical" : "warning"} />
                            <StatusBadge label={a.state} status={a.state === "recovered" ? "success" : "info"} />
                          </div>
                        </div>
                        <div className="mt-1 font-mono-telemetry text-[11px] text-[var(--text-muted)]">
                          Hits: {a.hits} • Report #{a.first_report} → #{a.last_report}
                        </div>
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
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-[var(--text-primary)]">{ep.hypothesis ?? ep.kind}</span>
                          <StatusBadge label={ep.status} status={ep.status === "active" ? "warning" : "neutral"} />
                        </div>
                        <div className="mt-1 font-mono-telemetry text-[11px] text-[var(--text-muted)]">
                          Severity: {ep.severity} • Episode #{ep.id}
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
                <ChartContainer title="Window Investigation Summaries" subtitle="Click a report to inspect hypotheses & evidence">
                  {investigations.length === 0 ? (
                    <StatePanel state="empty" title="No investigation summaries yet" />
                  ) : (
                    <div className="space-y-2">
                      {investigations.map((inv) => (
                        <button
                          key={inv.id}
                          type="button"
                          onClick={() => void openReportDetail(inv.id)}
                          className="flex w-full items-center justify-between rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3 text-left text-xs hover:border-[#06B6D4]"
                        >
                          <span className="font-mono-telemetry font-semibold text-[#06B6D4]">
                            Report #{inv.id}
                          </span>
                          <div className="flex gap-1.5">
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
                  {!selectedDetail ? (
                    <StatePanel state="empty" title="Select an investigation summary" />
                  ) : (
                    <div className="space-y-3 text-xs">
                      <div className="flex flex-wrap gap-2">
                        <StatusBadge label={`Quality: ${selectedDetail.slot.quality}`} status="info" />
                        <StatusBadge label={`Outcome: ${selectedDetail.case.outcome}`} status="warning" />
                      </div>
                      {selectedDetail.case.hypotheses.map((h, i) => (
                        <div key={i} className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3">
                          <div className="flex items-center justify-between">
                            <span className="font-semibold text-[var(--text-primary)]">{h.hypothesis}</span>
                            <StatusBadge label={h.severity} status={h.severity === "high" ? "critical" : "warning"} />
                          </div>
                          <p className="mt-1 text-[var(--text-secondary)]">{h.engineering_verification}</p>
                        </div>
                      ))}
                      <pre className="max-h-64 overflow-auto rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3 font-mono-telemetry text-[11px] text-[var(--text-secondary)]">
                        {selectedDetail.report}
                      </pre>
                    </div>
                  )}
                </ChartContainer>
              </div>
            </div>
          )}

          {tab === "mqtt" && (
            <ChartContainer
              title="MQTT, IoT & ESP32 Firmware Status"
              subtitle="Phase 10.1–10.5 integration boundaries & known reliability limitations"
            >
              <div className="grid grid-cols-1 gap-3 md:grid-cols-3 text-xs">
                <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3">
                  <div className="flex items-center gap-2 font-semibold text-[#06B6D4]">
                    <Zap className="h-4 w-4" /> Simulated AC Fleet
                  </div>
                  <p className="mt-1.5 text-[var(--text-secondary)]">
                    Publishes `gridguard.telemetry.v1` over local MQTT (`simulated_stream_meter`).
                  </p>
                </div>
                <div className="rounded border border-amber-500/30 bg-amber-500/5 p-3">
                  <div className="flex items-center gap-2 font-semibold text-[#F59E0B]">
                    <Cpu className="h-4 w-4" /> Physical ESP32 Hardware
                  </div>
                  <p className="mt-1.5 text-[var(--text-secondary)]">
                    Status: <strong>Pending Physical Hardware</strong>. Firmware (Phase 10.4) targets DC bench validation; no DC measurement API is registered.
                  </p>
                </div>
                <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3">
                  <div className="flex items-center gap-2 font-semibold text-[var(--text-primary)]">
                    <Gauge className="h-4 w-4" /> Known IoT Limitations
                  </div>
                  <p className="mt-1.5 text-[var(--text-secondary)]">
                    Heartbeat freshness does not certify measurement freshness. Clock-error bounds (`off_grid`, `stale_on_release`) can withhold samples.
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
