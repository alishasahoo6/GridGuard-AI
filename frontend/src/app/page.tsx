"use client";

import React, { useCallback, useEffect, useState } from "react";
import { ReviewForm, SgccEvidence, SgccExamples } from "@/components/ResearchEvidence";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  ChevronLeft,
  ChevronRight,
  Download,
  FileText,
  Search,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  ConsumerProfileResponse,
  ConsumerRankingItem,
  ConsumerTimeSeriesResponse,
  InvestigationResponse,
  gridGuardApi,
} from "@/lib/api";
import { KpiCard } from "@/components/ui/KpiCard";
import { BadgeStatus, StatusBadge } from "@/components/ui/StatusBadge";
import { StatePanel } from "@/components/ui/StatePanel";
import { ColumnDef, DataTable } from "@/components/ui/DataTable";
import { ChartContainer } from "@/components/ui/ChartContainer";
import { TruncatedId } from "@/components/ui/TruncatedId";

const PAGE_SIZE = 15;
const PRIORITIES = ["ALL", "CRITICAL", "HIGH", "MEDIUM", "LOW", "ROUTINE"] as const;

function priorityBadgeStatus(prio?: string | null): BadgeStatus {
  const p = (prio ?? "").toUpperCase();
  if (p === "CRITICAL" || p === "HIGH") return "critical";
  if (p === "MEDIUM") return "warning";
  if (p === "LOW" || p === "ROUTINE") return "success";
  return "info";
}

