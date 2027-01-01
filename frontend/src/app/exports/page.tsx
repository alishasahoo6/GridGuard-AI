"use client";

import React, { useEffect, useState } from "react";
import { Download, Eye, FileText, Search } from "lucide-react";
import { ReportFileItem, gridGuardApi } from "@/lib/api";
import { KpiCard } from "@/components/ui/KpiCard";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { StatePanel } from "@/components/ui/StatePanel";
import { ColumnDef, DataTable } from "@/components/ui/DataTable";
import { ChartContainer } from "@/components/ui/ChartContainer";

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export default function ExportsPage() {
  const [reports, setReports] = useState<ReportFileItem[]>([]);
  const [searchInput, setSearchInput] = useState<string>(() => {
    if (typeof window === "undefined") return "";
    return new URLSearchParams(window.location.search).get("search") ?? "";
  });
  const [appliedSearch, setAppliedSearch] = useState<string>(() => {
    if (typeof window === "undefined") return "";
    return new URLSearchParams(window.location.search).get("search") ?? "";
  });
  const [formatFilter, setFormatFilter] = useState<string>("ALL");
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [retryTick, setRetryTick] = useState<number>(0);

  const [previewItem, setPreviewItem] = useState<ReportFileItem | null>(null);
  const [previewText, setPreviewText] = useState<string>("");
  const [previewLoading, setPreviewLoading] = useState<boolean>(false);
  const [previewError, setPreviewError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    gridGuardApi
      .listReports(appliedSearch || undefined)
      .then((res) => {
        if (!active) return;
        setReports(res.reports);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load export archive");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [appliedSearch, retryTick]);

  const handleSearch = (q: string) => {
    setLoading(true);
    setError(null);
    setAppliedSearch(q);
    setRetryTick((n) => n + 1);
  };

  const handlePreview = async (item: ReportFileItem) => {
    setPreviewItem(item);
    setPreviewError(null);
    if (item.format === "pdf") {
      setPreviewText("");
      return;
    }
    setPreviewLoading(true);
    try {
      const txt = await gridGuardApi.getReportPreview(item.filename);
      setPreviewText(txt);
    } catch (err) {
      setPreviewError(err instanceof Error ? err.message : "Failed to preview file");
    } finally {
      setPreviewLoading(false);
    }
  };

  const filtered = reports.filter((r) =>
    formatFilter === "ALL" ? true : r.format === formatFilter
  );

  const pdfCount = reports.filter((r) => r.format === "pdf").length;
  const artifactCount = reports.filter((r) => r.category === "analytical_artifact").length;

  const columns: ColumnDef<ReportFileItem>[] = [
    {
      key: "filename",
      header: "Filename",
      render: (r) => (
        <span
          title={r.filename}
          className="block max-w-[145px] truncate font-mono-telemetry font-medium text-[var(--accent-cyan)]"
        >
          {r.filename}
        </span>
      ),
    },
    {
      key: "category",
      header: "Category",
      render: (r) => (
        <StatusBadge
          label={r.category === "investigation_report" ? "Report (PDF)" : r.category === "analytical_artifact" ? "Artifact" : r.category.replaceAll("_", " ")}
          status={r.category === "investigation_report" ? "warning" : "info"}
        />
      ),
    },
    {
      key: "format",
      header: "Format",
      render: (r) => <span className="font-mono-telemetry uppercase text-[var(--text-secondary)]">{r.format}</span>,
    },
    {
      key: "size",
      header: "Size",
      align: "right",
      render: (r) => <span className="whitespace-nowrap font-mono-telemetry text-[var(--text-secondary)]">{formatBytes(r.size_bytes)}</span>,
    },
    {
      key: "actions",
      header: "Actions",
      align: "right",
      render: (r) => (
        <div className="inline-flex items-center gap-1.5 whitespace-nowrap" onClick={(e) => e.stopPropagation()}>
          <button
            type="button"
            onClick={() => void handlePreview(r)}
            className="inline-flex items-center gap-1 whitespace-nowrap rounded border border-[var(--border-light)] bg-[var(--bg-elevated)] px-2 py-1 text-[11px] text-[var(--text-primary)] hover:border-[var(--accent-cyan)]"
          >
            <Eye className="h-3 w-3" /> Preview
          </button>
          <a
            href={gridGuardApi.getReportDownloadUrl(r.filename)}
            download={r.filename}
            style={{
              backgroundColor: "var(--badge-info-bg)",
              borderColor: "var(--badge-info-border)",
              color: "var(--badge-info-text)",
            }}
            className="inline-flex items-center gap-1 whitespace-nowrap rounded border px-2 py-1 text-[11px] font-medium hover:opacity-90"
          >
            <Download className="h-3 w-3" /> Download
          </a>
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <KpiCard
          label="Total Archive Files"
          value={loading ? "—" : reports.length}
          accent="cyan"
          icon={<FileText className="h-3.5 w-3.5" />}
          subtext="reports/ + processed audit artifacts"
        />
        <KpiCard
          label="Investigation & Audit Reports"
          value={loading ? "—" : pdfCount}
          accent="amber"
          icon={<FileText className="h-3.5 w-3.5" />}
          subtext="PDF dossiers & reports"
        />
        <KpiCard
          label="Processed Analytical Artifacts"
          value={loading ? "—" : artifactCount}
          accent="blue"
          icon={<FileText className="h-3.5 w-3.5" />}
          subtext="CSV / JSON audit ledgers"
        />
      </div>

      <div
        style={{ boxShadow: "var(--shadow-card)" }}
        className="flex flex-wrap items-center gap-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5"
      >
        <div className="relative min-w-[200px] flex-1">
          <Search className="pointer-events-none absolute top-2.5 left-2.5 h-3.5 w-3.5 text-[var(--text-muted)]" />
          <input
            type="text"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") handleSearch(searchInput.trim());
            }}
            placeholder="Search filename or category..."
            className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-input)] py-1.5 pr-2 pl-8 font-mono-telemetry text-xs text-[var(--text-primary)] placeholder-[var(--text-muted)] focus:border-[var(--accent-cyan)] focus:outline-none"
          />
        </div>
        <select
          value={formatFilter}
          onChange={(e) => setFormatFilter(e.target.value)}
          aria-label="Filter by file format"
          className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-input)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]"
        >
          {["ALL", "pdf", "md", "json", "csv"].map((f) => (
            <option key={f} value={f}>
              {f === "ALL" ? "All Formats" : f.toUpperCase()}
            </option>
          ))}
        </select>
        <button
          type="button"
          onClick={() => handleSearch(searchInput.trim())}
          style={{
            backgroundColor: "var(--badge-info-bg)",
            borderColor: "var(--badge-info-border)",
            color: "var(--badge-info-text)",
          }}
          className="rounded-md border px-3 py-1.5 text-xs font-semibold hover:opacity-90"
        >
          Search
        </button>
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="min-w-0 xl:col-span-8">
          {loading ? (
            <StatePanel state="loading" title="Loading export archive" />
          ) : error ? (
            <StatePanel state="error" message={error} onRetry={() => handleSearch(appliedSearch)} />
          ) : filtered.length === 0 ? (
            <StatePanel state="empty" />
          ) : (
            <DataTable
              columns={columns}
              rows={filtered}
              rowKey={(r) => r.filename}
              onRowClick={(r) => void handlePreview(r)}
            />
          )}
        </div>

        <div className="min-w-0 self-start xl:sticky xl:top-20 xl:col-span-4">
          <ChartContainer
            title={previewItem ? `Preview: ${previewItem.filename}` : "Artifact & Report Preview"}
            subtitle={
              previewItem
                ? `${previewItem.format.toUpperCase()} • ${formatBytes(previewItem.size_bytes)}`
                : "Select any row or click Preview"
            }
          >
            {!previewItem ? (
              <StatePanel
                state="empty"
                title="No report selected"
                message="Click Preview on any PDF, Markdown, JSON, or CSV artifact to inspect it inline."
              />
            ) : previewItem.format === "pdf" ? (
              <iframe
                title={`PDF preview ${previewItem.filename}`}
                src={gridGuardApi.getReportDownloadUrl(previewItem.filename, true)}
                className="h-[420px] w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)]"
              />
            ) : previewLoading ? (
              <StatePanel state="loading" title="Loading file preview" />
            ) : previewError ? (
              <StatePanel state="error" message={previewError} />
            ) : (
              <pre className="max-h-[420px] overflow-auto rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3 font-mono-telemetry text-[11px] leading-relaxed text-[var(--text-secondary)]">
                {previewText}
              </pre>
            )}
          </ChartContainer>
        </div>
      </div>
    </div>
  );
}
