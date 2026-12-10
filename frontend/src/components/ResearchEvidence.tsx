"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  Clock,
  Cpu,
  Gauge,
  RefreshCw,
  ShieldAlert,
  Zap,
} from "lucide-react";
import {
  Bar,
  BarChart,
  Brush,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { KpiCard } from "@/components/ui/KpiCard";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { StatePanel } from "@/components/ui/StatePanel";
import { ChartContainer } from "@/components/ui/ChartContainer";

type Evidence = {
  meter?: string;
  consumer?: string;
  date?: string;
  track?: string;
  method?: string;
  status: string;
  interpretation: string;
  score: number | null;
  threshold?: number;
  proxy_outcome?: string;
  proxy_label?: number;
  limitations: string;
  alternatives?: string[];
  verification?: string[];
  measurements?: Record<string, number | null>;
  signed_electrical_deviations?: Record<string, number | null>;
  ridge_contributions_kwh?: Record<string, number | null>;
  score_contributions?: Record<string, number | null>;
  historical_features?: Record<string, number | null>;
  ridge_intercept_kwh?: number | null;
  ridge_kwh?: number | null;
  residual_reference?: string;
  forecast_kwh?: number | null;
  actual_minus_forecast_kwh?: number | null;
  missing_slots?: number | null;
  prior_missing_slots?: number | null;
  low_positive_voltage_slots?: number | null;
  longest_low_positive_voltage_minutes?: number | null;
  [key: string]: unknown;
};

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

function useResearch<T>(path: string) {
  const [result, setResult] = useState<{ path: string; data?: T; error?: string }>();
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    fetch(`${API_BASE}/research-evidence/${path}`, { signal: controller.signal })
      .then((r) => {
        if (!r.ok) throw Error("Saved research data unavailable");
        return r.json();
      })
      .then((data) => setResult({ path, data }))
      .catch((e) => {
        if (!controller.signal.aborted) setResult({ path, error: String(e.message) });
      });
    return () => controller.abort();
  }, [path]);
  return result?.path === path ? result : undefined;
}

type Revision = {
  revision: number;
  reviewed_at: string;
  reviewer: string;
  notes: string;
  outcome: string;
  inspection_date: string | null;
  evidence: string;
  independently_verified: boolean;
};

const OUTCOMES = [
  "pending",
  "inspection required",
  "benign explanation verified",
  "confirmed electrical issue",
  "confirmed theft",
  "inconclusive",
] as const;

export function ReviewForm({ subject, cohort }: { subject: string; cohort: string }) {
  const [mode, setMode] = useState("demonstration");
  return (
    <ChartContainer
      title="Human Verification & Revision History"
      subtitle="Persisted locally in SQLite; excluded from ML training"
      action={
        <select
          value={mode}
          onChange={(e) => setMode(e.target.value)}
          aria-label="Record type"
          className="rounded border border-[#1E293B] bg-[#0B0F17] px-2.5 py-1 text-xs text-[#F8FAFC]"
        >
          <option value="demonstration">Demonstration</option>
          <option value="inspection">Inspection record</option>
        </select>
      }
    >
      <HistoryEditor
        key={`${cohort}:${subject}:${mode}`}
        url={`${API_BASE}/reviews/${cohort}/${encodeURIComponent(subject)}/${mode}`}
        mode={mode}
      />
    </ChartContainer>
  );
}

