"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Cpu,
  FlaskConical,
  Radio,
  RefreshCw,
  Server,
  ShieldAlert,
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
  readResearch,
  ResearchAuthError,
  percent,
  number,
  type Overview,
  type Scores,
} from "@/lib/research";
import { useTelemetrySnapshot } from "@/lib/useTelemetrySnapshot";
import { useOperatorAuth } from "@/components/layout/OperatorAuthContext";
import { OperatorKeyBar } from "@/components/layout/OperatorKeyBar";
import { KpiCard } from "@/components/ui/KpiCard";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { ChartContainer } from "@/components/ui/ChartContainer";
import { StatePanel } from "@/components/ui/StatePanel";

type ResearchSummary = {
  overview: Overview;
  conf1035: Scores;
  conf365: Scores;
};

function formatUtc(ms: number | null | undefined): string {
  if (typeof ms !== "number" || !Number.isFinite(ms)) return "—";
  return new Date(ms).toISOString().replace("T", " ").slice(11, 19) + " UTC";
}

export default function GridCommandCenterPage() {
  const { token, clearToken } = useOperatorAuth();
  const {
    snapshot, loading: telemetryLoading, error: telemetryError, stale: telemetryStale,
    refresh: triggerRefresh, refreshTick,
  } = useTelemetrySnapshot(50);
  const { fleet, device, measurements = [], episodes = [], alerts = [] } = snapshot ?? {};
  const [traceMode, setTraceMode] = useState<"voltage" | "current">("voltage");

  const [research, setResearch] = useState<ResearchSummary | null>(null);
  const [researchError, setResearchError] = useState<string | null>(null);
  const [researchLoading, setResearchLoading] = useState<boolean>(false);

  useEffect(() => {
    if (!token) return;
    const controller = new AbortController();
    let active = true;

    async function loadResearch() {
      setResearchLoading(true);
      // Load frozen Phase 7.8 confirmation metrics from authenticated research API
      try {
        const [overview, conf1035, conf365] = await Promise.all([
          readResearch({ endpoint: "overview" }, token, controller.signal),
          readResearch(
            { endpoint: "metrics", track: "confirmation_1035", scenario: "clean" },
            token,
            controller.signal
          ),
          readResearch(
            { endpoint: "metrics", track: "confirmation_365", scenario: "clean" },
            token,
            controller.signal
          ),
        ]);
        if (!active) return;
        setResearch({ overview, conf1035, conf365 });
        setResearchError(null);
      } catch (err) {
        if (!active || controller.signal.aborted) return;
        if (err instanceof ResearchAuthError) {
          clearToken(err.message);
          return;
        }
        setResearchError(err instanceof Error ? err.message : "Frozen research metrics unavailable");
      } finally {
        if (active) setResearchLoading(false);
      }
    }

    void loadResearch();
    return () => {
      active = false;
      controller.abort();
    };
  }, [token, refreshTick, clearToken]);

  const seriesData = measurements.map((m) => ({
    seq: m.first_seq,
    voltage: m.kind === "reading" ? (m.values?.voltage ?? null) : null,
    current: m.kind === "reading" ? (m.values?.current ?? null) : null,
  }));

  const hasValidTrace = seriesData.some((p) =>
    traceMode === "voltage" ? typeof p.voltage === "number" : typeof p.current === "number"
  );

  const onlineCount = fleet?.devices.filter((d) => d.state === "online").length ?? 0;
  const lateOrOffline =
    fleet?.devices.filter((d) => d.state === "late" || d.state === "offline").length ?? 0;
  const totalReadings = fleet?.counts.accepted;
  const gapCount = fleet?.devices.reduce((acc, d) => acc + d.missing, 0) ?? 0;
  const activeAlertCount = alerts.filter((a) => a.state === "active").length;

  const clean1035 = research?.conf1035.items.find((i) => i.model === "clean");
  const clean365 = research?.conf365.items.find((i) => i.model === "clean");
  const devPanels = research?.overview.panels.filter((p) => p.stage === "development") ?? [];
  const histPanels = research?.overview.panels.filter((p) => p.track.startsWith("historical")) ?? [];

  return (
    <div className="space-y-4">
      <div className="gg-banner-cyan flex flex-wrap items-center justify-between gap-2 rounded-lg px-3.5 py-2 text-[11px]">
        <span>
          <strong>SIMULATION MODE:</strong> Live telemetry &amp; diagnostic routes expose simulated AC measurements only (
          <code className="font-mono-telemetry">simulated_stream_meter</code>). Physical ESP32 hardware validation is pending.
        </span>
        <div className="flex items-center gap-2">
          {telemetryStale && <StatusBadge label="Stale Snapshot" status="warning" />}
          <StatusBadge label="Simulated AC Stream" status="info" />
        </div>
      </div>

      <OperatorKeyBar />

      {telemetryStale && telemetryError && (
        <div role="alert" className="gg-banner-amber flex flex-wrap items-center justify-between gap-2 rounded-lg px-3.5 py-2 text-xs">
          <span>
            Connection interrupted — displaying previous snapshot as stale ({telemetryError}).
          </span>
          <button
            type="button"
            onClick={triggerRefresh}
            className="inline-flex items-center gap-1 rounded border border-[var(--border-light)] bg-[var(--bg-surface)] px-2.5 py-1 text-[11px] font-medium text-[var(--text-primary)]"
          >
            <RefreshCw className="h-3 w-3" /> Retry
          </button>
        </div>
      )}

      {/* Top 4 KPI Cards */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard
          label="Simulated Meters"
          value={token ? fleet?.devices.length ?? "—" : "Auth Req."}
          accent="cyan"
          icon={<Radio className="h-3.5 w-3.5" />}
          subtext={
            fleet
              ? `${onlineCount} online · ${lateOrOffline} late/offline`
              : token ? "Awaiting fleet data" : "Authenticate to inspect fleet"
          }
        />
        <KpiCard
          label="Accepted / Missing"
          value={totalReadings?.toLocaleString() ?? "—"}
          delta={fleet && gapCount > 0 ? `${gapCount.toLocaleString()} gaps` : undefined}
          deltaTone={gapCount > 0 ? "negative" : "neutral"}
          accent="green"
          icon={<Activity className="h-3.5 w-3.5" />}
          subtext={
            fleet
              ? `As of ${formatUtc(fleet.as_of_ms)}`
              : "Source: simulated_stream_meter"
          }
        />
        <KpiCard
          label="Outbox Queue"
          value={fleet?.queued ?? "—"}
          accent="blue"
          icon={<Server className="h-3.5 w-3.5" />}
          subtext="Pending MQTT & heartbeat rows"
        />
        <KpiCard
          label="Alerts / Episodes"
          value={device ? `${activeAlertCount} / ${episodes.length}` : "—"}
          accent={activeAlertCount > 0 ? "red" : episodes.length > 0 ? "amber" : "green"}
          icon={<AlertTriangle className="h-3.5 w-3.5" />}
          subtext={device ? `Active alerts · All episodes · ${device.device_id}` : "Selected meter unavailable"}
        />
      </div>

      {/* Middle Row: Voltage / Current Monitoring + System Health */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="xl:col-span-8">
          <ChartContainer
            title={
              traceMode === "voltage"
                ? "Live Voltage Monitoring (Simulated AC)"
                : "Live Current Monitoring (Simulated AC)"
            }
            subtitle={
              device
                ? `Device: ${device.device_id} · ${device.origin} · ${device.interval_ms} ms · Session ${device.session_id.slice(0, 8)}…`
                : token ? "No meter snapshot available" : "Authenticate with operator key to inspect simulated measurements"
            }
            action={
              <div className="flex flex-wrap items-center gap-2">
                <div className="inline-flex rounded-md border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-0.5 text-[11px]">
                  {(["voltage", "current"] as const).map((m) => (
                    <button
                      key={m}
                      type="button"
                      onClick={() => setTraceMode(m)}
                      className={`rounded px-2 py-0.5 font-medium capitalize transition-colors ${
                        traceMode === m
                          ? "bg-[var(--bg-surface)] text-[var(--accent-cyan)] shadow-xs"
                          : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                      }`}
                    >
                      {m}
                    </button>
                  ))}
                </div>
                {token && (
                  <button
                    type="button"
                    onClick={triggerRefresh}
                    disabled={telemetryLoading}
                    aria-label="Refresh telemetry"
                    className="rounded border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-1 text-[var(--text-secondary)] hover:border-[var(--accent-cyan)] hover:text-[var(--text-primary)]"
                  >
                    <RefreshCw className={`h-3.5 w-3.5 ${telemetryLoading ? "animate-spin" : ""}`} />
                  </button>
                )}
                <Link
                  href="/telemetry"
                  className="inline-flex items-center gap-1 text-xs font-medium text-[var(--accent-cyan)] hover:underline"
                >
                  Open Live Diagnostics <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            }
          >
            {!token ? (
              <StatePanel
                state="empty"
                title="Operator authentication required"
                message="Enter GRIDGUARD_RESEARCH_TOKEN above to inspect live simulated AC telemetry."
              />
            ) : telemetryLoading && !fleet ? (
              <StatePanel state="loading" title="Loading simulated telemetry trace" />
            ) : telemetryError && !fleet ? (
              <StatePanel state="error" message={telemetryError} onRetry={triggerRefresh} />
            ) : !hasValidTrace ? (
              <StatePanel
                state="empty"
                title={`No ${traceMode} readings available`}
                message="Start the local simulated fleet or wait for the next finalized measurement."
              />
            ) : (
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={seriesData} margin={{ top: 10, right: 16, bottom: 28, left: 8 }}>
                    <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="3 3" />
                    <XAxis
                      dataKey="seq"
                      tick={{ fill: "var(--chart-tick)", fontSize: 10 }}
                      stroke="var(--chart-axis)"
                      label={{
                        value: "Reading Sequence",
                        position: "insideBottom",
                        offset: -14,
                        fill: "var(--chart-tick)",
                        fontSize: 10,
                      }}
                    />
                    <YAxis
                      tick={{ fill: "var(--chart-tick)", fontSize: 10 }}
                      stroke="var(--chart-axis)"
                      domain={["auto", "auto"]}
                      width={52}
                      label={{
                        value: traceMode === "voltage" ? "Voltage (V)" : "Current (A)",
                        angle: -90,
                        position: "insideLeft",
                        fill: "var(--chart-tick)",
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
                    <Legend wrapperStyle={{ fontSize: "11px", paddingTop: "18px" }} />
                    <Line
                      type="linear"
                      dataKey={traceMode}
                      name={traceMode === "voltage" ? "Voltage (V)" : "Current (A)"}
                      stroke={traceMode === "voltage" ? "var(--accent-cyan)" : "var(--accent-amber)"}
                      strokeWidth={2}
                      dot={{ r: 2.5 }}
                      connectNulls={false}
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
            subtitle="Distinct status for simulated, local, and pending physical layers"
          >
            <div className="space-y-2.5 text-xs">
              <div className="flex items-center justify-between rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2">
                <span className="text-[var(--text-secondary)]">MQTT Broker (Loopback)</span>
                <StatusBadge label="Not monitored" status="neutral" />
              </div>
              <div className="flex flex-wrap items-center justify-between gap-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2">
                <span className="text-[var(--text-secondary)]">Meter contact</span>
                <StatusBadge
                  label={telemetryStale ? "Stale" : device?.state ?? (token ? "Unavailable" : "Auth Req.")}
                  status={telemetryStale || device?.state !== "online" ? "warning" : "success"}
                />
              </div>
              <div className="flex flex-wrap items-center justify-between gap-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2">
                <span className="text-[var(--text-secondary)]">Diagnostics · 180 s</span>
                <StatusBadge
                  label={telemetryStale ? "Stale" : device ? `${snapshot?.pending} pending` : "Unavailable"}
                  status={!device || telemetryStale || snapshot?.pending ? "warning" : "info"}
                />
              </div>
              <div
                style={{
                  backgroundColor: "var(--banner-amber-bg)",
                  borderColor: "var(--banner-amber-border)",
                }}
                className="flex items-center justify-between rounded border px-3 py-2"
              >
                <span className="font-medium text-[var(--text-primary)]">Physical ESP32 Hardware</span>
                <StatusBadge label="Pending" status="warning" />
              </div>
              {device && (
                <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 font-mono-telemetry text-[11px] text-[var(--text-secondary)]">
                  <div className="flex justify-between">
                    <span>Last contact</span>
                    <span className="text-[var(--text-primary)]">{formatUtc(device.last_contact_ms)}</span>
                  </div>
                  <div className="mt-1 flex justify-between">
                    <span>Last usable</span>
                    <span className="text-[var(--text-primary)]">{formatUtc(device.last_usable_ms)}</span>
                  </div>
                </div>
              )}
            </div>
          </ChartContainer>
        </div>
      </div>

      {/* Bottom Row: Diagnostic Investigations + Frozen Phase 7.8 ML Research Card */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="xl:col-span-6">
          <ChartContainer
            title="Recent Diagnostic Episodes"
            subtitle={device ? `${device.device_id} · Engineering hypotheses require verification` : "Simulated AC screens"}
            action={
              <Link
                href="/telemetry"
                className="inline-flex items-center gap-1 text-xs font-medium text-[var(--accent-cyan)] hover:underline"
              >
                View All <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            }
          >
            {!device || episodes.length === 0 ? (
              <StatePanel
                state="empty"
                title={device ? "No diagnostic episodes" : "Diagnostic episodes unavailable"}
                message={
                  token
                    ? device ? "No screen episodes recorded for this meter." : "Waiting for a simulated meter snapshot."
                    : "Authenticate above to view live diagnostic episodes."
                }
              />
            ) : (
              <div className="space-y-2">
                {episodes.slice(0, 4).map((ep) => (
                  <div
                    key={ep.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-xs"
                  >
                    <div className="flex items-center gap-2">
                      <ShieldAlert className="h-3.5 w-3.5 text-[var(--accent-amber)]" />
                      <span className="font-medium text-[var(--text-primary)]">
                        {ep.hypothesis ?? ep.kind}
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <StatusBadge
                        label={ep.severity}
                        status={ep.severity === "high" ? "critical" : "warning"}
                      />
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

        <div className="xl:col-span-6">
          <ChartContainer
            title="ML Research Lab — Phase 7.8 Frozen Confirmation"
            subtitle="Separate from live operational telemetry and theft scoring"
            action={<StatusBadge label="Offline Research Only" status="neutral" />}
          >
            {researchError && research && (
              <p role="alert" className="gg-banner-amber mb-2 rounded p-2 text-xs">
                Showing previous confirmation metrics. {researchError}
              </p>
            )}
            {!token ? (
              <div className="space-y-3">
                <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3 text-xs text-[var(--text-secondary)]">
                  <div className="flex items-center gap-2 font-semibold text-[var(--text-primary)]">
                    <FlaskConical className="h-4 w-4 text-[var(--accent-cyan)]" />
                    Protected Frozen Research Metrics
                  </div>
                  <p className="mt-1">
                    Authenticate with the local operator key above to load verified Phase 7.8 confirmation results from{" "}
                    <code className="font-mono-telemetry">/api/v1/research/metrics</code>. Neither confirmation track passed the frozen research criteria.
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Link
                    href="/research"
                    className="inline-flex items-center gap-1 rounded border border-[var(--border-light)] bg-[var(--bg-elevated)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:border-[var(--accent-cyan)]"
                  >
                    Open ML Research Lab
                  </Link>
                  <Link
                    href="/benchmark"
                    className="inline-flex items-center gap-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-1.5 text-xs text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                  >
                    <Cpu className="h-3.5 w-3.5" /> Legacy Operational Benchmark
                  </Link>
                </div>
              </div>
            ) : researchLoading && !research ? (
              <StatePanel state="loading" title="Loading Phase 7.8 frozen confirmation metrics" />
            ) : researchError && !research ? (
              <StatePanel state="error" message={researchError} onRetry={triggerRefresh} />
            ) : (
              <div className="space-y-3">
                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                        Confirmation · 1,035d (Clean)
                      </span>
                      <StatusBadge label="Criteria Unmet" status="critical" />
                    </div>
                    <div className="mt-1.5 flex flex-wrap items-baseline gap-x-3 gap-y-1 font-mono-telemetry">
                      <span className="text-xl font-bold text-[var(--text-primary)]">
                        {percent(clean1035?.ap, 2)}
                      </span>
                      <span className="text-xs text-[var(--text-secondary)]">AP</span>
                      <span className="text-xs text-[var(--text-secondary)]">
                        ROC-AUC {number(clean1035?.roc, 4)}
                      </span>
                    </div>
                    <div className="mt-1 font-mono-telemetry text-[11px] text-[var(--text-muted)]">
                      P@100 {percent(clean1035?.p100)} · n={number(clean1035?.n)}
                    </div>
                  </div>

                  <div className="rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[10px] font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                        Confirmation · 365d (Clean)
                      </span>
                      <StatusBadge label="Criteria Unmet" status="critical" />
                    </div>
                    <div className="mt-1.5 flex flex-wrap items-baseline gap-x-3 gap-y-1 font-mono-telemetry">
                      <span className="text-xl font-bold text-[var(--text-primary)]">
                        {percent(clean365?.ap, 2)}
                      </span>
                      <span className="text-xs text-[var(--text-secondary)]">AP</span>
                      <span className="text-xs text-[var(--text-secondary)]">
                        ROC-AUC {number(clean365?.roc, 4)}
                      </span>
                    </div>
                    <div className="mt-1 font-mono-telemetry text-[11px] text-[var(--text-muted)]">
                      P@100 {percent(clean365?.p100)} · n={number(clean365?.n)}
                    </div>
                  </div>
                </div>

                <div className="flex flex-wrap gap-3 text-[11px] text-[var(--text-muted)]">
                  <span>
                    <strong className="text-[var(--text-secondary)]">Development:</strong>{" "}
                    {devPanels.map((p) => `${p.history_days}d (n=${p.scored.toLocaleString()})`).join(", ")}
                  </span>
                  <span>
                    <strong className="text-[var(--text-secondary)]">Historical (descriptive):</strong>{" "}
                    {histPanels.map((p) => `${p.history_days}d (n=${p.scored.toLocaleString()})`).join(", ")}
                  </span>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-[11px] text-[var(--text-muted)]">
                    Retrospective proxy labels (FLAG / CHK_STATE). Not operational theft accuracy.
                  </span>
                  <div className="flex gap-2">
                    <Link
                      href="/research"
                      className="inline-flex items-center gap-1 rounded border border-[var(--border-light)] bg-[var(--bg-elevated)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] hover:border-[var(--accent-cyan)]"
                    >
                      Research Lab
                    </Link>
                    <Link
                      href="/benchmark"
                      className="inline-flex items-center gap-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1 text-xs text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                    >
                      Legacy Benchmark
                    </Link>
                  </div>
                </div>
              </div>
            )}
          </ChartContainer>
        </div>
      </div>
    </div>
  );
}
