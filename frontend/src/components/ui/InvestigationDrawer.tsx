"use client";

import React from "react";
import { X } from "lucide-react";

interface InvestigationDrawerProps {
  open: boolean;
  title: string;
  subtitle?: string;
  onClose: () => void;
  children: React.ReactNode;
}

export function InvestigationDrawer({
  open,
  title,
  subtitle,
  onClose,
  children,
}: InvestigationDrawerProps) {
  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-xs">
      <div className="flex h-full w-full max-w-xl flex-col border-l border-[#1E293B] bg-[#111827] shadow-2xl">
        <div className="flex items-start justify-between border-b border-[#1E293B] px-5 py-4">
          <div>
            <h2 className="text-base font-semibold text-[#F8FAFC]">{title}</h2>
            {subtitle && (
              <p className="mt-0.5 font-mono-telemetry text-xs text-[#94A3B8]">
                {subtitle}
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close drawer"
            className="rounded-md p-1.5 text-[#94A3B8] transition-colors hover:bg-[#1E293B] hover:text-[#F8FAFC]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-5">{children}</div>
      </div>
    </div>
  );
}
