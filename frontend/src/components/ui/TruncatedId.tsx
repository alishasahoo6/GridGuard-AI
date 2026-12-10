"use client";

import React, { useState } from "react";
import { Check, Copy } from "lucide-react";

interface TruncatedIdProps {
  id: string;
  head?: number;
  tail?: number;
  className?: string;
}

export function TruncatedId({
  id,
  head = 8,
  tail = 4,
  className = "",
}: TruncatedIdProps) {
  const [copied, setCopied] = useState(false);

  const display =
    id.length > head + tail + 3
      ? `${id.slice(0, head)}…${id.slice(-tail)}`
      : id;

  const handleCopy = (e: React.MouseEvent) => {
    e.stopPropagation();
    void navigator.clipboard?.writeText(id);
    setCopied(true);
    setTimeout(() => setCopied(false), 1200);
  };

  return (
    <span
      title={id}
      className={`inline-flex items-center gap-1.5 font-mono-telemetry ${className}`}
    >
      <span>{display}</span>
      <button
        type="button"
        onClick={handleCopy}
        aria-label={`Copy ID ${id}`}
        className="rounded p-0.5 text-[#64748B] transition-colors hover:bg-[#1E293B] hover:text-[#F8FAFC]"
      >
        {copied ? (
          <Check className="h-3 w-3 text-[#10B981]" />
        ) : (
          <Copy className="h-3 w-3" />
        )}
      </button>
    </span>
  );
}
