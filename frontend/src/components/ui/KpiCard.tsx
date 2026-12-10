import React from "react";
import { Info } from "lucide-react";

export type AccentColor = "cyan" | "green" | "amber" | "red" | "blue" | "none";

const ACCENT_BORDER: Record<AccentColor, string> = {
  cyan: "border-t-2 border-t-[#06B6D4]",
  green: "border-t-2 border-t-[#10B981]",
  amber: "border-t-2 border-t-[#F59E0B]",
  red: "border-t-2 border-t-[#EF4444]",
  blue: "border-t-2 border-t-[#3B82F6]",
  none: "",
};

interface KpiCardProps {
  label: string;
  value: string | number;
  delta?: string;
  deltaTone?: "positive" | "negative" | "neutral";
  subtext?: string;
  helpText?: string;
  accent?: AccentColor;
  icon?: React.ReactNode;
}

export function KpiCard({
  label,
  value,
  delta,
  deltaTone = "neutral",
  subtext,
  helpText,
  accent = "cyan",
  icon,
}: KpiCardProps) {
  const deltaColor =
    deltaTone === "positive"
      ? "text-[#10B981]"
      : deltaTone === "negative"
        ? "text-[#EF4444]"
        : "text-[#94A3B8]";

  return (
    <div
      className={`rounded-lg border border-[#1E293B] bg-[#111827] px-3.5 py-3 shadow-sm transition-colors hover:border-[#334155] ${ACCENT_BORDER[accent]}`}
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 truncate">
          <span className="truncate text-[11px] font-semibold uppercase tracking-wider text-[#94A3B8]">
            {label}
          </span>
          {helpText && (
            <span title={helpText} className="cursor-help text-[#64748B] hover:text-[#94A3B8]">
              <Info className="h-3 w-3" />
            </span>
          )}
        </div>
        {icon && <span className="shrink-0 text-[#64748B]">{icon}</span>}
      </div>
      <div className="mt-1.5 flex items-baseline justify-between gap-2">
        <span className="font-mono-telemetry text-xl font-semibold text-[#F8FAFC]">
          {value}
        </span>
        {delta && (
          <span className={`font-mono-telemetry text-[11px] font-medium ${deltaColor}`}>
            {delta}
          </span>
        )}
      </div>
      {subtext && (
        <p className="mt-1 truncate text-[11px] text-[#64748B]">{subtext}</p>
      )}
    </div>
  );
}
