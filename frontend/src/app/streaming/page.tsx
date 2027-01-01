"use client";

import React, { useEffect, useState } from "react";
import { Activity, BellRing, Cpu, Play, Timer } from "lucide-react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { StreamSimulateResponse, gridGuardApi } from "@/lib/api";
import { KpiCard } from "@/components/ui/KpiCard";
import { BadgeStatus, StatusBadge } from "@/components/ui/StatusBadge";
import { StatePanel } from "@/components/ui/StatePanel";
import { ChartContainer } from "@/components/ui/ChartContainer";

const SCENARIOS = [
  "NORMAL",
  "SUSTAINED_DROP",
  "PROLONGED_ZERO",
  "COMMUNICATION_BLACKOUT",
  "TEMPORARY_REDUCTION",
  "METER_MALFUNCTION",
  "REVERSE_FLOW",
] as const;

function alertStatus(sev: string): BadgeStatus {
  const s = sev.toUpperCase();
  if (s === "CRITICAL" || s === "HIGH") return "critical";
  if (s === "MEDIUM") return "warning";
  if (s === "COMMUNICATION" || s === "DATA_QUALITY") return "info";
  return "neutral";
}

export default function StreamingPage() {
  const [numMeters, setNumMeters] = useState<number>(5);
  const [numSteps, setNumSteps] = useState<number>(40);
  const [scenario, setScenario] = useState<string>("SUSTAINED_DROP");
  const [severity, setSeverity] = useState<number>(0.7);
  const [selectedMeter, setSelectedMeter] = useState<string>("ALL");

  const [data, setData] = useState<StreamSimulateResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [runTick, setRunTick] = useState<number>(0);

  useEffect(() => {
    let active = true;
    gridGuardApi
      .simulateStream({
        num_meters: numMeters,
        num_steps: numSteps,
        scenario,
        severity,
        seed: 42,
      })
      .then((res) => {
        if (!active) return;
        setData(res);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Stream simulation failed");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [numMeters, numSteps, scenario, severity, runTick]);

  const runSimulation = () => {
    setLoading(true);
    setError(null);
    setRunTick((n) => n + 1);
  };

  const assessments = data?.assessments ?? [];
  const alerts = data?.alerts_triggered ?? [];

  const uniqueMeters = Array.from(new Set(assessments.map((a) => a.consumer_id)));
  const activeMeter =
    selectedMeter !== "ALL" && uniqueMeters.includes(selectedMeter)
      ? selectedMeter
      : uniqueMeters[0] ?? "";

  const meterSeries = assessments
    .filter((a) => (activeMeter ? a.consumer_id === activeMeter : true))
    .map((a) => ({
      timestamp: a.timestamp,
      kwh: a.consumption_value,
      score: Number(a.anomaly_score.toFixed(4)),
    }));

  const injectionIdx = data?.injection_start_step ?? Math.max(1, Math.floor(numSteps / 2));
  const injectionTimestamp =
    scenario !== "NORMAL" && meterSeries.length > injectionIdx
      ? meterSeries[injectionIdx]?.timestamp
      : null;

  const firstAlertIdx =
    injectionTimestamp && alerts.length > 0
      ? meterSeries.findIndex((m) => m.timestamp >= alerts[0].timestamp)
      : -1;
  const detectionDelaySteps =
    firstAlertIdx >= injectionIdx && injectionIdx > 0
      ? firstAlertIdx - injectionIdx
      : null;

  const latencies = assessments.map(a => a.latency_ms).filter(Number.isFinite);
  const avgLatency = latencies.length ? latencies.reduce((a, b) => a + b, 0) / latencies.length : null;

  return (
    <div className="space-y-4">
      {data && (
        <div className="gg-banner-cyan rounded-lg px-3.5 py-2 text-[11px]">
          {data.simulation_notice} {data.disclosure}
        </div>
      )}

      {/* Simulation Controls Bar */}
      <div
        style={{ boxShadow: "var(--shadow-card)" }}
        className="flex flex-wrap items-end gap-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3"
      >
        <div>
          <label className="block text-[10px] font-semibold uppercase text-[var(--text-secondary)]">
            Scenario Injection
          </label>
          <select
            value={scenario}
            onChange={(e) => {
              setLoading(true);
              setScenario(e.target.value);
            }}
            aria-label="Anomaly Scenario"
            className="mt-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-input)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
          >
            {SCENARIOS.map((sc) => (
              <option key={sc} value={sc}>
                {sc}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="block text-[10px] font-semibold uppercase text-[var(--text-secondary)]">
            Meters
          </label>
          <input
            type="number"
            min={1}
            max={25}
            value={numMeters}
            onChange={(e) => {
              const next = Math.max(1, Math.min(25, Number(e.target.value) || 5));
              if (next !== numMeters) {
                setLoading(true);
                setNumMeters(next);
              }
            }}
            className="mt-1 w-20 rounded border border-[var(--border-subtle)] bg-[var(--bg-input)] px-2 py-1.5 font-mono-telemetry text-xs text-[var(--text-primary)]"
          />
        </div>
        <div>
          <label className="block text-[10px] font-semibold uppercase text-[var(--text-secondary)]">
            Steps (Days)
          </label>
          <input
            type="number"
            min={10}
            max={120}
            value={numSteps}
            onChange={(e) => {
              const next = Math.max(10, Math.min(120, Number(e.target.value) || 35));
              if (next !== numSteps) {
                setLoading(true);
                setNumSteps(next);
              }
            }}
            className="mt-1 w-24 rounded border border-[var(--border-subtle)] bg-[var(--bg-input)] px-2 py-1.5 font-mono-telemetry text-xs text-[var(--text-primary)]"
          />
        </div>
        <div>
          <label className="block text-[10px] font-semibold uppercase text-[var(--text-secondary)]">
            Severity ({Math.round(severity * 100)}%)
          </label>
          <input
            type="range"
            min={0.1}
            max={1.0}
            step={0.1}
            value={severity}
            onChange={(e) => {
              setLoading(true);
              setSeverity(Number(e.target.value));
            }}
            className="mt-2 w-28 accent-[var(--accent-cyan)]"
          />
        </div>
        <button
          type="button"
          onClick={runSimulation}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-md border border-[var(--banner-cyan-border)] bg-[var(--banner-cyan-bg)] px-3 py-1.5 text-xs font-medium text-[var(--accent-cyan)] hover:opacity-90 disabled:opacity-40"
        >
          <Play className="h-3.5 w-3.5" />
          {loading ? "Simulating..." : "Run Stream Simulation"}
        </button>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard
          label="Readings Processed"
          value={loading || error ? "—" : data?.readings_processed.toLocaleString() ?? "—"}
          accent="cyan"
          icon={<Activity className="h-3.5 w-3.5" />}
          subtext={`${numMeters} virtual meters × ${numSteps} steps`}
        />
        <KpiCard
          label="Alerts Triggered"
          value={loading || error || !data ? "—" : alerts.length}
          accent={alerts.length > 0 ? "red" : "green"}
          icon={<BellRing className="h-3.5 w-3.5" />}
          subtext="Evaluated by AlertService"
        />
        <KpiCard
          label="Avg Inference Latency"
          value={loading || error || avgLatency === null ? "—" : `${avgLatency.toFixed(2)} ms`}
          accent="blue"
          icon={<Timer className="h-3.5 w-3.5" />}
          subtext="Causal sliding window"
        />
        <KpiCard
          label="Stream Mode"
          value="SIMULATED"
          accent="amber"
          icon={<Cpu className="h-3.5 w-3.5" />}
          subtext={`Scenario: ${scenario}`}
        />
      </div>

      {loading ? (
        <StatePanel state="loading" title="Running causal stream simulation" />
      ) : error ? (
        <StatePanel state="error" message={error} onRetry={runSimulation} />
      ) : (
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
          {/* Telemetry Chart */}
          <div className="xl:col-span-7">
            <ChartContainer
              title="Simulated Meter Telemetry & Anomaly Score"
              subtitle={`Inspecting meter: ${activeMeter || "N/A"}${detectionDelaySteps !== null
                  ? ` • Detection delay: ${detectionDelaySteps} step(s) (${detectionDelaySteps} simulated day(s))`
                  : ""
                }`}
              action={
                <select
                  value={activeMeter}
                  onChange={(e) => setSelectedMeter(e.target.value)}
                  aria-label="Select simulated meter"
                  className="rounded border border-[var(--border-subtle)] bg-[var(--bg-input)] px-2 py-1 font-mono-telemetry text-[11px] text-[var(--text-primary)]"
                >
                  {uniqueMeters.map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                </select>
              }
            >
              {meterSeries.length === 0 ? (
                <StatePanel state="empty" />
              ) : (
                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={meterSeries} margin={{ top: 10, right: 18, bottom: 24, left: 8 }}>
                      <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="3 3" />
                      <XAxis
                        dataKey="timestamp"
                        tick={{ fill: "var(--chart-tick)", fontSize: 10 }}
                        minTickGap={24}
                        label={{
                          value: "Simulated Date",
                          position: "insideBottom",
                          offset: -12,
                          fill: "var(--chart-tick)",
                          fontSize: 10,
                        }}
                      />
                      <YAxis
                        yAxisId="kwh"
                        tick={{ fill: "var(--accent-cyan)", fontSize: 10 }}
                        width={52}
                        label={{
                          value: "Load (kWh)",
                          angle: -90,
                          position: "insideLeft",
                          fill: "var(--accent-cyan)",
                          fontSize: 10,
                        }}
                      />
                      <YAxis
                        yAxisId="score"
                        orientation="right"
                        domain={[0, 1]}
                        tick={{ fill: "var(--accent-red)", fontSize: 10 }}
                        width={46}
                        label={{
                          value: "Anomaly Score",
                          angle: 90,
                          position: "insideRight",
                          fill: "var(--accent-red)",
                          fontSize: 10,
                        }}
                      />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "var(--chart-tooltip-bg)",
                          borderColor: "var(--chart-tooltip-border)",
                          fontSize: "11px",
                          color: "var(--chart-tooltip-text)",
                        }}
                      />
                      <Legend wrapperStyle={{ fontSize: "11px", paddingTop: "14px" }} />
                      {injectionTimestamp && (
                        <ReferenceLine
                          yAxisId="kwh"
                          x={injectionTimestamp}
                          stroke="var(--accent-amber)"
                          strokeDasharray="4 4"
                          label={{
                            value: `Injected: ${scenario}`,
                            fill: "var(--accent-amber)",
                            fontSize: 10,
                            position: "insideTopLeft",
                          }}
                        />
                      )}
                      <Line
                        yAxisId="kwh"
                        type="monotone"
                        dataKey="kwh"
                        name="Simulated Load (kWh)"
                        stroke="var(--accent-cyan)"
                        strokeWidth={2}
                        dot={false}
                        connectNulls={false}
                        isAnimationActive={false}
                      />
                      <Line
                        yAxisId="score"
                        type="monotone"
                        dataKey="score"
                        name="Anomaly Score (0–1)"
                        stroke="var(--accent-red)"
                        strokeWidth={1.5}
                        dot={false}
                        isAnimationActive={false}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              )}
            </ChartContainer>
          </div>

          {/* Live Alert Feed */}
          <div className="xl:col-span-5">
            <ChartContainer
              title="Operational Alert Feed"
              subtitle="Deduplicated & cooldown-governed alerts (SIMULATED)"
              action={<StatusBadge label={`${alerts.length} Alerts`} status={alerts.length > 0 ? "warning" : "success"} />}
            >
              {alerts.length === 0 ? (
                <StatePanel
                  state="empty"
                  title="No alerts triggered"
                  message="No simulated readings exceeded alert thresholds in this run."
                />
              ) : (
                <div className="max-h-64 space-y-2.5 overflow-y-auto pr-1">
                  {alerts.map((al) => (
                    <div
                      key={al.alert_id}
                      className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-1.5">
                        <span className="font-mono-telemetry font-semibold text-[var(--accent-cyan)]">
                          {al.consumer_id}
                        </span>
                        <div className="flex items-center gap-1.5">
                          {al.is_suppressed && (
                            <StatusBadge label="COOLDOWN" status="neutral" />
                          )}
                          <StatusBadge label={al.severity} status={alertStatus(al.severity)} />
                        </div>
                      </div>
                      <div className="mt-1 font-medium text-[var(--text-primary)]">{al.title}</div>
                      <p className="mt-1 text-[11px] text-[var(--text-secondary)]">{al.summary}</p>
                      <div className="mt-1.5 flex items-center justify-between font-mono-telemetry text-[10px] text-[var(--text-muted)]">
                        <span>{al.category}</span>
                        <span>{al.timestamp}</span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </ChartContainer>
          </div>
        </div>
      )}
    </div>
  );
}
