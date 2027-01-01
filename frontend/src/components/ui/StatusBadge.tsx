import React from "react";

export type BadgeStatus =
  | "critical"
  | "warning"
  | "success"
  | "info"
  | "neutral";

const STATUS_VARS: Record<BadgeStatus, React.CSSProperties> = {
  critical: {
    backgroundColor: "var(--badge-critical-bg)",
    color: "var(--badge-critical-text)",
    borderColor: "var(--badge-critical-border)",
  },
  warning: {
    backgroundColor: "var(--badge-warning-bg)",
    color: "var(--badge-warning-text)",
    borderColor: "var(--badge-warning-border)",
  },
  success: {
    backgroundColor: "var(--badge-success-bg)",
    color: "var(--badge-success-text)",
    borderColor: "var(--badge-success-border)",
  },
  info: {
    backgroundColor: "var(--badge-info-bg)",
    color: "var(--badge-info-text)",
    borderColor: "var(--badge-info-border)",
  },
  neutral: {
    backgroundColor: "var(--badge-neutral-bg)",
    color: "var(--badge-neutral-text)",
    borderColor: "var(--badge-neutral-border)",
  },
};

interface StatusBadgeProps {
  label: string;
  status?: BadgeStatus;
  className?: string;
}

export function StatusBadge({
  label,
  status = "info",
  className = "",
}: StatusBadgeProps) {
  return (
    <span
      style={STATUS_VARS[status]}
      className={`inline-flex items-center whitespace-nowrap rounded-full border px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider ${className}`}
    >
      {label}
    </span>
  );
}
