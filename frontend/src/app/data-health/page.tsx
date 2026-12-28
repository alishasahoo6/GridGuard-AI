"use client";

import React, { useCallback, useEffect, useState } from "react";
import { ArrowRight, Database, FileWarning, Layers, ShieldCheck } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { DataHealthResponse, gridGuardApi } from "@/lib/api";
import { KpiCard } from "@/components/ui/KpiCard";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { StatePanel } from "@/components/ui/StatePanel";
import { ChartContainer } from "@/components/ui/ChartContainer";
import { ColumnDef, DataTable } from "@/components/ui/DataTable";

const ARCHITECTURE_STAGES = [
  {
    stage: "1. Ingestion & Hygiene",
    module: "src/data/adapters.py",
    detail: "Chronological date sorting, schema validation, malformed row quarantine.",
    color: "border-t-[#06B6D4]",
  },
  {
    stage: "2. Feature & ML Scoring",
    module: "src/features/ & src/detection/",
    detail: "27 profile features, Isolation Forest + Robust Statistical anomaly detectors.",
    color: "border-t-[#3B82F6]",
  },
  {
    stage: "3. Causal & Energy Balance",
    module: "src/classification/ & src/energy_accounting/",
    detail: "Multi-hypothesis cause disambiguation, priority tiers, transformer reconciliation.",
    color: "border-t-[#10B981]",
  },
  {
    stage: "4. API & Operations UI",
    module: "src/api/ & frontend/",
    detail: "Versioned FastAPI REST layer serving Next.js enterprise control room.",
    color: "border-t-[#F59E0B]",
  },
];

