"use client";

import React, { useState } from "react";
import { KeyRound, Lock, Trash2 } from "lucide-react";
import { useOperatorAuth } from "@/components/layout/OperatorAuthContext";

export function OperatorKeyBar() {
  const { token, setToken, clearToken } = useOperatorAuth();
  const [input, setInput] = useState("");

  const handleApply = (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim()) return;
    setToken(input.trim());
    setInput("");
  };

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-4 py-2.5 text-xs">
      <div className="flex items-center gap-2">
        <Lock className="h-3.5 w-3.5 text-[#06B6D4]" />
        <span className="font-medium text-[var(--text-primary)]">
          Simulated Telemetry Access
        </span>
        <span className="hidden text-[var(--text-muted)] sm:inline">
          • Operator key held in memory only (never persisted to storage or URLs)
        </span>
      </div>

      {token ? (
        <div className="flex items-center gap-2">
          <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-semibold text-[#10B981]">
            <KeyRound className="h-3 w-3" /> Bearer Token Active
          </span>
          <button
            type="button"
            onClick={clearToken}
            className="inline-flex items-center gap-1 rounded border border-[var(--border-light)] bg-[var(--bg-elevated)] px-2.5 py-1 text-[11px] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          >
            <Trash2 className="h-3 w-3" /> Clear
          </button>
        </div>
      ) : (
        <form onSubmit={handleApply} className="flex items-center gap-2">
          <input
            type="password"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Enter GRIDGUARD_RESEARCH_TOKEN…"
            aria-label="Operator Bearer Token"
            className="w-56 rounded border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-2.5 py-1 font-mono-telemetry text-xs text-[var(--text-primary)] placeholder-[var(--text-muted)] focus:border-[#06B6D4] focus:outline-none"
          />
          <button
            type="submit"
            className="rounded border border-cyan-500/40 bg-cyan-500/15 px-3 py-1 text-xs font-medium text-[#06B6D4] hover:bg-cyan-500/25"
          >
            Authenticate
          </button>
        </form>
      )}
    </div>
  );
}
