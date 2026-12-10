"use client";

import React from "react";

export interface ColumnDef<T> {
  key: string;
  header: string;
  align?: "left" | "right";
  render: (row: T) => React.ReactNode;
}

interface DataTableProps<T> {
  columns: ColumnDef<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  onRowClick?: (row: T) => void;
}

export function DataTable<T>({
  columns,
  rows,
  rowKey,
  onRowClick,
}: DataTableProps<T>) {
  return (
    <div className="overflow-x-auto rounded-lg border border-[#1E293B] bg-[#111827]">
      <table className="w-full border-collapse text-left text-sm">
        <thead>
          <tr className="border-b border-[#1E293B] bg-[#0B0F17]/60 text-[11px] font-semibold uppercase tracking-wider text-[#94A3B8]">
            {columns.map((col) => (
              <th
                key={col.key}
                className={`px-4 py-3 ${col.align === "right" ? "text-right" : "text-left"}`}
              >
                {col.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-[#1E293B]">
          {rows.map((row) => (
            <tr
              key={rowKey(row)}
              onClick={() => onRowClick?.(row)}
              tabIndex={onRowClick ? 0 : undefined}
              onKeyDown={
                onRowClick
                  ? (e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      onRowClick(row);
                    }
                  }
                  : undefined
              }
              className={`transition-colors ${onRowClick
                    ? "cursor-pointer hover:bg-[#1E293B]/60 focus:bg-[#1E293B]/60 focus:outline-none"
                    : "hover:bg-[#1E293B]/30"
              }`}
            >
              {columns.map((col) => (
                <td
                  key={col.key}
                  className={`px-4 py-3 text-xs text-[#F8FAFC] ${col.align === "right" ? "text-right" : "text-left"
                    }`}
                >
                  {col.render(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
