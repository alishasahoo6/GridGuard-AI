"use client";

import React, { useCallback, useEffect, useState } from "react";
import { BarChart3, Cpu, Layers, Scale } from "lucide-react";
import {
  Area,
  AreaChart,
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
import { ModelBenchmarkResponse, gridGuardApi } from "@/lib/api";
import { KpiCard } from "@/components/ui/KpiCard";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { StatePanel } from "@/components/ui/StatePanel";
import { ChartContainer } from "@/components/ui/ChartContainer";

export default function ModelBenchmarkPage() {
  const [data, setData] = useState<ModelBenchmarkResponse | null>(null);
  const [selectedModel, setSelectedModel] = useState<"isolation_forest" | "statistical_detector">(
    "isolation_forest"
  );
  const [cohort, setCohort] = useState<"test" | "transfer">("test");
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const loadBenchmark = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await gridGuardApi.getModelBenchmark();
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load model benchmark");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadBenchmark();
  }, [loadBenchmark]);

  if (loading) return <StatePanel state="loading" title="Loading model evaluation & curves" />;
  if (error) return <StatePanel state="error" message={error} onRetry={loadBenchmark} />;
  if (!data) return <StatePanel state="empty" />;

  const evalRes = data.evaluation_results;
  const iforest = evalRes.models["isolation_forest"];
  const statDet = evalRes.models["statistical_detector"];
  const activeModelObj = selectedModel === "isolation_forest" ? iforest : statDet;
  const activeMetrics =
    cohort === "test"
      ? activeModelObj?.test_metrics
      : activeModelObj?.transfer_metrics_dataset_b;

  const comparisonData = [
    {
      metric: "ROC-AUC",
      iforest_test: iforest?.test_metrics.roc_auc ?? 0,
      iforest_ood: iforest?.transfer_metrics_dataset_b.roc_auc ?? 0,
      stat_test: statDet?.test_metrics.roc_auc ?? 0,
      stat_ood: statDet?.transfer_metrics_dataset_b.roc_auc ?? 0,
    },
    {
      metric: "PR-AUC",
      iforest_test: iforest?.test_metrics.pr_auc ?? 0,
      iforest_ood: iforest?.transfer_metrics_dataset_b.pr_auc ?? 0,
      stat_test: statDet?.test_metrics.pr_auc ?? 0,
      stat_ood: statDet?.transfer_metrics_dataset_b.pr_auc ?? 0,
    },
    {
      metric: "F1 Score",
      iforest_test: iforest?.test_metrics.f1_score ?? 0,
      iforest_ood: iforest?.transfer_metrics_dataset_b.f1_score ?? 0,
      stat_test: statDet?.test_metrics.f1_score ?? 0,
      stat_ood: statDet?.transfer_metrics_dataset_b.f1_score ?? 0,
    },
    {
      metric: "Recall",
      iforest_test: iforest?.test_metrics.recall ?? 0,
      iforest_ood: iforest?.transfer_metrics_dataset_b.recall ?? 0,
      stat_test: statDet?.test_metrics.recall ?? 0,
      stat_ood: statDet?.transfer_metrics_dataset_b.recall ?? 0,
    },
  ];

  const showPersistedCurves =
    data.curves.available &&
    selectedModel === "isolation_forest" &&
    cohort === "test";

  return (
    <div className="space-y-4">
      <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3.5 py-2 text-[11px] text-amber-200">
        {data.disclosure} Evaluation timestamp: {evalRes.execution_timestamp}.
      </div>

      {/* Model & Cohort Selector */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[#1E293B] bg-[#111827] p-3">
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setSelectedModel("isolation_forest")}
            className={`rounded-md px-3 py-1.5 text-xs font-medium border ${
              selectedModel === "isolation_forest"
                ? "border-[#06B6D4] bg-[#06B6D4]/15 text-[#06B6D4]"
                : "border-[#1E293B] bg-[#0B0F17] text-[#94A3B8] hover:text-[#F8FAFC]"
            }`}
          >
            Isolation Forest ({iforest?.version})
          </button>
          <button
            type="button"
            onClick={() => setSelectedModel("statistical_detector")}
            className={`rounded-md px-3 py-1.5 text-xs font-medium border ${
              selectedModel === "statistical_detector"
                ? "border-[#06B6D4] bg-[#06B6D4]/15 text-[#06B6D4]"
                : "border-[#1E293B] bg-[#0B0F17] text-[#94A3B8] hover:text-[#F8FAFC]"
            }`}
          >
            Statistical Detector ({statDet?.version})
          </button>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setCohort("test")}
            className={`rounded-md px-3 py-1.5 text-xs font-medium border ${
              cohort === "test"
                ? "border-[#3B82F6] bg-[#3B82F6]/15 text-[#3B82F6]"
                : "border-[#1E293B] bg-[#0B0F17] text-[#94A3B8]"
            }`}
          >
            Legacy Operational Evaluation (data.csv • 6,356)
          </button>
          <button
            type="button"
            onClick={() => setCohort("transfer")}
            className={`rounded-md px-3 py-1.5 text-xs font-medium border ${
              cohort === "transfer"
                ? "border-[#10B981] bg-[#10B981]/15 text-[#10B981]"
                : "border-[#1E293B] bg-[#0B0F17] text-[#94A3B8]"
            }`}
          >
            Separate-File Transfer Benchmark (Dataset B • 9,956)
          </button>
        </div>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard
          label="ROC-AUC"
          value={activeMetrics ? activeMetrics.roc_auc.toFixed(4) : "—"}
          accent="cyan"
          icon={<BarChart3 className="h-3.5 w-3.5" />}
          subtext={cohort === "test" ? "Legacy operational evaluation" : "Separate-file transfer benchmark"}
        />
        <KpiCard
          label="PR-AUC"
          value={activeMetrics ? activeMetrics.pr_auc.toFixed(4) : "—"}
          accent="blue"
          icon={<Scale className="h-3.5 w-3.5" />}
          subtext={`Positive rate: ${
            activeMetrics
              ? ((activeMetrics.actual_positives / activeMetrics.total_evaluated) * 100).toFixed(2)
              : "—"
          }%`}
        />
        <KpiCard
          label="F1 Score"
          value={activeMetrics ? activeMetrics.f1_score.toFixed(4) : "—"}
          accent="green"
          icon={<Cpu className="h-3.5 w-3.5" />}
          subtext={`Precision ${(activeMetrics?.precision ?? 0 * 100).toFixed(3)} • Recall ${(activeMetrics?.recall ?? 0).toFixed(3)}`}
        />
        <KpiCard
          label="Optimal Threshold"
          value={activeMetrics ? activeMetrics.threshold_used.toFixed(2) : "—"}
          accent="amber"
          icon={<Layers className="h-3.5 w-3.5" />}
          subtext={`Val F1: ${activeModelObj?.val_f1_score.toFixed(4) ?? "—"}`}
        />
      </div>

      {/* ROC & Precision-Recall Curves */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="xl:col-span-6">
          <ChartContainer
            title="Receiver Operating Characteristic (ROC) Curve"
            subtitle={
              showPersistedCurves
                ? `Computed from ${data.curves.sample_count?.toLocaleString()} holdout consumer scores (AUC = ${data.curves.roc_auc})`
                : "Per-consumer curve coordinates unavailable for this selection"
            }
          >
            {!showPersistedCurves ? (
              <StatePanel
                state="insufficient_data"
                title="Per-consumer curve array not persisted"
                message="Curve coordinates are computed from persisted holdout scores in consumer_anomaly_rankings.csv (Isolation Forest • Holdout Test). Aggregate ROC-AUC and PR-AUC metrics are shown above without fabricating curve points."
              />
            ) : (
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart
                    data={data.curves.roc_points}
                    margin={{ top: 10, right: 16, bottom: 24, left: 8 }}
                  >
                    <CartesianGrid stroke="#1E293B" strokeDasharray="3 3" />
                    <XAxis
                      dataKey="fpr"
                      type="number"
                      domain={[0, 1]}
                      tick={{ fill: "#64748B", fontSize: 10 }}
                      label={{
                        value: "False Positive Rate (FPR)",
                        position: "insideBottom",
                        offset: -12,
                        fill: "#64748B",
                        fontSize: 10,
                      }}
                    />
                    <YAxis
                      domain={[0, 1]}
                      tick={{ fill: "#64748B", fontSize: 10 }}
                      width={46}
                      label={{
                        value: "True Positive Rate",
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
                    <Legend wrapperStyle={{ fontSize: "11px", paddingTop: "14px" }} />
                    <Area
                      type="monotone"
                      dataKey="tpr"
                      name={`ROC Curve (AUC=${data.curves.roc_auc})`}
                      stroke="#06B6D4"
                      fill="#06B6D4"
                      fillOpacity={0.15}
                      strokeWidth={2}
                      isAnimationActive={false}
                    />
                    <ReferenceLine
                      segment={[
                        { x: 0, y: 0 },
                        { x: 1, y: 1 },
                      ]}
                      stroke="#64748B"
                      strokeDasharray="4 4"
                      label={{
                        value: "Random (AUC=0.50)",
                        fill: "#64748B",
                        fontSize: 10,
                        position: "insideBottomRight",
                      }}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            )}
          </ChartContainer>
        </div>

        <div className="xl:col-span-6">
          <ChartContainer
            title="Precision-Recall (PR) Curve"
            subtitle={
              showPersistedCurves
                ? `${data.curves.provenance ?? "Persisted holdout"} • AP=${data.curves.average_precision ?? data.curves.pr_auc} • Trapz PR-AUC=${data.curves.trapezoidal_pr_auc ?? "N/A"}`
                : "Per-consumer PR curve coordinates unavailable for this selection"
            }
          >
            {!showPersistedCurves ? (
              <StatePanel
                state="insufficient_data"
                title="Per-consumer PR curve array not persisted"
                message="Switch to Isolation Forest + Holdout Test (data.csv) to inspect the persisted score-level PR curve."
              />
            ) : (
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart
                    data={data.curves.pr_points}
                    margin={{ top: 10, right: 16, bottom: 24, left: 8 }}
                  >
                    <CartesianGrid stroke="#1E293B" strokeDasharray="3 3" />
                    <XAxis
                      dataKey="recall"
                      type="number"
                      domain={[0, 1]}
                      tick={{ fill: "#64748B", fontSize: 10 }}
                      label={{
                        value: "Recall",
                        position: "insideBottom",
                        offset: -12,
                        fill: "#64748B",
                        fontSize: 10,
                      }}
                    />
                    <YAxis
                      domain={[0, 1]}
                      tick={{ fill: "#64748B", fontSize: 10 }}
                      width={46}
                      label={{
                        value: "Precision",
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
                    <Legend wrapperStyle={{ fontSize: "11px", paddingTop: "14px" }} />
                    <Line
                      type="monotone"
                      dataKey="precision"
                      name={`PR Curve (AP=${data.curves.average_precision ?? data.curves.pr_auc}, Trapz=${data.curves.trapezoidal_pr_auc ?? "N/A"})`}
                      stroke="#3B82F6"
                      strokeWidth={2}
                      dot={false}
                      isAnimationActive={false}
                    />
                    <ReferenceLine
                      y={0.0853}
                      stroke="#64748B"
                      strokeDasharray="4 4"
                      label={{
                        value: "Random Baseline (0.0853)",
                        fill: "#64748B",
                        fontSize: 10,
                        position: "insideTopRight",
                      }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </ChartContainer>
        </div>
      </div>

      {/* Model Comparison & Transfer Evaluation + Limitations */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="xl:col-span-7">
          <ChartContainer
            title="Model Comparison & Separate-File Transfer Benchmark"
            subtitle="Legacy operational evaluation (data.csv) vs. Separate-file transfer (Electricity_Theft_Data.csv)"
          >
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={comparisonData} margin={{ top: 8, right: 16, bottom: 24, left: 8 }}>
                  <CartesianGrid stroke="#1E293B" strokeDasharray="3 3" />
                  <XAxis
                    dataKey="metric"
                    tick={{ fill: "#94A3B8", fontSize: 10 }}
                    label={{
                      value: "Evaluation Metric",
                      position: "insideBottom",
                      offset: -12,
                      fill: "#64748B",
                      fontSize: 10,
                    }}
                  />
                  <YAxis domain={[0, 1]} tick={{ fill: "#64748B", fontSize: 10 }} width={42} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#111827",
                      borderColor: "#334155",
                      fontSize: "11px",
                      color: "#F8FAFC",
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: "11px", paddingTop: "14px" }} />
                  <Bar dataKey="iforest_test" name="IForest (Test)" fill="#06B6D4" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                  <Bar dataKey="iforest_ood" name="IForest (OOD)" fill="#10B981" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                  <Bar dataKey="stat_test" name="Stat (Test)" fill="#3B82F6" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                  <Bar dataKey="stat_ood" name="Stat (OOD)" fill="#F59E0B" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </ChartContainer>
        </div>

        <div className="xl:col-span-5">
          <ChartContainer
            title="Analytical Limitations & Transfer Governance"
            subtitle="Documented constraints from model evaluation & dataset compatibility"
            action={<StatusBadge label="Governance" status="warning" />}
          >
            <ul className="space-y-2.5 text-xs text-[#94A3B8]">
              <li className="rounded border border-[#1E293B] bg-[#0B0F17] p-2.5">
                <span className="font-semibold text-[#F8FAFC]">Candidate Proxy Labels:</span>{" "}
                Labels (`FLAG` 8.53%, `CHK_STATE` 14.0%) apply across entire multi-month histories, not individual days.
              </li>
              <li className="rounded border border-[#1E293B] bg-[#0B0F17] p-2.5">
                <span className="font-semibold text-[#F8FAFC]">Domain Shift (OOD):</span>{" "}
                `Electricity_Theft_Data.csv` spans 365 days in 2015 with 1,442 negative values, whereas `data.csv` spans 1,034 days with zero negatives.
              </li>
              <li className="rounded border border-[#1E293B] bg-[#0B0F17] p-2.5">
                <span className="font-semibold text-[#F8FAFC]">Daily Sampling Limit:</span>{" "}
                Both benchmarks provide 1 scalar/day; sub-daily load shapes, voltage, and power factor are unavailable.
              </li>
            </ul>
          </ChartContainer>
        </div>
      </div>
    </div>
  );
}
