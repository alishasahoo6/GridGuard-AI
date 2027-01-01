import React from "react";
import { ChartContainer } from "@/components/ui/ChartContainer";
import { StatusBadge } from "@/components/ui/StatusBadge";

interface RouteFoundationProps {
  title: string;
  endpoint: string;
  description: string;
}

export function RouteFoundation({
  title,
  endpoint,
  description,
}: RouteFoundationProps) {
  return (
    <div className="space-y-4">
      <ChartContainer
        title={title}
        subtitle={description}
        action={<StatusBadge label="Route Ready" status="info" />}
      >
        <div className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-4 text-xs text-[var(--text-secondary)]">
          <div>
            Connected FastAPI Endpoint:{" "}
            <span className="font-mono-telemetry text-[var(--accent-cyan)]">
              {endpoint}
            </span>
          </div>
        </div>
      </ChartContainer>
    </div>
  );
}