export default function ConsumerDossierPage() {
  const [items, setItems] = useState<ConsumerRankingItem[]>([]);
  const [totalCount, setTotalCount] = useState<number>(0);
  const [globalTotalCount, setGlobalTotalCount] = useState<number>(0);
  const [globalPriorityCounts, setGlobalPriorityCounts] = useState<Record<string, number>>({});
  const [disclosure, setDisclosure] = useState<string>("");
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  // Filters & Pagination
  const [searchInput, setSearchInput] = useState<string>("");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [priorityFilter, setPriorityFilter] = useState<string>("ALL");
  const [page, setPage] = useState<number>(0);

  // Selected Consumer Investigation Workspace
  const [selected, setSelected] = useState<ConsumerRankingItem | null>(null);
  const [outOfCohortProfile, setOutOfCohortProfile] = useState<ConsumerProfileResponse | null>(null);
  const [tsData, setTsData] = useState<ConsumerTimeSeriesResponse | null>(null);
  const [investigation, setInvestigation] = useState<InvestigationResponse | null>(null);
  const [detailLoading, setDetailLoading] = useState<boolean>(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [exportingPdf, setExportingPdf] = useState<boolean>(false);

  const [retryTick, setRetryTick] = useState<number>(0);

  useEffect(() => {
    let active = true;
    gridGuardApi
      .getConsumerRankings({
        limit: PAGE_SIZE,
        offset: page * PAGE_SIZE,
        search: searchQuery || undefined,
        priority: priorityFilter === "ALL" ? undefined : priorityFilter,
      })
      .then((res) => {
        if (!active) return;
        setItems(res.items);
        setTotalCount(res.total_count);
        setGlobalTotalCount(res.global_total_count || res.total_count);
        setGlobalPriorityCounts(res.global_priority_counts ?? res.priority_counts ?? {});
        setDisclosure(res.disclosure);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load rankings");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [page, searchQuery, priorityFilter, retryTick]);

  const loadRankings = useCallback(() => {
    setLoading(true);
    setError(null);
    setRetryTick((n) => n + 1);
  }, []);

  const openInvestigation = useCallback(async (item: ConsumerRankingItem) => {
    setSelected(item);
    setOutOfCohortProfile(null);
    setDetailLoading(true);
    setDetailError(null);
    setTsData(null);
    setInvestigation(null);
    try {
      const [tsRes, invRes] = await Promise.all([
        gridGuardApi.getConsumerTimeSeries(item.consumer_id, 365),
        gridGuardApi.createInvestigation(item.consumer_id, false),
      ]);
      setTsData(tsRes);
      setInvestigation(invRes);
    } catch (err) {
      setDetailError(err instanceof Error ? err.message : "Failed to load investigation");
    } finally {
      setDetailLoading(false);
    }
  }, []);

  const openOutOfCohortConsumer = useCallback(async (consumerId: string) => {
    setSelected({
      consumer_id: consumerId,
      anomaly_score: 0,
      anomaly_rank: null,
      review_priority: null,
    });
    setDetailLoading(true);
    setDetailError(null);
    setTsData(null);
    setInvestigation(null);
    setOutOfCohortProfile(null);
    try {
      const [profRes, tsRes] = await Promise.all([
        gridGuardApi.getConsumerProfile(consumerId),
        gridGuardApi.getConsumerTimeSeries(consumerId, 365),
      ]);
      setOutOfCohortProfile(profRes);
      setTsData(tsRes);
    } catch (err) {
      setDetailError(err instanceof Error ? err.message : "Consumer not found in any dataset");
    } finally {
      setDetailLoading(false);
    }
  }, []);

  // Auto-select from ?consumer_id= query param or first row on initial load
  useEffect(() => {
    if (selected) return;
    let active = true;
    const params = typeof window !== "undefined" ? new URLSearchParams(window.location.search) : null;
    const targetId = params?.get("consumer_id");
    if (targetId) {
      const matched = items.find((it) => it.consumer_id === targetId);
      if (matched) {
        queueMicrotask(() => {
          if (active) void openInvestigation(matched);
        });
      } else if (!loading) {
        queueMicrotask(() => {
          if (!active) return;
          setSearchInput(targetId);
          setSearchQuery(targetId);
          void openOutOfCohortConsumer(targetId);
        });
      }
      return () => {
        active = false;
      };
    }
    if (items.length > 0) {
      queueMicrotask(() => {
        if (active) void openInvestigation(items[0]);
      });
    }
    return () => {
      active = false;
    };
  }, [items, loading, selected, openInvestigation, openOutOfCohortConsumer]);

  const handleResetFilters = () => {
    setSearchInput("");
    setSearchQuery("");
    setPriorityFilter("ALL");
    setPage(0);
    setOutOfCohortProfile(null);
  };

  const handleExportPdf = async () => {
    if (!selected) return;
    setExportingPdf(true);
    try {
      const res = await gridGuardApi.createInvestigation(selected.consumer_id, true);
      setInvestigation(res);
      if (res.pdf_filename) {
        window.open(gridGuardApi.getReportDownloadUrl(res.pdf_filename), "_blank");
      }
    } catch (err) {
      setDetailError(err instanceof Error ? err.message : "PDF export failed");
    } finally {
      setExportingPdf(false);
    }
  };

  const handleExportJson = () => {
    if (!investigation) return;
    const blob = new Blob([JSON.stringify(investigation.report, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `investigation_${investigation.report.consumer_id}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const totalPages = Math.max(1, Math.ceil(totalCount / PAGE_SIZE));
  const criticalCount = globalPriorityCounts["CRITICAL"] ?? 0;

  const columns: ColumnDef<ConsumerRankingItem>[] = [
    {
      key: "rank",
      header: "#",
      render: (r) => (
        <span className="font-mono-telemetry text-[var(--text-muted)]">
          {r.anomaly_rank ?? "—"}
        </span>
      ),
    },
    {
      key: "consumer_id",
      header: "Consumer ID",
      render: (r) => (
        <TruncatedId id={r.consumer_id} className="text-[var(--accent-cyan)]" />
      ),
    },
    {
      key: "anomaly_score",
      header: "Score",
      align: "right",
      render: (r) => (
        <span className="font-mono-telemetry font-medium text-[var(--text-primary)]">
          {r.anomaly_score.toFixed(4)}
        </span>
      ),
    },
    {
      key: "priority",
      header: "Priority",
      render: (r) => {
        const label = (r.review_priority ?? r.anomaly_severity ?? "UNKNOWN").toUpperCase();
        return <StatusBadge label={label} status={priorityBadgeStatus(label)} />;
      },
    },
    {
      key: "mean_consumption",
      header: "Mean",
      align: "right",
      render: (r) => (
        <span
          title="Raw consumption units/day (historical datasets do not document physical units)"
          className="font-mono-telemetry text-[var(--text-secondary)]"
        >
          {r.mean_consumption !== null && r.mean_consumption !== undefined
            ? r.mean_consumption.toFixed(2)
            : "—"}
        </span>
      ),
    },
    {
      key: "valid_days",
      header: "Days",
      align: "right",
      render: (r) => (
        <span title="Valid calendar days observed" className="font-mono-telemetry text-[var(--text-secondary)]">
          {r.valid_days_count ?? "—"}
        </span>
      ),
    },
  ];

  const chartData = (tsData?.points ?? []).map((pt) => {
    const flag = pt.data_quality_flags ?? "VALID";
    const isAnomaly =
      flag === "ZERO_READING" ||
      flag === "NEGATIVE_READING" ||
      flag === "OUTLIER_HIGH";
    return {
      timestamp: pt.timestamp,
      consumption: pt.consumption_value,
      anomalyMarker: isAnomaly ? pt.consumption_value : null,
      qualityFlag: flag,
    };
  });

  const report = investigation?.report;
  const hasInsufficientBaseline =
    selected !== null &&
    selected.valid_days_count !== null &&
    selected.valid_days_count !== undefined &&
    selected.valid_days_count < 30;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-xs text-[var(--text-muted)]">
          SGCC historical daily consumption cohorts (separate from Indian CEEW telemetry)
        </span>
        <Link
          href="/ceew"
          style={{
            backgroundColor: "var(--badge-info-bg)",
            borderColor: "var(--badge-info-border)",
            color: "var(--badge-info-text)",
          }}
          className="inline-flex items-center gap-1 rounded-md border px-2.5 py-1 text-xs font-medium hover:opacity-90"
        >
          Open Indian CEEW Workspace →
        </Link>
      </div>
      <SgccExamples />
      {disclosure && (
        <div className="gg-banner-amber rounded-lg px-3.5 py-2 text-[11px]">
          {disclosure} Historical datasets (<code className="font-mono-telemetry">data.csv</code> / <code className="font-mono-telemetry">Electricity_Theft_Data.csv</code>) do not document physical units; values are reported in raw consumption units/day.
        </div>
      )}

      {/* Compact 4-Card KPI Strip */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard
          label="Ranked Consumers"
          value={loading ? "—" : globalTotalCount.toLocaleString()}
          accent="cyan"
          icon={<Activity className="h-3.5 w-3.5" />}
          helpText="Total consumers in evaluated holdout ranking cohort (consumer_anomaly_rankings.csv)"
          subtext={
            searchQuery || priorityFilter !== "ALL"
              ? `Filtered: ${totalCount.toLocaleString()} matching`
              : "Ensemble anomaly rankings"
          }
        />
        <KpiCard
          label="Critical Priority"
          value={loading ? "—" : criticalCount.toLocaleString()}
          accent="red"
          icon={<ShieldAlert className="h-3.5 w-3.5" />}
          helpText="Consumers assigned CRITICAL review_priority"
          subtext="Requires field verification"
        />
        <KpiCard
          label="Active Consumer"
          value={selected ? `${selected.consumer_id.slice(0, 8)}…` : "None"}
          accent="blue"
          icon={<ShieldCheck className="h-3.5 w-3.5" />}
          subtext={selected ? `Rank #${selected.anomaly_rank ?? "—"}` : "Select a row"}
        />
        <KpiCard
          label="Backend Status"
          value={error ? "OFFLINE" : loading ? "SYNCING" : "CONNECTED"}
          accent={error ? "red" : "green"}
          icon={<AlertTriangle className="h-3.5 w-3.5" />}
          subtext="FastAPI localhost:8000"
        />
      </div>

      {/* Main Split Workspace */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        {/* Left: Searchable & Paginated Rankings */}
        <div className="min-w-0 space-y-3 xl:col-span-6">
          <div
            style={{ boxShadow: "var(--shadow-card)" }}
            className="flex flex-wrap items-center gap-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5"
          >
            <div className="relative min-w-[160px] flex-1">
              <Search className="pointer-events-none absolute top-2.5 left-2.5 h-3.5 w-3.5 text-[var(--text-muted)]" />
              <input
                type="text"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    setPage(0);
                    setSearchQuery(searchInput.trim());
                  }
                }}
                placeholder="Search Consumer ID..."
                className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-input)] py-1.5 pr-2 pl-8 font-mono-telemetry text-xs text-[var(--text-primary)] placeholder-[var(--text-muted)] focus:border-[var(--accent-cyan)] focus:outline-none"
              />
            </div>
            <select
              value={priorityFilter}
              onChange={(e) => {
                setPage(0);
                setPriorityFilter(e.target.value);
              }}
              aria-label="Filter by priority"
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-input)] px-2.5 py-1.5 text-xs text-[var(--text-primary)] focus:border-[var(--accent-cyan)] focus:outline-none"
            >
              {PRIORITIES.map((p) => (
                <option key={p} value={p}>
                  {p === "ALL" ? "All Priorities" : p}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={() => {
                setPage(0);
                setSearchQuery(searchInput.trim());
              }}
              className="rounded-md border border-[var(--banner-cyan-border)] bg-[var(--banner-cyan-bg)] px-2.5 py-1.5 text-xs font-medium text-[var(--accent-cyan)] hover:opacity-90"
            >
              Apply
            </button>
            {(searchQuery || priorityFilter !== "ALL") && (
              <button
                type="button"
                onClick={handleResetFilters}
                className="rounded-md border border-[var(--border-light)] bg-[var(--bg-elevated)] px-2.5 py-1.5 text-xs font-medium text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              >
                Reset
              </button>
            )}
          </div>

          {loading ? (
            <StatePanel state="loading" />
          ) : error ? (
            <StatePanel state="error" message={error} onRetry={loadRankings} />
          ) : items.length === 0 ? (
            <div className="space-y-2">
              <StatePanel
                state="empty"
                title="Consumer not found in evaluated rankings"
                message="No evaluated holdout consumers match your current search or priority filter."
              />
              <button
                type="button"
                onClick={handleResetFilters}
                className="w-full rounded-md border border-[var(--border-light)] bg-[var(--bg-elevated)] py-1.5 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-hover)]"
              >
                Reset Filters
              </button>
            </div>
          ) : (
            <>
              <DataTable
                columns={columns}
                rows={items}
                rowKey={(r) => r.consumer_id}
                onRowClick={(r) => void openInvestigation(r)}
              />
              <div
                style={{ boxShadow: "var(--shadow-card)" }}
                className="flex items-center justify-between rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-xs text-[var(--text-secondary)]"
              >
                <span className="font-mono-telemetry">
                  Page {page + 1} of {totalPages} ({totalCount.toLocaleString()} total)
                </span>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    disabled={page === 0}
                    onClick={() => setPage((p) => Math.max(0, p - 1))}
                    className="inline-flex items-center gap-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs text-[var(--text-primary)] hover:bg-[var(--bg-hover)] disabled:opacity-40"
                  >
                    <ChevronLeft className="h-3.5 w-3.5" /> Prev
                  </button>
                  <button
                    type="button"
                    disabled={page + 1 >= totalPages}
                    onClick={() => setPage((p) => p + 1)}
                    className="inline-flex items-center gap-1 rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2 py-1 text-xs text-[var(--text-primary)] hover:bg-[var(--bg-hover)] disabled:opacity-40"
                  >
                    Next <ChevronRight className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            </>
          )}
        </div>

        {/* Right: Consumer Investigation Workspace */}
        <div className="min-w-0 space-y-4 xl:col-span-6">
          {!selected ? (
            <StatePanel
              state="empty"
              title="Select a consumer"
              message="Click any row in the rankings table to inspect its telemetry, cause assessment, and report exports."
            />
          ) : detailLoading ? (
            <StatePanel state="loading" title="Building forensic dossier" />
          ) : detailError ? (
            <StatePanel
              state="error"
              message={detailError}
              onRetry={() => void openInvestigation(selected)}
            />
          ) : (
            <>
              {/* Header & Report Exports */}
              <div
                style={{ boxShadow: "var(--shadow-card)" }}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4"
              >
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                      Investigation Dossier
                    </span>
                    {report ? (
                      <StatusBadge
                        label={report.inspection_priority}
                        status={priorityBadgeStatus(report.inspection_priority)}
                      />
                    ) : outOfCohortProfile ? (
                      <StatusBadge label="Not in evaluated ranking cohort" status="warning" />
                    ) : null}
                    {selected.source_dataset && (
                      <span className="font-mono-telemetry text-[11px] text-[var(--text-muted)]">
                        ({selected.source_dataset})
                      </span>
                    )}
                  </div>
                  <div className="mt-1">
                    <TruncatedId
                      id={selected.consumer_id}
                      head={12}
                      tail={8}
                      className="text-sm font-semibold text-[var(--text-primary)]"
                    />
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={handleExportJson}
                    disabled={!report}
                    className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border-light)] bg-[var(--bg-elevated)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] hover:bg-[var(--bg-hover)] disabled:opacity-40"
                  >
                    <Download className="h-3.5 w-3.5" /> JSON
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleExportPdf()}
                    disabled={exportingPdf || !report}
                    className="inline-flex items-center gap-1.5 rounded-md border border-[var(--banner-cyan-border)] bg-[var(--banner-cyan-bg)] px-3 py-1.5 text-xs font-medium text-[var(--accent-cyan)] hover:opacity-90 disabled:opacity-40"
                  >
                    <FileText className="h-3.5 w-3.5" />
                    {exportingPdf ? "Generating PDF..." : "Export PDF"}
                  </button>
                  <Link
                    href={`/exports?search=${encodeURIComponent(selected.consumer_id)}`}
                    className="inline-flex items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1.5 text-xs text-[var(--text-secondary)] hover:border-[var(--border-light)] hover:text-[var(--text-primary)]"
                  >
                    Archive
                  </Link>
                </div>
              </div>

              {selected && (selected.source_dataset ?? outOfCohortProfile?.source_dataset) === "data.csv" && <SgccEvidence key={selected.consumer_id} consumer={selected.consumer_id} />}
              {selected && (selected.source_dataset ?? outOfCohortProfile?.source_dataset) && <ReviewForm key={selected.consumer_id} cohort="sgcc" subject={(selected.source_dataset ?? outOfCohortProfile?.source_dataset)+":"+selected.consumer_id} />}
              {outOfCohortProfile && (
                <div className="gg-banner-amber rounded-lg p-4 text-xs">
                  <div className="font-semibold text-[var(--text-primary)]">
                    {outOfCohortProfile.cohort_status}
                  </div>
                  <p className="mt-1 text-[var(--text-secondary)]">
                    This consumer was not part of the 6,356-consumer holdout evaluation cohort, so no ML anomaly score, rank, or inspection priority is fabricated. Historical telemetry and profile features are shown below.
                  </p>
                  <div className="mt-2 flex flex-wrap gap-4 font-mono-telemetry text-[11px] text-[var(--text-primary)]">
                    <span>Dataset: {outOfCohortProfile.source_dataset ?? "N/A"}</span>
                    <span>Mean: {outOfCohortProfile.mean_consumption?.toFixed(2) ?? "N/A"} units/d</span>
                    <span>Valid Days: {outOfCohortProfile.valid_days_count ?? "N/A"}</span>
                  </div>
                </div>
              )}

              {hasInsufficientBaseline && <StatePanel state="insufficient_data" />}

              {/* Consumption Chart with Baseline, Axis Labels, Legend, and Anomaly Markers */}
              <ChartContainer
                title="Consumption Telemetry & Anomaly Markers"
                subtitle={
                  tsData
                    ? `${tsData.total_points.toLocaleString()} calendar days (latest ${chartData.length}) • Mean baseline: ${tsData.mean_baseline ?? "N/A"} units/day`
                    : "Time-series consumption (undocumented units)"
                }
              >
                {chartData.length === 0 ? (
                  <StatePanel
                    state="empty"
                    title="No time-series readings found"
                    message="This consumer has no matching rows in SQLite or the raw historical CSVs."
                  />
                ) : (
                  <div className="h-72 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <ComposedChart data={chartData} margin={{ top: 10, right: 16, bottom: 24, left: 8 }}>
                        <defs>
                          <linearGradient id="kwhGrad" x1="0" y1="0" x2="0" y2="1">
                            <stop offset="5%" stopColor="#06B6D4" stopOpacity={0.35} />
                            <stop offset="95%" stopColor="#06B6D4" stopOpacity={0.0} />
                          </linearGradient>
                        </defs>
                        <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="3 3" />
                        <XAxis
                          dataKey="timestamp"
                          tick={{ fill: "var(--chart-tick)", fontSize: 10 }}
                          minTickGap={28}
                          label={{
                            value: "Observation Date",
                            position: "insideBottom",
                            offset: -12,
                            fill: "var(--chart-tick)",
                            fontSize: 10,
                          }}
                        />
                        <YAxis
                          tick={{ fill: "var(--chart-tick)", fontSize: 10 }}
                          width={56}
                          label={{
                            value: "Units / Day",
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
                        {tsData?.mean_baseline !== null &&
                          tsData?.mean_baseline !== undefined && (
                            <ReferenceLine
                              y={tsData.mean_baseline}
                              stroke="#F59E0B"
                              strokeDasharray="4 4"
                              label={{
                                value: `Mean (${tsData.mean_baseline.toFixed(1)})`,
                                fill: "var(--accent-amber)",
                                fontSize: 10,
                                position: "insideTopLeft",
                              }}
                            />
                          )}
                        <Area
                          type="monotone"
                          dataKey="consumption"
                          name="Daily Usage (units/day)"
                          stroke="#06B6D4"
                          fill="url(#kwhGrad)"
                          strokeWidth={1.75}
                          connectNulls={false}
                          isAnimationActive={false}
                        />
                        <Scatter
                          dataKey="anomalyMarker"
                          name="Zero / Negative / High Outlier"
                          fill="#EF4444"
                          isAnimationActive={false}
                        />
                      </ComposedChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </ChartContainer>

              {/* Cause Assessment & Inspection Priority */}
              {report && (
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  <div
                    style={{ boxShadow: "var(--shadow-card)" }}
                    className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-1">
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                        Probable Cause (Hypothesis)
                      </h3>
                      <StatusBadge
                        label={`Confidence: ${report.cause_confidence}`}
                        status={
                          report.cause_confidence === "NOT_AVAILABLE"
                            ? "neutral"
                            : "warning"
                        }
                      />
                    </div>
                    <div className="mt-2 font-mono-telemetry text-sm font-semibold text-[var(--text-primary)]">
                      {report.probable_cause}
                    </div>
                    <p className="mt-1.5 text-xs text-[var(--text-secondary)]">
                      {report.cause_confidence_explanation}
                    </p>
                    {report.observed_facts.length > 0 && (
                      <div className="mt-3 border-t border-[var(--border-subtle)] pt-2.5">
                        <div className="text-[11px] font-semibold text-[var(--text-primary)]">
                          Observed Telemetry Facts
                        </div>
                        <ul className="mt-1 list-disc space-y-1 pl-4 text-[11px] text-[var(--text-secondary)]">
                          {report.observed_facts.slice(0, 4).map((f, idx) => (
                            <li key={idx}>{f}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>

                  <div
                    style={{ boxShadow: "var(--shadow-card)" }}
                    className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-1">
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                        Inspection Priority & Action
                      </h3>
                      <span className="font-mono-telemetry text-xs text-[var(--accent-cyan)]">
                        Score: {report.priority_score.toFixed(2)}
                      </span>
                    </div>
                    <p className="mt-2 text-xs text-[var(--text-primary)]">
                      {report.recommended_diagnostic_action}
                    </p>
                    <p className="mt-1.5 text-[11px] text-[var(--text-secondary)]">
                      {report.priority_rationale}
                    </p>
                    {report.competing_hypotheses.length > 0 && (
                      <div className="mt-3 border-t border-[var(--border-subtle)] pt-2.5">
                        <div className="text-[11px] font-semibold text-[var(--text-primary)]">
                          Competing Hypotheses
                        </div>
                        <ul className="mt-1 list-disc space-y-1 pl-4 text-[11px] text-[var(--text-secondary)]">
                          {report.competing_hypotheses.slice(0, 3).map((h, idx) => (
                            <li key={idx}>{h}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
