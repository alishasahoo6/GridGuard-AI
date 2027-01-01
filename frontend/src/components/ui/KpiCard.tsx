import React from "react";
import { Info } from "lucide-react";

export type AccentColor = "cyan" | "green" | "amber" | "red" | "blue" | "none";

const ACCENT_STYLE: Record<AccentColor, React.CSSProperties> = {
  cyan: { borderTopWidth: 2, borderTopColor: "var(--accent-cyan)" },
  green: { borderTopWidth: 2, borderTopColor: "var(--accent-green)" },
  amber: { borderTopWidth: 2, borderTopColor: "var(--accent-amber)" },
  red: { borderTopWidth: 2, borderTopColor: "var(--accent-red)" },
  blue: { borderTopWidth: 2, borderTopColor: "var(--accent-blue)" },
  none: {},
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
      ? "var(--accent-green)"
      : deltaTone === "negative"
        ? "var(--accent-red)"
        : "var(--text-secondary)";

  return (
    <div
      style={{
        boxShadow: "var(--shadow-card)",
        ...ACCENT_STYLE[accent],
      }}
      className="min-w-0 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3.5 py-3 transition-colors hover:border-[var(--border-light)]"
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-1.5">
          <span className="wrap-anywhere text-[11px] font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
            {label}
          </span>
          {helpText && (
            <span
              title={helpText}
              className="shrink-0 cursor-help text-[var(--text-muted)] hover:text-[var(--text-secondary)]"
            >
              <Info className="h-3 w-3" />
            </span>
          )}
        </div>
        {icon && <span className="shrink-0 text-[var(--text-muted)]">{icon}</span>}
      </div>
      <div className="mt-1.5 flex flex-wrap items-baseline justify-between gap-x-2 gap-y-0.5">
        <span className="wrap-anywhere font-mono-telemetry text-lg sm:text-xl font-semibold leading-tight text-[var(--text-primary)]">
          {value}
        </span>
        {delta && (
          <span
            style={{ color: deltaColor }}
            className="font-mono-telemetry text-[11px] font-semibold"
          >
            {delta}
          </span>
        )}
      </div>
      {subtext && (
        <p className="mt-1 wrap-anywhere text-[11px] text-[var(--text-muted)]">{subtext}</p>
      )}
    </div>
  );
}
