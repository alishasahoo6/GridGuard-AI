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
      icon: <Loader2 className="h-6 w-6 animate-spin text-[#06B6D4]" />,
      defaultTitle: "Loading telemetry & analytical data",
      defaultMessage: "Connecting to GridGuard FastAPI backend...",
      border: "border-[#1E293B]",
    },
    error: {
      icon: <AlertTriangle className="h-6 w-6 text-[#EF4444]" />,
      defaultTitle: "Backend connection or API error",
      defaultMessage: "Ensure FastAPI is running on http://localhost:8000.",
      border: "border-red-500/30",
    },
    empty: {
      icon: <Database className="h-6 w-6 text-[#64748B]" />,
      defaultTitle: "No records available",
      defaultMessage: "No matching records were returned for this query.",
      border: "border-[#1E293B]",
    },
    insufficient_data: {
      icon: <Info className="h-6 w-6 text-[#F59E0B]" />,
      defaultTitle: "Insufficient telemetry baseline",
      defaultMessage:
        "Minimum valid observation days not met; automated assessment deferred to REQUIRES_REVIEW.",
      border: "border-amber-500/30",
    },
  }[state];

  return (
    <div
      className={`flex flex-col items-center justify-center rounded-lg border bg-[#111827] px-6 py-10 text-center ${config.border}`}
    >
      <div className="mb-3">{config.icon}</div>
      <h3 className="text-sm font-semibold text-[#F8FAFC]">
        {title ?? config.defaultTitle}
      </h3>
      <p className="mt-1 max-w-md text-xs text-[#94A3B8]">
        {message ?? config.defaultMessage}
      </p>
      {state === "error" && onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-4 rounded-md border border-[#334155] bg-[#1E293B] px-3 py-1.5 text-xs font-medium text-[#F8FAFC] transition-colors hover:bg-[#334155]"
        >
          Retry Connection
        </button>
      )}
    </div>
  );
}
