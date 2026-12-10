import React from "react";

export type BadgeStatus =
  | "critical"
  | "warning"
  | "success"
  | "info"
  | "neutral";

const STATUS_STYLES: Record<BadgeStatus, string> = {
  critical:
    "bg-red-500/15 text-[#EF4444] border-red-500/35",
  warning:
    "bg-amber-500/15 text-[#F59E0B] border-amber-500/35",
  success:
    "bg-emerald-500/15 text-[#10B981] border-emerald-500/35",
  info:
    "bg-cyan-500/15 text-[#06B6D4] border-cyan-500/35",
  neutral:
    "bg-slate-400/10 text-[#94A3B8] border-slate-400/25",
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
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider ${STATUS_STYLES[status]} ${className}`}
    >
      {label}
    </span>
  );
}
