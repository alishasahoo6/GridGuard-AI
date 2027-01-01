import React from "react";
import { AlertTriangle, Database, Info, Loader2 } from "lucide-react";

export type PanelState = "loading" | "error" | "empty" | "insufficient_data";

interface StatePanelProps {
  state: PanelState;
  title?: string;
  message?: string;
  onRetry?: () => void;
}

export function StatePanel({ state, title, message, onRetry }: StatePanelProps) {
  const config = {
    loading: {
      icon: <Loader2 className="h-6 w-6 animate-spin text-[var(--accent-cyan)]" />,
      defaultTitle: "Loading telemetry & analytical data",
      defaultMessage: "Connecting to GridGuard FastAPI backend...",
      border: "var(--border-subtle)",
    },
    error: {
      icon: <AlertTriangle className="h-6 w-6 text-[var(--accent-red)]" />,
      defaultTitle: "Backend connection or API error",
      defaultMessage: "Ensure FastAPI is running on http://127.0.0.1:8000.",
      border: "var(--badge-critical-border)",
    },
    empty: {
      icon: <Database className="h-6 w-6 text-[var(--text-muted)]" />,
      defaultTitle: "No records available",
      defaultMessage: "No matching records were returned for this query.",
      border: "var(--border-subtle)",
    },
    insufficient_data: {
      icon: <Info className="h-6 w-6 text-[var(--accent-amber)]" />,
      defaultTitle: "Insufficient telemetry baseline",
      defaultMessage:
        "Minimum valid observation days not met; automated assessment deferred to REQUIRES_REVIEW.",
      border: "var(--badge-warning-border)",
    },
  }[state];

  return (
    <div
      style={{ borderColor: config.border, boxShadow: "var(--shadow-card)" }}
      className="flex flex-col items-center justify-center rounded-lg border bg-[var(--bg-surface)] px-6 py-8 text-center"
    >
      <div className="mb-2.5">{config.icon}</div>
      <h3 className="text-sm font-semibold text-[var(--text-primary)]">
        {title ?? config.defaultTitle}
      </h3>
      <p className="mt-1 max-w-md text-xs leading-relaxed text-[var(--text-secondary)]">
        {message ?? config.defaultMessage}
      </p>
      {state === "error" && onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-4 rounded-md border border-[var(--border-light)] bg-[var(--bg-elevated)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] transition-colors hover:border-[var(--accent-cyan)]"
        >
          Retry Connection
        </button>
      )}
    </div>
  );
}