function HistoryEditor({ url, mode }: { url: string; mode: string }) {
  const [history, setHistory] = useState<Revision[]>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [generation, reload] = useState(0);
  const [outcome, setOutcome] = useState("pending");
  const confirmed = OUTCOMES.slice(2, 5).includes(outcome as (typeof OUTCOMES)[number]);

  useEffect(() => {
    let active = true;
    setHistory(undefined);
    fetch(url, { cache: "no-store" })
      .then((r) => {
        if (!r.ok) throw Error("Review history unavailable");
        return r.json();
      })
      .then((rows) => {
        if (active) {
          setHistory(rows);
          setError("");
        }
      })
      .catch((e) => {
        if (active) setError(e.message);
      });
    return () => {
      active = false;
    };
  }, [url, generation]);

  async function save(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!history || busy) return;
    const form = e.currentTarget;
    const fields = new FormData(form);
    setBusy(true);
    setError("");
    try {
      const response = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          revision: history.length,
          reviewer: fields.get("reviewer"),
          notes: fields.get("notes"),
          outcome,
          inspection_date: fields.get("inspection_date") || null,
          evidence: fields.get("evidence"),
          independently_verified: fields.has("verified"),
        }),
      });
      if (!response.ok) {
        const detail = (await response.json()).detail;
        throw Error(
          typeof detail === "string"
            ? detail
            : "Check the inspection date and required fields."
        );
      }
      setHistory(await response.json());
      form.reset();
      setOutcome("pending");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save review");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
      {/* Revision Timeline */}
      <div className="space-y-2.5 lg:col-span-6">
        <div className="flex items-center justify-between">
          <span className="text-xs font-semibold uppercase tracking-wider text-[#94A3B8]">
            Revision Timeline ({history?.length ?? 0})
          </span>
          <button
            type="button"
            disabled={busy}
            onClick={() => reload((n) => n + 1)}
            className="inline-flex items-center gap-1 rounded border border-[#1E293B] bg-[#0B0F17] px-2 py-1 text-[11px] text-[#94A3B8] hover:text-[#F8FAFC]"
          >
            <RefreshCw className="h-3 w-3" /> Reload
          </button>
        </div>
        {error && (
          <div role="alert" className="rounded border border-red-500/30 bg-red-500/10 p-2 text-xs text-red-300">
            {error}
          </div>
        )}
        {!history ? (
          <StatePanel state="loading" title="Loading review revisions" />
        ) : history.length === 0 ? (
          <StatePanel
            state="empty"
            title="No revisions recorded"
            message="Submit the verification form to record the first audit revision."
          />
        ) : (
          <ol aria-live="polite" className="max-h-72 space-y-2 overflow-y-auto pr-1">
            {history.map((r) => (
              <li
                key={r.revision}
                className="rounded-md border border-[#1E293B] bg-[#0B0F17] p-3 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-1.5">
                  <span className="font-mono-telemetry font-semibold text-[#06B6D4]">
                    Rev #{r.revision} • {r.reviewer}
                  </span>
                  <StatusBadge
                    label={r.outcome}
                    status={
                      r.outcome.includes("confirmed")
                        ? "critical"
                        : r.outcome.includes("benign")
                          ? "success"
                          : "warning"
                    }
                  />
                </div>
                <p className="mt-1.5 text-[#F8FAFC]">{r.notes}</p>
                <div className="mt-1.5 flex flex-wrap gap-3 font-mono-telemetry text-[10px] text-[#64748B]">
                  <span>{r.reviewed_at}</span>
                  <span>Inspection: {r.inspection_date ?? "N/A"}</span>
                  <span>Verified: {String(r.independently_verified)}</span>
                </div>
              </li>
            ))}
          </ol>
        )}
      </div>

      {/* Verification Form */}
      <form onSubmit={save} className="lg:col-span-6">
        <fieldset disabled={busy || !history} className="space-y-2.5 rounded-md border border-[#1E293B] bg-[#0B0F17] p-3.5 text-xs">
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
            <label className="block">
              <span className="text-[10px] font-semibold uppercase text-[#94A3B8]">Reviewer</span>
              <input
                name="reviewer"
                required
                maxLength={120}
                placeholder="Engineer name / ID"
                className="mt-1 w-full rounded border border-[#1E293B] bg-[#111827] px-2.5 py-1.5 text-xs text-[#F8FAFC] focus:border-[#06B6D4] focus:outline-none"
              />
            </label>
            <label className="block">
              <span className="text-[10px] font-semibold uppercase text-[#94A3B8]">Outcome</span>
              <select
                value={outcome}
                onChange={(e) => setOutcome(e.target.value)}
                className="mt-1 w-full rounded border border-[#1E293B] bg-[#111827] px-2.5 py-1.5 text-xs text-[#F8FAFC]"
              >
                {OUTCOMES.map((o) => (
                  <option key={o} value={o}>
                    {o}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <label className="block">
            <span className="text-[10px] font-semibold uppercase text-[#94A3B8]">
              Investigation Notes
            </span>
            <textarea
              name="notes"
              required
              maxLength={4000}
              rows={2}
              placeholder="Document observed telemetry, supply-quality context, or field findings..."
              className="mt-1 w-full rounded border border-[#1E293B] bg-[#111827] px-2.5 py-1.5 text-xs text-[#F8FAFC] focus:border-[#06B6D4] focus:outline-none"
            />
          </label>
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
            <label className="block">
              <span className="text-[10px] font-semibold uppercase text-[#94A3B8]">
                Inspection Date {confirmed && "*"}
              </span>
              <input
                name="inspection_date"
                type="date"
                required={confirmed}
                className="mt-1 w-full rounded border border-[#1E293B] bg-[#111827] px-2.5 py-1.5 font-mono-telemetry text-xs text-[#F8FAFC]"
              />
            </label>
            <label className="block">
              <span className="text-[10px] font-semibold uppercase text-[#94A3B8]">
                Supporting Evidence {confirmed && "*"}
              </span>
              <input
                name="evidence"
                required={confirmed}
                maxLength={2000}
                placeholder="Work order / log ref"
                className="mt-1 w-full rounded border border-[#1E293B] bg-[#111827] px-2.5 py-1.5 text-xs text-[#F8FAFC]"
              />
            </label>
          </div>
          {mode === "inspection" && (
            <label className="flex items-center gap-2 text-[11px] text-[#94A3B8]">
              <input type="checkbox" name="verified" required={confirmed} className="accent-[#06B6D4]" />
              I independently verified the inspection evidence
            </label>
          )}
          <button
            type="submit"
            className="w-full rounded-md border border-[#06B6D4]/40 bg-[#06B6D4]/15 py-1.5 text-xs font-medium text-[#06B6D4] hover:bg-[#06B6D4]/25 disabled:opacity-40"
          >
            {busy ? "Saving..." : "Save Review Revision"}
          </button>
        </fieldset>
      </form>
    </div>
  );
}

export function SgccExamples() {
  const result = useResearch<Evidence[]>("sgcc");
  if (!result?.data?.length) return null;
  return (
    <div className="flex flex-wrap items-center gap-2 rounded-lg border border-[#1E293B] bg-[#111827] px-3.5 py-2 text-xs">
      <span className="text-[11px] font-semibold uppercase tracking-wider text-[#94A3B8]">
        Frozen SGCC Research Dossiers:
      </span>
      {result.data.map((r) => (
        <a
          key={r.consumer}
          href={`/?consumer_id=${encodeURIComponent(String(r.consumer))}`}
          className="inline-flex items-center gap-1.5 rounded border border-[#1E293B] bg-[#0B0F17] px-2 py-1 font-mono-telemetry text-[11px] text-[#06B6D4] hover:border-[#06B6D4]"
        >
          <span className="font-sans font-semibold text-[#F8FAFC]">{String(r.proxy_outcome)}</span>
          <span>{String(r.consumer).slice(0, 8)}…</span>
        </a>
      ))}
    </div>
  );
}

export function SgccEvidence({ consumer }: { consumer: string }) {
  const result = useResearch<Evidence[]>("sgcc");
  const row = result?.data?.find((r) => r.consumer === consumer);

  if (!result) return <StatePanel state="loading" title="Loading SGCC research explainability" />;
  if (result.error) return <StatePanel state="error" message={result.error} />;
  if (!row) {
    return (
      <div className="rounded-lg border border-[#1E293B] bg-[#111827] px-4 py-3 text-xs text-[#94A3B8]">
        No frozen Phase 6.5A research explanation is saved for this consumer.
      </div>
    );
  }

  const contribData = Object.entries(row.score_contributions ?? {})
    .map(([k, v]) => ({
      feature: k.replaceAll("_", " "),
      value: typeof v === "number" ? Number(v.toFixed(4)) : 0,
    }))
    .sort((a, b) => Math.abs(b.value) - Math.abs(a.value))
    .slice(0, 8);

  return (
    <ChartContainer
      title="SGCC Research Classifier Explainability (Frozen HGB)"
      subtitle={`Research Score: ${row.score?.toFixed(4) ?? "N/A"} (Threshold ${row.threshold ?? 0.65}) • Distinct from Production Ensemble Score`}
      action={<StatusBadge label={`Proxy: ${row.proxy_outcome ?? "N/A"}`} status="warning" />}
    >
      <div className="space-y-3">
        <div className="rounded border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-[11px] text-amber-200">
          {row.limitations}
        </div>
        {contribData.length > 0 && (
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={contribData}
                layout="vertical"
                margin={{ top: 6, right: 20, bottom: 16, left: 110 }}
              >
                <CartesianGrid stroke="#1E293B" strokeDasharray="3 3" />
                <XAxis
                  type="number"
                  tick={{ fill: "#64748B", fontSize: 10 }}
                  label={{
                    value: "Signed Score Contribution",
                    position: "insideBottom",
                    offset: -10,
                    fill: "#64748B",
                    fontSize: 10,
                  }}
                />
                <YAxis
                  dataKey="feature"
                  type="category"
                  tick={{ fill: "#94A3B8", fontSize: 10 }}
                  width={105}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#111827",
                    borderColor: "#334155",
                    fontSize: "11px",
                    color: "#F8FAFC",
                  }}
                />
                <ReferenceLine x={0} stroke="#64748B" />
                <Bar dataKey="value" name="Contribution">
                  {contribData.map((d, i) => (
                    <Cell key={i} fill={d.value >= 0 ? "#EF4444" : "#10B981"} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>
    </ChartContainer>
  );
}

type SeriesPoint = { date: string; actual: number; ridge: number };

export function CeewEvidence() {
  const result = useResearch<Evidence[]>("ceew");
  const [selectedTrack, setSelectedTrack] = useState<string>("");
  const [selectedKey, setSelectedKey] = useState<string>("");

  const rows = result?.data ?? [];
  const tracks = useMemo(() => Array.from(new Set(rows.map((r) => String(r.track ?? "")))), [rows]);

  const activeTrack = selectedTrack && tracks.includes(selectedTrack) ? selectedTrack : tracks[0] ?? "";
  const trackRows = useMemo(
    () => rows.filter((r) => String(r.track ?? "") === activeTrack),
    [rows, activeTrack]
  );

  const activeRow =
    trackRows.find((r) => `${r.meter}:${r.date}` === selectedKey) ?? trackRows[0];

  const seriesResult = useResearch<SeriesPoint[]>(
    activeRow ? `ceew/series?${new URLSearchParams({ track: String(activeRow.track), meter: String(activeRow.meter) })}` : ""
  );

  if (!result) return <StatePanel state="loading" title="Loading Indian CEEW investigation workspace" />;
  if (result.error) return <StatePanel state="error" message={result.error} />;
  if (!activeRow) return <StatePanel state="empty" title="No CEEW investigation cases available" />;

  const m = activeRow.measurements ?? {};
  const missingSlots = typeof activeRow.missing_slots === "number" ? activeRow.missing_slots : 0;
  const coveragePct = ((480 - missingSlots) / 480) * 100;

  const ridgeData = Object.entries(activeRow.ridge_contributions_kwh ?? {}).map(([k, v]) => ({
    feature: k.replaceAll("_", " "),
    kwh: typeof v === "number" ? Number(v.toFixed(4)) : 0,
  }));

  const devData = Object.entries(activeRow.signed_electrical_deviations ?? {}).map(([k, v]) => ({
    channel: k.replaceAll("_deviation", "").replaceAll("_", " "),
    deviation: typeof v === "number" ? Number(v.toFixed(3)) : 0,
  }));

  const slotData = [
    {
      slotType: "Candidate Interruption",
      count: Number(m["candidate_interruption_slots"] ?? 0),
      fill: "#EF4444",
    },
    {
      slotType: "Low Voltage (<207V)",
      count: Number(activeRow.low_positive_voltage_slots ?? 0),
      fill: "#F59E0B",
    },
    {
      slotType: "Zero Energy (Energized)",
      count: Number(m["zero_energy_energized_slots"] ?? 0),
      fill: "#06B6D4",
    },
    {
      slotType: "Missing Telemetry",
      count: missingSlots,
      fill: "#64748B",
    },
  ];

  return (
    <div className="space-y-4">
      {/* Governance Banner */}
      <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3.5 py-2 text-[11px] text-amber-200">
        CEEW Indian Smart-Meter Research Workspace (Bareilly & Mathura). Anomaly scores rank unusual meter-days and are <strong>not</strong> theft probabilities. 207 V is a configured study screening threshold.
      </div>

      {/* District / Track & Meter-Date Selectors */}
      <div className="flex flex-wrap items-end gap-3 rounded-lg border border-[#1E293B] bg-[#111827] p-3">
        <div>
          <label className="block text-[10px] font-semibold uppercase text-[#94A3B8]">
            District & Split Track
          </label>
          <select
            value={activeTrack}
            onChange={(e) => {
              setSelectedTrack(e.target.value);
              setSelectedKey("");
            }}
            aria-label="District and split track"
            className="mt-1 rounded border border-[#1E293B] bg-[#0B0F17] px-2.5 py-1.5 text-xs text-[#F8FAFC]"
          >
            {tracks.map((t) => (
              <option key={t} value={t}>
                {t.replaceAll("_", " ").toUpperCase()}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-[10px] font-semibold uppercase text-[#94A3B8]">
            Meter & Investigation Date
          </label>
          <select
            value={`${activeRow.meter}:${activeRow.date}`}
            onChange={(e) => setSelectedKey(e.target.value)}
            aria-label="Meter and investigation date"
            className="mt-1 rounded border border-[#1E293B] bg-[#0B0F17] px-2.5 py-1.5 font-mono-telemetry text-xs text-[#F8FAFC]"
          >
            {trackRows.map((r) => (
              <option key={`${r.meter}:${r.date}`} value={`${r.meter}:${r.date}`}>
                {r.meter} • {r.date} ({r.method ?? "gap"})
              </option>
            ))}
          </select>
        </div>

        <div className="ml-auto flex items-center gap-2">
          <StatusBadge label={`Status: ${activeRow.status}`} status="warning" />
          <StatusBadge
            label={
              activeRow.score !== null && activeRow.score !== undefined
                ? `Score: ${activeRow.score.toFixed(3)}`
                : "Score: Unavailable"
            }
            status={activeRow.score !== null ? "info" : "neutral"}
          />
        </div>
      </div>

      {/* 6-Card Electrical & Coverage KPI Strip */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <KpiCard
          label="Actual Usage"
          value={
            typeof m["complete_energy_kwh"] === "number"
              ? `${m["complete_energy_kwh"].toFixed(2)} kWh`
              : "N/A"
          }
          accent="cyan"
          icon={<Zap className="h-3.5 w-3.5" />}
          subtext={`Date: ${activeRow.date}`}
        />
        <KpiCard
          label="Ridge Forecast"
          value={
            typeof activeRow.ridge_kwh === "number"
              ? `${activeRow.ridge_kwh.toFixed(2)} kWh`
              : "N/A"
          }
          accent="blue"
          icon={<Activity className="h-3.5 w-3.5" />}
          subtext={`Ref: ${activeRow.residual_reference ?? "N/A"}`}
        />
        <KpiCard
          label="Mean Voltage"
          value={
            typeof m["voltage_v_mean"] === "number"
              ? `${m["voltage_v_mean"].toFixed(1)} V`
              : "N/A"
          }
          accent="amber"
          icon={<Gauge className="h-3.5 w-3.5" />}
          subtext={`Min: ${typeof m["voltage_v_min"] === "number" ? `${m["voltage_v_min"].toFixed(1)} V` : "N/A"}`}
        />
        <KpiCard
          label="Mean Current"
          value={
            typeof m["current_a_mean"] === "number"
              ? `${m["current_a_mean"].toFixed(2)} A`
              : "N/A"
          }
          accent="green"
          icon={<Cpu className="h-3.5 w-3.5" />}
          subtext="Daily 3-min mean"
        />
        <KpiCard
          label="Mean Frequency"
          value={
            typeof m["frequency_hz_mean"] === "number"
              ? `${m["frequency_hz_mean"].toFixed(2)} Hz`
              : "N/A"
          }
          accent="cyan"
          icon={<Clock className="h-3.5 w-3.5" />}
          subtext="Includes zero slots"
        />
        <KpiCard
          label="Data Coverage"
          value={`${coveragePct.toFixed(1)}%`}
          accent={coveragePct < 85 ? "red" : "green"}
          icon={<CheckCircle2 className="h-3.5 w-3.5" />}
          subtext={`${480 - missingSlots} / 480 slots`}
        />
      </div>

      {/* Actual vs. Ridge Forecast + 3-Minute Slot Quality Breakdown */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="xl:col-span-7">
          <ChartContainer
            title={`Actual vs. Ridge Forecast (${activeRow.meter})`}
            subtitle="Daily complete energy (kWh) with zoomable brush and highlighted investigation date"
          >
            {!seriesResult ? (
              <StatePanel state="loading" title="Loading meter forecast series" />
            ) : seriesResult.error ? (
              <StatePanel state="error" message={seriesResult.error} />
            ) : !seriesResult.data?.length ? (
              <StatePanel state="empty" title="No eligible forecast series" />
            ) : (
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart
                    data={seriesResult.data}
                    margin={{ top: 10, right: 16, bottom: 24, left: 8 }}
                  >
                    <CartesianGrid stroke="#1E293B" strokeDasharray="3 3" />
                    <XAxis
                      dataKey="date"
                      tick={{ fill: "#64748B", fontSize: 10 }}
                      minTickGap={24}
                    />
                    <YAxis
                      tick={{ fill: "#64748B", fontSize: 10 }}
                      width={48}
                      label={{
                        value: "kWh",
                        angle: -90,
                        position: "insideLeft",
                        fill: "#64748B",
                        fontSize: 10,
                      }}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#111827",
                        borderColor: "#334155",
                        fontSize: "11px",
                        color: "#F8FAFC",
                      }}
                    />
                    <Legend wrapperStyle={{ fontSize: "11px", paddingTop: "8px" }} />
                    <ReferenceLine
                      x={String(activeRow.date)}
                      stroke="#F59E0B"
                      strokeDasharray="4 4"
                      label={{
                        value: `Case: ${activeRow.date}`,
                        fill: "#F59E0B",
                        fontSize: 10,
                        position: "insideTopLeft",
                      }}
                    />
                    <Line
                      type="monotone"
                      dataKey="actual"
                      name="Actual (kWh)"
                      stroke="#06B6D4"
                      strokeWidth={2}
                      dot={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="ridge"
                      name="Ridge Forecast (kWh)"
                      stroke="#F59E0B"
                      strokeWidth={1.75}
                      dot={false}
                    />
                    <Brush dataKey="date" height={20} stroke="#334155" fill="#0B0F17" />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            )}
          </ChartContainer>
        </div>

        <div className="xl:col-span-5">
          <ChartContainer
            title="3-Minute Slot & Supply-Quality Breakdown"
            subtitle={`Genuine daily slot counts (480 slots/day) • Low-V run: ${activeRow.longest_low_positive_voltage_minutes ?? 0} min`}
          >
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={slotData} margin={{ top: 10, right: 16, bottom: 26, left: 8 }}>
                  <CartesianGrid stroke="#1E293B" strokeDasharray="3 3" />
                  <XAxis
                    dataKey="slotType"
                    tick={{ fill: "#94A3B8", fontSize: 9 }}
                    interval={0}
                    angle={-10}
                    textAnchor="end"
                    height={42}
                  />
                  <YAxis
                    tick={{ fill: "#64748B", fontSize: 10 }}
                    width={46}
                    label={{
                      value: "Slots",
                      angle: -90,
                      position: "insideLeft",
                      fill: "#64748B",
                      fontSize: 10,
                    }}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#111827",
                      borderColor: "#334155",
                      fontSize: "11px",
                      color: "#F8FAFC",
                    }}
                  />
                  <Bar dataKey="count" name="3-Min Slots" radius={[4, 4, 0, 0]}>
                    {slotData.map((entry, idx) => (
                      <Cell key={idx} fill={entry.fill} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </ChartContainer>
        </div>
      </div>

      {/* Diverging Ridge Contributions + Historical Electrical Deviations */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="xl:col-span-6">
          <ChartContainer
            title="Signed Ridge Feature Contributions (kWh)"
            subtitle={`Intercept: ${activeRow.ridge_intercept_kwh?.toFixed(2) ?? "N/A"} kWh → Forecast: ${activeRow.ridge_kwh?.toFixed(2) ?? "N/A"} kWh`}
          >
            {ridgeData.length === 0 ? (
              <StatePanel state="empty" title="No Ridge contributions for this case" />
            ) : (
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={ridgeData}
                    layout="vertical"
                    margin={{ top: 6, right: 18, bottom: 16, left: 100 }}
                  >
                    <CartesianGrid stroke="#1E293B" strokeDasharray="3 3" />
                    <XAxis type="number" tick={{ fill: "#64748B", fontSize: 10 }} />
                    <YAxis dataKey="feature" type="category" tick={{ fill: "#94A3B8", fontSize: 10 }} width={95} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#111827",
                        borderColor: "#334155",
                        fontSize: "11px",
                        color: "#F8FAFC",
                      }}
                    />
                    <ReferenceLine x={0} stroke="#64748B" />
                    <Bar dataKey="kwh" name="Contribution (kWh)">
                      {ridgeData.map((d, i) => (
                        <Cell key={i} fill={d.kwh >= 0 ? "#06B6D4" : "#F59E0B"} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </ChartContainer>
        </div>

        <div className="xl:col-span-6">
          <ChartContainer
            title="Historical 14-Day Electrical Deviations (Scaled)"
            subtitle="Separate from Ridge contributions; IQR-scaled vs. prior 14 calendar days"
          >
            {devData.length === 0 ? (
              <StatePanel state="empty" title="No electrical deviations for this case" />
            ) : (
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={devData}
                    layout="vertical"
                    margin={{ top: 6, right: 18, bottom: 16, left: 110 }}
                  >
                    <CartesianGrid stroke="#1E293B" strokeDasharray="3 3" />
                    <XAxis type="number" tick={{ fill: "#64748B", fontSize: 10 }} />
                    <YAxis dataKey="channel" type="category" tick={{ fill: "#94A3B8", fontSize: 10 }} width={105} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#111827",
                        borderColor: "#334155",
                        fontSize: "11px",
                        color: "#F8FAFC",
                      }}
                    />
                    <ReferenceLine x={0} stroke="#64748B" />
                    <Bar dataKey="deviation" name="Scaled Deviation">
                      {devData.map((d, i) => (
                        <Cell key={i} fill={d.deviation >= 0 ? "#3B82F6" : "#EF4444"} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </ChartContainer>
        </div>
      </div>

      {/* Alternative Explanations & Engineering Verification Steps */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <ChartContainer title="Alternative Explanations" subtitle="Competing hypotheses requiring field/log corroboration">
          <ul className="space-y-2 text-xs text-[#94A3B8]">
            {(activeRow.alternatives ?? []).map((alt, i) => (
              <li key={i} className="flex items-start gap-2 rounded border border-[#1E293B] bg-[#0B0F17] p-2.5">
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#F59E0B]" />
                <span>{alt}</span>
              </li>
            ))}
          </ul>
        </ChartContainer>

        <ChartContainer title="Recommended Engineering Verification" subtitle="Actionable diagnostic steps before dispatch">
          <ul className="space-y-2 text-xs text-[#94A3B8]">
            {(activeRow.verification ?? []).map((step, i) => (
              <li key={i} className="flex items-start gap-2 rounded border border-[#1E293B] bg-[#0B0F17] p-2.5">
                <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#06B6D4]" />
                <span>{step}</span>
              </li>
            ))}
          </ul>
        </ChartContainer>
      </div>

      {/* Expandable Advanced Technical Details */}
      <details className="rounded-lg border border-[#1E293B] bg-[#111827] p-4 text-xs">
        <summary className="flex cursor-pointer items-center justify-between font-semibold text-[#F8FAFC]">
          <span>Advanced Technical Details & Limitations</span>
          <ChevronDown className="h-4 w-4 text-[#94A3B8]" />
        </summary>
        <div className="mt-3 grid grid-cols-1 gap-3 border-t border-[#1E293B] pt-3 md:grid-cols-2">
          <div>
            <div className="font-semibold text-[#06B6D4]">Method & Interpretation</div>
            <p className="mt-1 text-[#94A3B8]">
              Method: <span className="font-mono-telemetry text-[#F8FAFC]">{activeRow.method ?? "N/A"}</span> •{" "}
              {activeRow.interpretation}
            </p>
            <p className="mt-1 text-[#94A3B8]">Limitations: {activeRow.limitations}</p>
          </div>
          <div>
            <div className="font-semibold text-[#06B6D4]">Prior Context</div>
            <p className="mt-1 font-mono-telemetry text-[#94A3B8]">
              Prior missing slots: {activeRow.prior_missing_slots ?? "N/A"} • Actual minus forecast:{" "}
              {typeof activeRow.actual_minus_forecast_kwh === "number"
                ? `${activeRow.actual_minus_forecast_kwh.toFixed(3)} kWh`
                : "N/A"}
            </p>
          </div>
        </div>
      </details>

      {/* Human Verification Form & Revision History */}
      <ReviewForm cohort="ceew" subject={`${activeRow.track}:${activeRow.meter}:${activeRow.date}`} />
    </div>
  );
}
