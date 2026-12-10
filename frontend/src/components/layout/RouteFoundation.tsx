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
        action={<StatusBadge label="Phase 2 Route Ready" status="info" />}
      >
        <div className="rounded-md border border-[#1E293B] bg-[#0B0F17] p-4 text-xs text-[#94A3B8]">
          <div>
            Connected FastAPI Endpoint:{" "}
            <span className="font-mono-telemetry text-[#06B6D4]">
              {endpoint}
            </span>
          </div>
          <p className="mt-2 text-[#64748B]">
            Full operational dashboard widgets for this view will be implemented
            in Phases 3–4.
          </p>
        </div>
      </ChartContainer>
    </div>
  );
}
