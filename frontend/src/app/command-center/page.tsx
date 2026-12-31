"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Cpu,
  FlaskConical,
  Radio,
  Server,
  ShieldAlert,
} from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { gridGuardApi, ModelBenchmarkResponse } from "@/lib/api";
import {
  DiagnosticEventItem,
  FleetSnapshot,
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

export default function GridCommandCenterPage() {
  const { token, clearToken } = useOperatorAuth();
  const [fleet, setFleet] = useState<FleetSnapshot | null>(null);
  const [measurements, setMeasurements] = useState<MeasurementItem[]>([]);
  const [episodes, setEpisodes] = useState<DiagnosticEventItem[]>([]);
  const [telemetryError, setTelemetryError] = useState<string | null>(null);
  const [telemetryLoading, setTelemetryLoading] = useState<boolean>(false);

  const [benchmark, setBenchmark] = useState<ModelBenchmarkResponse | null>(null);

  useEffect(() => {
    gridGuardApi
      .getModelBenchmark()
      .then(setBenchmark)
      .catch(() => setBenchmark(null));
  }, []);

  const loadTelemetry = useCallback(async () => {
    if (!token) {
      setFleet(null);
      setMeasurements([]);
      setEpisodes([]);
      setTelemetryError(null);
      return;
    }
    setTelemetryLoading(true);
    setTelemetryError(null);
    try {
      const f = await telemetryApi.getFleet(token);
      setFleet(f);
      if (f.devices.length > 0) {
        const firstId = f.devices[0].device_id;
        const [mRes, eRes] = await Promise.all([
          telemetryApi.getMeasurements(token, firstId, 0, 25),
          telemetryApi.getDiagnosticEvents(token, firstId, 0, 10),
        ]);
        setMeasurements(mRes.items);
        setEpisodes(eRes.items);
      } else {
        setMeasurements([]);
        setEpisodes([]);
      }
    } catch (err) {
      if (err instanceof TelemetryApiError && err.status === 401) {
        clearToken();
      }
      setTelemetryError(err instanceof Error ? err.message : "Telemetry unavailable");
    } finally {
      setTelemetryLoading(false);
    }
  }, [token, clearToken]);

  useEffect(() => {
    void loadTelemetry();
  }, [loadTelemetry]);

  const voltageSeries = measurements
    .filter((m) => m.kind === "reading" && typeof m.values?.voltage === "number")
    .map((m) => ({
      seq: m.first_seq,
      voltage: m.values?.voltage ?? null,
    }));

  const onlineCount = fleet?.devices.filter((d) => d.state === "online").length ?? 0;
  const totalReadings = fleet?.counts?.reading ?? fleet?.counts?.readings ?? 0;
  const iforestRoc =
    benchmark?.evaluation_results?.models?.["isolation_forest"]?.test_metrics?.roc_auc;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-cyan-500/30 bg-cyan-500/10 px-3.5 py-2 text-[11px] text-cyan-200">
        <span>
          <strong>SIMULATION MODE:</strong> Live telemetry &amp; diagnostic routes expose simulated AC measurements only (`simulated_stream_meter`). Physical ESP32 hardware validation is pending.
        </span>
        <StatusBadge label="Simulated AC Stream" status="info" />
      </div>

      <OperatorKeyBar />

      {/* Top 4 KPI Cards */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard
          label="Simulated Meters"
          value={!token ? "Auth Req." : telemetryLoading ? "—" : (fleet?.devices.length ?? 0)}
          accent="cyan"
          icon={<Radio className="h-3.5 w-3.5" />}
          subtext={fleet ? `${onlineCount} online • origin: virtual_fleet` : "Authenticate to inspect fleet"}
        />
        <KpiCard
          label="Readings Received"
          value={!token ? "—" : telemetryLoading ? "—" : totalReadings.toLocaleString()}
          accent="green"
          icon={<Activity className="h-3.5 w-3.5" />}
          subtext="From simulated_stream_meter"
        />
        <KpiCard
          label="Pending Queue"
          value={!token ? "—" : telemetryLoading ? "—" : (fleet?.queued ?? 0)}
          accent="blue"
          icon={<Server className="h-3.5 w-3.5" />}
          subtext="Outbox & heartbeat rows"
        />
        <KpiCard
          label="Diagnostic Episodes"
          value={!token ? "—" : telemetryLoading ? "—" : episodes.length}
          accent={episodes.length > 0 ? "amber" : "green"}
          icon={<AlertTriangle className="h-3.5 w-3.5" />}
          subtext="Hypotheses require field verification"
        />
      </div>

      {/* Middle Row: Voltage Monitoring + System Health */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="xl:col-span-8">
          <ChartContainer
            title="Live Voltage Monitoring (Simulated AC)"
            subtitle={
              fleet?.devices[0]
                ? `Device: ${fleet.devices[0].device_id} • Interval: ${fleet.devices[0].interval_ms} ms`
                : "Authenticate with operator key to stream genuine simulated measurements"
            }
            action={
              <Link
                href="/telemetry"
                className="inline-flex items-center gap-1 text-xs font-medium text-[#06B6D4] hover:underline"
              >
                Open Live Diagnostics <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            }
          >
            {!token ? (
              <StatePanel
                state="empty"
                title="Operator authentication required"
                message="Enter GRIDGUARD_RESEARCH_TOKEN above to inspect live simulated AC telemetry."
              />
            ) : telemetryLoading ? (
              <StatePanel state="loading" title="Loading simulated voltage trace" />
            ) : telemetryError ? (
              <StatePanel state="error" message={telemetryError} onRetry={loadTelemetry} />
            ) : voltageSeries.length === 0 ? (
              <StatePanel
                state="empty"
                title="No voltage readings available"
                message="Start the local simulated fleet or wait for the next 180s interval."
              />
            ) : (
              <div className="h-60 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={voltageSeries} margin={{ top: 8, right: 16, bottom: 18, left: 8 }}>
                    <CartesianGrid stroke="#1E293B" strokeDasharray="3 3" />
                    <XAxis
                      dataKey="seq"
                      tick={{ fill: "#64748B", fontSize: 10 }}
                      label={{
                        value: "Sequence",
                        position: "insideBottom",
                        offset: -10,
                        fill: "#64748B",
                        fontSize: 10,
                      }}
                    />
                    <YAxis
                      tick={{ fill: "#64748B", fontSize: 10 }}
                      width={48}
                      label={{
                        value: "Voltage (V)",
                        angle: -90,
                        position: "insideLeft",
                        fill: "#64748B",
                        fontSize: 10,
                      }}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "var(--bg-surface)",
                        borderColor: "var(--border-light)",
                        fontSize: "11px",
                        color: "var(--text-primary)",
                      }}
                    />
                    <Line
                      type="monotone"
                      dataKey="voltage"
                      name="Voltage (V)"
                      stroke="#10B981"
                      strokeWidth={2}
                      dot={false}
                      isAnimationActive={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </ChartContainer>
        </div>

        <div className="xl:col-span-4">
          <ChartContainer
            title="System Health & Hardware Status"
            subtitle="Explicit separation of simulated, local, and pending physical components"
          >
            <div className="space-y-2.5 text-xs">
              <div className="flex items-center justify-between rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2">
                <span className="text-[var(--text-secondary)]">MQTT Broker (Local)</span>
                <StatusBadge label="Simulated" status="info" />
              </div>
              <div className="flex items-center justify-between rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2">
                <span className="text-[var(--text-secondary)]">Telemetry Receiver</span>
                <StatusBadge
                  label={fleet ? "Running" : token ? "Error" : "Auth Req."}
                  status={fleet ? "success" : "warning"}
                />
              </div>
              <div className="flex items-center justify-between rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2">
                <span className="text-[var(--text-secondary)]">Diagnostic Engine</span>
                <StatusBadge label="180s Window" status="success" />
              </div>
              <div className="flex items-center justify-between rounded border border-amber-500/30 bg-amber-500/5 px-3 py-2">
                <span className="text-[var(--text-secondary)]">Physical ESP32 Hardware</span>
                <StatusBadge label="Pending" status="warning" />
              </div>
            </div>
          </ChartContainer>
        </div>
      </div>

      {/* Bottom Row: Diagnostic Investigations + ML Research Lab */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="xl:col-span-7">
          <ChartContainer
            title="Recent Diagnostic Investigations"
            subtitle="Engineering hypotheses from live simulated diagnostics (not confirmed faults)"
            action={
              <Link
                href="/telemetry"
                className="inline-flex items-center gap-1 text-xs font-medium text-[#06B6D4] hover:underline"
              >
                View All <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            }
          >
            {episodes.length === 0 ? (
              <StatePanel
                state="empty"
                title="No active diagnostic episodes"
                message={
                  token
                    ? "No screen episodes recorded for the selected simulated device."
                    : "Authenticate above to view live diagnostic episodes."
                }
              />
            ) : (
              <div className="space-y-2">
                {episodes.slice(0, 4).map((ep) => (
                  <div
                    key={ep.id}
                    className="flex items-center justify-between rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-xs"
                  >
                    <div className="flex items-center gap-2">
                      <ShieldAlert className="h-3.5 w-3.5 text-[#F59E0B]" />
                      <span className="font-medium text-[var(--text-primary)]">
                        {ep.hypothesis ?? ep.kind}
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <StatusBadge label={ep.severity} status={ep.severity === "high" ? "critical" : "warning"} />
                      <span className="font-mono-telemetry text-[11px] text-[var(--text-muted)]">
                        {ep.status}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </ChartContainer>
        </div>

        <div className="xl:col-span-5">
          <ChartContainer
            title="ML Research Lab (Offline)"
            subtitle="Separate from live operational telemetry and theft scoring"
            action={<FlaskConical className="h-4 w-4 text-[#06B6D4]" />}
          >
            <div className="space-y-3">
              <div className="flex items-baseline justify-between">
                <div>
                  <div className="font-mono-telemetry text-2xl font-bold text-[var(--text-primary)]">
                    {iforestRoc !== undefined ? `${(iforestRoc * 100).toFixed(2)}%` : "—"}
                  </div>
                  <div className="text-xs text-[var(--text-secondary)]">
                    Legacy Isolation Forest Holdout ROC-AUC
                  </div>
                </div>
                <StatusBadge label="Offline Research Only" status="neutral" />
              </div>
              <p className="text-[11px] text-[var(--text-muted)]">
                Not operational theft scoring. Proxy labels (`FLAG`, `CHK_STATE`) remain unverified.
              </p>
              <div className="flex flex-wrap gap-2">
                <Link
                  href="/research"
                  className="inline-flex items-center gap-1 rounded border border-[var(--border-light)] bg-[var(--bg-elevated)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:border-[#06B6D4]"
                >
                  Open ML Research Lab
                </Link>
                <Link
                  href="/benchmark"
                  className="inline-flex items-center gap-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-1.5 text-xs text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                >
                  <Cpu className="h-3.5 w-3.5" /> Model Benchmark
                </Link>
              </div>
            </div>
          </ChartContainer>
        </div>
      </div>
    </div>
  );
}
