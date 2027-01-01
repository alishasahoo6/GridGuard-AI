"use client";

import React, { useEffect, useState } from "react";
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

function numeric(value: unknown) {
  if (typeof value !== "number" && (typeof value !== "string" || !value.trim())) return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function display(value: unknown, suffix = "") {
  const n = numeric(value);
  return n === null ? "—" : n.toLocaleString("en-US", { maximumFractionDigits: 6 }) + suffix;
}

const ARCHITECTURE_STAGES = [
  {
    stage: "1. Ingestion & Hygiene",
    module: "src/data/adapters.py",
    detail: "Chronological date sorting, schema validation, malformed row quarantine.",
    accent: "var(--accent-cyan)",
  },
  {
    stage: "2. Feature & ML Scoring",
    module: "src/features/ & src/detection/",
    detail: "27 profile features, Isolation Forest + Robust Statistical anomaly detectors.",
    accent: "var(--accent-blue)",
  },
  {
    stage: "3. Causal & Energy Balance",
    module: "src/classification/ & src/energy_accounting/",
    detail: "Multi-hypothesis cause disambiguation, priority tiers, transformer reconciliation.",
    accent: "var(--accent-green)",
  },
  {
    stage: "4. API & Operations UI",
    module: "src/api/ & frontend/",
    detail: "Versioned FastAPI REST layer serving Next.js enterprise control room.",
    accent: "var(--accent-amber)",
  },
];

export default function DataHealthPage() {
  const [data, setData] = useState<DataHealthResponse | null>(null);
  const [selectedDs, setSelectedDs] = useState<"data.csv" | "Electricity_Theft_Data.csv">("data.csv");
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [retryTick, setRetryTick] = useState<number>(0);

  useEffect(() => {
    let active = true;
    gridGuardApi
      .getDataHealth()
      .then((res) => {
        if (!active) return;
        setData(res);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load data health");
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

  if (loading) return <StatePanel state="loading" title="Loading architecture & data quality audit" />;
  if (error) return <StatePanel state="error" message={error} onRetry={handleRetry} />;
  if (!data) return <StatePanel state="empty" />;

  const dsMeta = data.dataset_inspection[selectedDs] ?? {};
  const qualityList = Array.isArray(data.data_quality_report) ? data.data_quality_report : [];
  const qualityMeta =
    qualityList.find((q) => String(q["dataset_name"]) === selectedDs) ?? {};
  const compatRec = String(data.dataset_compatibility["architectural_recommendation"] ?? "");

  const qualityChartData = qualityList.map((q) => ({
    dataset: String(q["dataset_name"] ?? ""),
    missing_pct: numeric(q["missingness_before_pct"]),
    zero_pct: numeric(data.dataset_inspection[String(q.dataset_name)]?.zero_consumption_pct),
    calendar_cov: numeric(q["calendar_coverage_pct"]),
  }));
  const quarantined = numeric(qualityMeta.quarantined_rows);

  const qColumns: ColumnDef<Record<string, unknown>>[] = [
    {
      key: "source_dataset",
      header: "Source Dataset",
      render: (r) => <span className="font-mono-telemetry text-[var(--accent-cyan)]">{String(r["source_dataset"] ?? "")}</span>,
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
      render: (r) => <span className="font-mono-telemetry text-[var(--text-muted)]">{String(r["raw_id"] || "<MISSING>")}</span>,
    },
    {
      key: "quarantine_reason",
      header: "Quarantine Reason",
      render: (r) => (
        <span className="block min-w-[160px] whitespace-normal break-words text-xs text-[var(--accent-amber)]">
          {String(r["quarantine_reason"] ?? "")}
        </span>
      ),
    },
  ];

  return (
    <div className="space-y-4">
      {compatRec && (
        <div className="gg-banner-cyan rounded-lg px-3.5 py-2 text-[11px]">
          {compatRec}
        </div>
      )}

      <ChartContainer
        title="GridGuard AI Pipeline Architecture"
        subtitle="End-to-end separation of ingestion hygiene, ML detection, causal assessment, and API delivery"
        action={<StatusBadge label="4-Stage Pipeline" status="info" />}
      >
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {ARCHITECTURE_STAGES.map((st, idx) => (
            <div key={st.stage} className="relative flex items-stretch gap-2">
              <div
                style={{ borderTopWidth: 2, borderTopColor: st.accent }}
                className="min-w-0 flex-1 wrap-anywhere rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3"
              >
                <div className="text-xs font-semibold text-[var(--text-primary)]">{st.stage}</div>
                <div className="mt-0.5 font-mono-telemetry text-[10px] text-[var(--accent-cyan)]">
                  {st.module}
                </div>
                <p className="mt-1.5 text-[11px] text-[var(--text-secondary)]">{st.detail}</p>
              </div>
              {idx < ARCHITECTURE_STAGES.length - 1 && (
                <div className="hidden items-center text-[var(--border-light)] md:flex">
                  <ArrowRight className="h-4 w-4" />
                </div>
              )}
            </div>
          ))}
        </div>
      </ChartContainer>

      <div
        style={{ boxShadow: "var(--shadow-card)" }}
        className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3"
      >
        <span className="text-xs font-semibold text-[var(--text-secondary)]">
          Audited Raw Cohort:
        </span>
        <div className="flex flex-wrap items-center gap-2">
          {(["data.csv", "Electricity_Theft_Data.csv"] as const).map((ds) => (
            <button
              key={ds}
              type="button"
              onClick={() => setSelectedDs(ds)}
              style={
                selectedDs === ds
                  ? {
                      backgroundColor: "var(--badge-info-bg)",
                      borderColor: "var(--accent-cyan)",
                      color: "var(--accent-cyan)",
                    }
                  : undefined
              }
              className={`rounded-md border px-3 py-1.5 font-mono-telemetry text-xs ${
                selectedDs === ds
                  ? ""
                  : "border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              {ds}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard
          label="Retained Consumers"
          value={display(qualityMeta["retained_consumers"])}
          accent="cyan"
          icon={<Database className="h-3.5 w-3.5" />}
          subtext={`${display(dsMeta.date_columns_count)} calendar days`}
        />
        <KpiCard
          label="Missingness Rate"
          value={`${display(dsMeta["missing_consumption_pct"], "%")}`}
          accent="amber"
          icon={<FileWarning className="h-3.5 w-3.5" />}
          subtext="Preserved as null (not imputed)"
        />
        <KpiCard
          label="Zero-Reading Rate"
          value={`${display(dsMeta["zero_consumption_pct"], "%")}`}
          accent="blue"
          icon={<Layers className="h-3.5 w-3.5" />}
          subtext={`Negatives: ${display(dsMeta["negative_consumption_cells"])}`}
        />
        <KpiCard
          label="Quarantined Rows"
          value={display(quarantined)}
          accent={quarantined === null ? "none" : quarantined > 0 ? "red" : "green"}
          icon={<ShieldCheck className="h-3.5 w-3.5" />}
          subtext={`Calendar coverage: ${display(qualityMeta["calendar_coverage_pct"], "%")}`}
        />
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="min-w-0 xl:col-span-5">
          <ChartContainer
            title="Cross-Dataset Missingness & Zero-Reading Audit"
            subtitle="Comparison of data.csv (2014–2016) vs. Electricity_Theft_Data.csv (2015)"
          >
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={qualityChartData} margin={{ top: 8, right: 16, bottom: 24, left: 8 }}>
                  <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="3 3" />
                  <XAxis
                    dataKey="dataset"
                    tick={{ fill: "var(--chart-tick)", fontSize: 10 }}
                    stroke="var(--chart-axis)"
                    label={{
                      value: "Dataset Cohort",
                      position: "insideBottom",
                      offset: -12,
                      fill: "var(--chart-tick)",
                      fontSize: 10,
                    }}
                  />
                  <YAxis
                    domain={[0, 100]}
                    tick={{ fill: "var(--chart-tick)", fontSize: 10 }}
                    stroke="var(--chart-axis)"
                    width={46}
                    label={{
                      value: "Percentage (%)",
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
                  <Bar dataKey="missing_pct" name="Missing Cells (%)" fill="var(--accent-amber)" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                  <Bar dataKey="zero_pct" name="Zero Cells (%)" fill="var(--accent-cyan)" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                  <Bar dataKey="calendar_cov" name="Calendar Coverage (%)" fill="var(--accent-green)" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </ChartContainer>
        </div>

        <div className="min-w-0 xl:col-span-7">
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
