"use client";

import React, { useEffect, useState } from "react";
import { Activity, AlertTriangle, Crosshair, ShieldAlert } from "lucide-react";
import {
  Bar,
  BarChart,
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
import { FalsePositiveResponse, gridGuardApi } from "@/lib/api";
import { KpiCard } from "@/components/ui/KpiCard";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { StatePanel } from "@/components/ui/StatePanel";
import { ChartContainer } from "@/components/ui/ChartContainer";

export default function FalsePositiveAuditPage() {
  const [data, setData] = useState<FalsePositiveResponse | null>(null);
  const [selectedThreshold, setSelectedThreshold] = useState<number>(0.5);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [retryTick, setRetryTick] = useState<number>(0);

  useEffect(() => {
    let active = true;
    gridGuardApi
      .getFalsePositives()
      .then((res) => {
        if (!active) return;
        setData(res);
        setSelectedThreshold(res.false_positive_analysis.threshold_used ?? 0.5);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load false-positive analysis");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [retryTick]);

  const handleRetry = () => {
    setLoading(true);
    setError(null);
    setRetryTick((n) => n + 1);
  };

  if (loading) return <StatePanel state="loading" title="Loading false-positive & dispatch audit" />;
  if (error) return <StatePanel state="error" message={error} onRetry={handleRetry} />;
  if (!data) return <StatePanel state="empty" />;

  const fp = data.false_positive_analysis;
  const sensitivity = fp.threshold_sensitivity ?? [];
  const activePoint =
    sensitivity.find((s) => Math.abs(s.threshold - selectedThreshold) < 0.001) ?? null;

  const precision = activePoint ? activePoint.precision : fp.precision;
  const recall = activePoint ? activePoint.recall : fp.recall;
  const fpr = activePoint ? activePoint.false_positive_rate : fp.false_positive_rate;
  const f1 = activePoint ? activePoint.f1_score : fp.f1_score;

  const totalPos = fp.confusion_counts.true_positives + fp.confusion_counts.false_negatives;
  const totalNeg = fp.confusion_counts.false_positives + fp.confusion_counts.true_negatives;
  const tpCount = activePoint ? activePoint.tp_count : fp.confusion_counts.true_positives;
  const fpCount = activePoint ? activePoint.fp_count : fp.confusion_counts.false_positives;
  const fnCount = totalPos - tpCount;
  const tnCount = totalNeg - fpCount;

  const driverData = Object.entries(fp.driver_breakdown ?? {}).map(([name, val]) => ({
    driver: name.replaceAll("_", " "),
    count: val.count,
    percentage: val.percentage,
  }));

  const fdr = fpCount + tpCount > 0 ? (fpCount / (fpCount + tpCount)) * 100 : 0;

  return (
    <div className="space-y-4">
      <div className="gg-banner-amber rounded-lg px-3.5 py-2 text-[11px]">
        {data.disclosure} Candidate labels (FLAG) represent historical inspection flags across multi-month windows, not per-day verified theft events.
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard
          label="Evaluated Cohort"
          value={fp.total_evaluated.toLocaleString()}
          accent="cyan"
          icon={<Activity className="h-3.5 w-3.5" />}
          subtext={`Active τ = ${selectedThreshold.toFixed(1)}`}
        />
        <KpiCard
          label="Precision (PPV)"
          value={`${(precision * 100).toFixed(2)}%`}
          accent="blue"
          icon={<Crosshair className="h-3.5 w-3.5" />}
          subtext={`F1 Score: ${f1.toFixed(4)}`}
        />
        <KpiCard
          label="Recall (TPR)"
          value={`${(recall * 100).toFixed(2)}%`}
          accent="green"
          icon={<ShieldAlert className="h-3.5 w-3.5" />}
          subtext={`${tpCount} / ${totalPos} candidate positives`}
        />
        <KpiCard
          label="False-Positive Rate"
          value={`${(fpr * 100).toFixed(2)}%`}
          delta={`FDR ${fdr.toFixed(1)}%`}
          deltaTone="negative"
          accent="red"
          icon={<AlertTriangle className="h-3.5 w-3.5" />}
          subtext={`${fpCount.toLocaleString()} unlabelled alerts`}
        />
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="xl:col-span-5">
          <ChartContainer
            title="Candidate-Label Confusion Matrix"
            subtitle="Explore precision/recall & dispatch waste across thresholds"
            action={
              <select
                value={selectedThreshold}
                onChange={(e) => setSelectedThreshold(Number(e.target.value))}
                aria-label="Decision threshold"
                className="rounded border border-[var(--border-subtle)] bg-[var(--bg-input)] px-2.5 py-1 font-mono-telemetry text-xs text-[var(--text-primary)]"
              >
                {sensitivity.map((s) => (
                  <option key={s.threshold} value={s.threshold}>
                    τ = {s.threshold.toFixed(1)}
                  </option>
                ))}
              </select>
            }
          >
            <div className="grid grid-cols-2 gap-3">
              <div
                style={{
                  backgroundColor: "var(--badge-success-bg)",
                  borderColor: "var(--badge-success-border)",
                }}
                className="rounded-md border p-3"
              >
                <div style={{ color: "var(--badge-success-text)" }} className="text-[10px] font-semibold uppercase">
                  True Positives (Concordant)
                </div>
                <div style={{ color: "var(--accent-green)" }} className="mt-1 font-mono-telemetry text-2xl font-bold">
                  {tpCount.toLocaleString()}
                </div>
                <div className="mt-1 text-[11px] text-[var(--text-secondary)]">
                  Flagged &amp; candidate label = 1
                </div>
              </div>

              <div
                style={{
                  backgroundColor: "var(--badge-critical-bg)",
                  borderColor: "var(--badge-critical-border)",
                }}
                className="rounded-md border p-3"
              >
                <div style={{ color: "var(--badge-critical-text)" }} className="text-[10px] font-semibold uppercase">
                  False Positives (Dispatch Risk)
                </div>
                <div style={{ color: "var(--accent-red)" }} className="mt-1 font-mono-telemetry text-2xl font-bold">
                  {fpCount.toLocaleString()}
                </div>
                <div className="mt-1 text-[11px] text-[var(--text-secondary)]">
                  Flagged &amp; candidate label = 0
                </div>
              </div>

              <div
                style={{
                  backgroundColor: "var(--badge-warning-bg)",
                  borderColor: "var(--badge-warning-border)",
                }}
                className="rounded-md border p-3"
              >
                <div style={{ color: "var(--badge-warning-text)" }} className="text-[10px] font-semibold uppercase">
                  False Negatives (Missed)
                </div>
                <div style={{ color: "var(--accent-amber)" }} className="mt-1 font-mono-telemetry text-2xl font-bold">
                  {fnCount.toLocaleString()}
                </div>
                <div className="mt-1 text-[11px] text-[var(--text-secondary)]">
                  Below τ &amp; candidate label = 1
                </div>
              </div>

              <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3">
                <div className="text-[10px] font-semibold uppercase text-[var(--text-secondary)]">
                  True Negatives (Routine)
                </div>
                <div className="mt-1 font-mono-telemetry text-2xl font-bold text-[var(--text-primary)]">
                  {tnCount.toLocaleString()}
                </div>
                <div className="mt-1 text-[11px] text-[var(--text-muted)]">
                  Below τ &amp; candidate label = 0
                </div>
              </div>
            </div>
          </ChartContainer>
        </div>

        <div className="xl:col-span-7">
          <ChartContainer
            title="Threshold Sensitivity Analysis (τ = 0.1 → 0.9)"
            subtitle="Trade-off between Recall, Precision, F1, and False-Positive Rate"
          >
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={sensitivity} margin={{ top: 10, right: 16, bottom: 24, left: 8 }}>
                  <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="3 3" />
                  <XAxis
                    dataKey="threshold"
                    tick={{ fill: "var(--chart-tick)", fontSize: 10 }}
                    stroke="var(--chart-axis)"
                    label={{
                      value: "Decision Threshold (τ)",
                      position: "insideBottom",
                      offset: -12,
                      fill: "var(--chart-tick)",
                      fontSize: 10,
                    }}
                  />
                  <YAxis
                    domain={[0, 1]}
                    tick={{ fill: "var(--chart-tick)", fontSize: 10 }}
                    stroke="var(--chart-axis)"
                    width={46}
                    label={{
                      value: "Rate / Score",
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
                  <Legend wrapperStyle={{ fontSize: "11px", paddingTop: "14px" }} />
                  <ReferenceLine
                    x={selectedThreshold}
                    stroke="var(--text-primary)"
                    strokeDasharray="4 4"
                    label={{
                      value: `τ=${selectedThreshold.toFixed(1)}`,
                      fill: "var(--text-primary)",
                      fontSize: 10,
                      position: "insideTopRight",
                    }}
                  />
                  <Line type="monotone" dataKey="precision" name="Precision" stroke="#3B82F6" strokeWidth={2} isAnimationActive={false} />
                  <Line type="monotone" dataKey="recall" name="Recall" stroke="#10B981" strokeWidth={2} isAnimationActive={false} />
                  <Line type="monotone" dataKey="f1_score" name="F1 Score" stroke="#06B6D4" strokeWidth={2} isAnimationActive={false} />
                  <Line type="monotone" dataKey="false_positive_rate" name="FPR" stroke="#EF4444" strokeWidth={2} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </ChartContainer>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="xl:col-span-6">
          <ChartContainer
            title="False-Positive Driver Breakdown (at Baseline τ = 0.50)"
            subtitle="Root causes behind unlabelled high-score alerts (658 FPs)"
          >
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart layout="vertical" data={driverData} margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
                  <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="3 3" />
                  <XAxis type="number" allowDecimals={false} tick={{ fill: "var(--chart-tick)", fontSize: 10 }} stroke="var(--chart-axis)" />
                  <YAxis type="category" dataKey="driver" interval={0} width={142} tick={{ fill: "var(--chart-tick)", fontSize: 9 }} stroke="var(--chart-axis)" />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "var(--chart-tooltip-bg)",
                      borderColor: "var(--chart-tooltip-border)",
                      fontSize: "11px",
                      color: "var(--chart-tooltip-text)",
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: "11px", paddingTop: "8px" }} />
                  <Bar dataKey="count" name="False-Positive Consumers" fill="var(--accent-amber)" radius={[0, 4, 4, 0]} isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </ChartContainer>
        </div>

        <div className="xl:col-span-6">
          <ChartContainer
            title="Cohort Feature Medians (TP vs. FP vs. TN)"
            subtitle="Why causal filtering separates vacancy/blackouts from candidate anomalies"
            action={<StatusBadge label="Persisted Audit" status="info" />}
          >
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-[var(--border-subtle)] text-[10px] uppercase tracking-wider text-[var(--text-secondary)]">
                    <th className="py-2 pr-3">Feature</th>
                    <th className="py-2 pr-3 text-right">FP Median</th>
                    <th className="py-2 pr-3 text-right">TP Median</th>
                    <th className="py-2 text-right">TN Median</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-subtle)] font-mono-telemetry">
                  {Object.entries(fp.segment_distributions ?? {}).map(([feat, segs]) => (
                    <tr key={feat}>
                      <td className="py-2.5 pr-3 font-sans text-[var(--text-primary)]">
                        {feat.replaceAll("_", " ")}
                      </td>
                      <td style={{ color: "var(--accent-red)" }} className="py-2.5 pr-3 text-right">
                        {segs.False_Positives?.median.toFixed(3) ?? "—"}
                      </td>
                      <td style={{ color: "var(--accent-green)" }} className="py-2.5 pr-3 text-right">
                        {segs.True_Positives?.median.toFixed(3) ?? "—"}
                      </td>
                      <td className="py-2.5 text-right text-[var(--text-secondary)]">
                        {segs.True_Negatives?.median.toFixed(3) ?? "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </ChartContainer>
        </div>
      </div>
    </div>
  );
}
