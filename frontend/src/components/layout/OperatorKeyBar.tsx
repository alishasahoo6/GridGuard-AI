"use client";

import React, { useState } from "react";
import { KeyRound, Lock, Trash2 } from "lucide-react";
import { useOperatorAuth } from "@/components/layout/OperatorAuthContext";
import { localOrigin } from "@/lib/research";

export function OperatorKeyBar() {
  const { token, authError, setToken, clearToken, setAuthError } = useOperatorAuth();
  const [input, setInput] = useState("");

  const handleApply = (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim()) return;
    if (!localOrigin(window.location.origin)) {
      setInput("");
      setAuthError("Use the local dashboard on port 3000 for operator access.");
      return;
    }
    setToken(input.trim());
    setInput("");
  };

  return (
    <div
      style={{ boxShadow: "var(--shadow-card)" }}
      className="space-y-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-4 py-2.5 text-xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-2">
          <Lock className="h-3.5 w-3.5 shrink-0 text-[var(--accent-cyan)]" />
          <span className="font-medium text-[var(--text-primary)]">
            Local Operator Access
          </span>
          <span className="hidden text-[var(--text-muted)] md:inline">
            · Held in React memory only (never stored in browser storage, URLs, or builds)
          </span>
        </div>

        {token ? (
          <div className="flex items-center gap-2">
            <span
              style={{
                backgroundColor: "var(--badge-success-bg)",
                borderColor: "var(--badge-success-border)",
                color: "var(--badge-success-text)",
              }}
              className="inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold"
            >
              <KeyRound className="h-3 w-3" /> Bearer Token Active
            </span>
            <button
              type="button"
              onClick={() => clearToken()}
              className="inline-flex items-center gap-1 rounded border border-[var(--border-light)] bg-[var(--bg-elevated)] px-2.5 py-1 text-[11px] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            >
              <Trash2 className="h-3 w-3" /> Clear
            </button>
          </div>
        ) : (
          <form onSubmit={handleApply} autoComplete="off" className="flex min-w-0 flex-wrap items-center gap-2">
            <label htmlFor="operator-bearer-token" className="sr-only">
              Operator Bearer Token
            </label>
            <input
              id="operator-bearer-token"
              type="password"
              autoComplete="off"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Enter operator bearer token…"
              className="w-64 max-w-full rounded border border-[var(--border-subtle)] bg-[var(--bg-input)] px-2.5 py-1 font-mono-telemetry text-xs text-[var(--text-primary)] placeholder-[var(--text-muted)] focus:border-[var(--accent-cyan)] focus:outline-none"
            />
            <button
              type="submit"
              style={{
                backgroundColor: "var(--badge-info-bg)",
                borderColor: "var(--badge-info-border)",
                color: "var(--badge-info-text)",
              }}
              className="rounded border px-3 py-1 text-xs font-semibold transition-opacity hover:opacity-90"
            >
              Authenticate
            </button>
          </form>
        )}
      </div>

      {authError && !token && (
        <div role="alert" className="gg-banner-red rounded-md px-3 py-1.5 text-[11px] font-medium">
          {authError}
        </div>
      )}
    </div>
  );
}
