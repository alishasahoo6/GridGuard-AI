import React from "react";

interface ChartContainerProps {
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
  children: React.ReactNode;
}

export function ChartContainer({
  title,
  subtitle,
  action,
  children,
}: ChartContainerProps) {
  return (
    <section
      style={{ boxShadow: "var(--shadow-card)" }}
      className="min-w-0 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4"
    >
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] pb-2.5">
        <div className="min-w-0">
          <h3 className="text-sm font-semibold tracking-tight text-[var(--text-primary)]">
            {title}
          </h3>
          {subtitle && (
            <p className="mt-0.5 text-xs text-[var(--text-secondary)]">{subtitle}</p>
          )}
        </div>
        {action && <div className="max-w-full">{action}</div>}
      </div>
      <div className="min-w-0">{children}</div>
    </section>
  );
}
