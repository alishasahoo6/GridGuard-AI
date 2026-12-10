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
    <div className="rounded-lg border border-[#1E293B] bg-[#111827] p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-[#1E293B] pb-3">
        <div>
          <h3 className="text-sm font-semibold text-[#F8FAFC]">{title}</h3>
          {subtitle && (
            <p className="mt-0.5 text-xs text-[#94A3B8]">{subtitle}</p>
          )}
        </div>
        {action && <div>{action}</div>}
      </div>
      <div>{children}</div>
    </div>
  );
}