export default function DataHealthPage() {
  const [data, setData] = useState<DataHealthResponse | null>(null);
  const [selectedDs, setSelectedDs] = useState<"data.csv" | "Electricity_Theft_Data.csv">("data.csv");
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const loadDataHealth = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await gridGuardApi.getDataHealth();
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load data health");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDataHealth();
  }, [loadDataHealth]);

  if (loading) return <StatePanel state="loading" title="Loading architecture & data quality audit" />;
  if (error) return <StatePanel state="error" message={error} onRetry={loadDataHealth} />;
  if (!data) return <StatePanel state="empty" />;

  const dsMeta = data.dataset_inspection[selectedDs] ?? {};
  const qualityList = Array.isArray(data.data_quality_report) ? data.data_quality_report : [];
  const qualityMeta =
    qualityList.find((q) => String(q["dataset_name"]) === selectedDs) ?? {};
  const compatRec = String(data.dataset_compatibility["architectural_recommendation"] ?? "");

  const qualityChartData = qualityList.map((q) => ({
    dataset: String(q["dataset_name"] ?? ""),
    missing_pct: Number(q["missingness_before_pct"] ?? 0),
    zero_pct:
      Number(q["retained_consumers"] ?? 0) > 0 && String(q["dataset_name"]) === "data.csv"
        ? Number(data.dataset_inspection["data.csv"]?.["zero_consumption_pct"] ?? 0)
        : Number(data.dataset_inspection["Electricity_Theft_Data.csv"]?.["zero_consumption_pct"] ?? 0),
    calendar_cov: Number(q["calendar_coverage_pct"] ?? 0),
  }));

  const qColumns: ColumnDef<Record<string, unknown>>[] = [
    {
      key: "source_dataset",
      header: "Source Dataset",
      render: (r) => <span className="font-mono-telemetry text-[#06B6D4]">{String(r["source_dataset"] ?? "")}</span>,
    },
    {
      key: "raw_row_index",
      header: "Row Index",
      align: "right",
      render: (r) => <span className="font-mono-telemetry">{String(r["raw_row_index"] ?? "")}</span>,
    },
    {
      key: "raw_id",
      header: "Raw ID",
      render: (r) => <span className="font-mono-telemetry text-[#64748B]">{String(r["raw_id"] || "<MISSING>")}</span>,
    },
    {
      key: "quarantine_reason",
      header: "Quarantine Reason",
      render: (r) => <span className="text-xs text-[#F59E0B]">{String(r["quarantine_reason"] ?? "")}</span>,
    },
  ];

  return (
    <div className="space-y-4">
      {compatRec && (
        <div className="rounded-lg border border-cyan-500/30 bg-cyan-500/10 px-3.5 py-2 text-[11px] text-cyan-200">
          {compatRec}
        </div>
      )}

      {/* System Architecture Pipeline Diagram */}
      <ChartContainer
        title="GridGuard AI Pipeline Architecture"
        subtitle="End-to-end separation of ingestion hygiene, ML detection, causal assessment, and API delivery"
        action={<StatusBadge label="4-Stage Pipeline" status="info" />}
      >
        <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
          {ARCHITECTURE_STAGES.map((st, idx) => (
            <div key={st.stage} className="relative flex items-stretch gap-2">
              <div
                className={`flex-1 rounded-md border border-[#1E293B] border-t-2 bg-[#0B0F17] p-3 ${st.color}`}
              >
                <div className="text-xs font-semibold text-[#F8FAFC]">{st.stage}</div>
                <div className="mt-0.5 font-mono-telemetry text-[10px] text-[#06B6D4]">
                  {st.module}
                </div>
                <p className="mt-1.5 text-[11px] text-[#94A3B8]">{st.detail}</p>
              </div>
              {idx < ARCHITECTURE_STAGES.length - 1 && (
                <div className="hidden items-center text-[#334155] md:flex">
                  <ArrowRight className="h-4 w-4" />
                </div>
              )}
            </div>
          ))}
        </div>
      </ChartContainer>

      {/* Dataset Selector */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#1E293B] bg-[#111827] p-3">
        <span className="text-xs font-semibold text-[#94A3B8]">
          Audited Raw Cohort:
        </span>
        <div className="flex items-center gap-2">
          {(["data.csv", "Electricity_Theft_Data.csv"] as const).map((ds) => (
            <button
              key={ds}
              type="button"
              onClick={() => setSelectedDs(ds)}
              className={`rounded-md border px-3 py-1.5 font-mono-telemetry text-xs ${
                selectedDs === ds
                  ? "border-[#06B6D4] bg-[#06B6D4]/15 text-[#06B6D4]"
                  : "border-[#1E293B] bg-[#0B0F17] text-[#94A3B8]"
              }`}
            >
              {ds}
            </button>
          ))}
        </div>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard
          label="Retained Consumers"
          value={Number(qualityMeta["retained_consumers"] ?? 0).toLocaleString()}
          accent="cyan"
          icon={<Database className="h-3.5 w-3.5" />}
          subtext={`${Number(dsMeta["date_columns_count"] ?? 0)} calendar days`}
        />
        <KpiCard
          label="Missingness Rate"
          value={`${Number(dsMeta["missing_consumption_pct"] ?? 0)}%`}
          accent="amber"
          icon={<FileWarning className="h-3.5 w-3.5" />}
          subtext="Preserved as null (not imputed)"
        />
        <KpiCard
          label="Zero-Reading Rate"
          value={`${Number(dsMeta["zero_consumption_pct"] ?? 0)}%`}
          accent="blue"
          icon={<Layers className="h-3.5 w-3.5" />}
          subtext={`Negatives: ${Number(dsMeta["negative_consumption_cells"] ?? 0).toLocaleString()}`}
        />
        <KpiCard
          label="Quarantined Rows"
          value={Number(qualityMeta["quarantined_rows"] ?? 0)}
          accent={Number(qualityMeta["quarantined_rows"] ?? 0) > 0 ? "red" : "green"}
          icon={<ShieldCheck className="h-3.5 w-3.5" />}
          subtext={`Calendar coverage: ${Number(qualityMeta["calendar_coverage_pct"] ?? 0)}%`}
        />
      </div>

      {/* Missingness & Quality Comparison + Quarantined Records */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="xl:col-span-6">
          <ChartContainer
            title="Cross-Dataset Missingness & Zero-Reading Audit"
            subtitle="Comparison of data.csv (2014–2016) vs. Electricity_Theft_Data.csv (2015)"
          >
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={qualityChartData} margin={{ top: 8, right: 16, bottom: 24, left: 8 }}>
                  <CartesianGrid stroke="#1E293B" strokeDasharray="3 3" />
                  <XAxis
                    dataKey="dataset"
                    tick={{ fill: "#94A3B8", fontSize: 10 }}
                    label={{
                      value: "Dataset Cohort",
                      position: "insideBottom",
                      offset: -12,
                      fill: "#64748B",
                      fontSize: 10,
                    }}
                  />
                  <YAxis
                    domain={[0, 100]}
                    tick={{ fill: "#64748B", fontSize: 10 }}
                    width={46}
                    label={{
                      value: "Percentage (%)",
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
                  <Bar dataKey="missing_pct" name="Missing Cells (%)" fill="#F59E0B" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                  <Bar dataKey="zero_pct" name="Zero Cells (%)" fill="#06B6D4" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                  <Bar dataKey="calendar_cov" name="Calendar Coverage (%)" fill="#10B981" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </ChartContainer>
        </div>

        <div className="xl:col-span-6">
          <ChartContainer
            title="Quarantined Records Ledger"
            subtitle="Malformed rows excluded before feature extraction (quarantined_records.csv)"
            action={<StatusBadge label={`${data.quarantined_records.length} Quarantined`} status="warning" />}
          >
            {data.quarantined_records.length === 0 ? (
              <StatePanel
                state="empty"
                title="No quarantined rows"
                message="All inspected rows passed schema quarantine gates."
              />
            ) : (
              <DataTable
                columns={qColumns}
                rows={data.quarantined_records}
                rowKey={(r) => `${r["source_dataset"]}_${r["raw_row_index"]}`}
              />
            )}
          </ChartContainer>
        </div>
      </div>
    </div>
  );
}
