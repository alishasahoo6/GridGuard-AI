"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  BarChart3,
  ChevronLeft,
  ChevronRight,
  Cpu,
  Database,
  FileText,
  FlaskConical,
  Menu,
  Search,
  ShieldAlert,
  Zap,
} from "lucide-react";
import { NAV_DOMAINS, NAV_ITEMS, NavItem } from "@/lib/navigation";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { gridGuardApi } from "@/lib/api";

const ICONS: Record<NavItem["iconName"], React.ComponentType<{ className?: string }>> = {
  Search,
  Zap,
  Activity,
  ShieldAlert,
  BarChart3,
  Cpu,
  Database,
  FileText,
  FlaskConical,
};

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [apiStatus, setApiStatus] = useState<"checking" | "connected" | "offline">("checking");

  useEffect(() => {
    let mounted = true;
    gridGuardApi
      .health()
      .then(() => {
        if (mounted) setApiStatus("connected");
      })
      .catch(() => {
        if (mounted) setApiStatus("offline");
      });
    return () => {
      mounted = false;
    };
  }, []);

  const activeItem =
    NAV_ITEMS.find((item) => item.href === pathname) ?? NAV_ITEMS[0];

  return (
    <div className="flex min-h-screen bg-[#0B0F17] text-[#F8FAFC]">
      {/* Mobile overlay */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/60 lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Collapsible Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-50 flex flex-col border-r border-[#1E293B] bg-[#111827] transition-all duration-200 lg:static ${
          collapsed ? "w-[68px]" : "w-[264px]"
        } ${mobileOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"}`}
      >
        {/* Brand Header */}
        <div className="flex h-14 items-center justify-between border-b border-[#1E293B] px-3">
          <Link href="/" className="flex items-center gap-2.5 overflow-hidden">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-cyan-500/15 text-[#06B6D4] border border-cyan-500/30">
              <Zap className="h-4 w-4" />
            </div>
            {!collapsed && (
              <div className="truncate">
                <div className="text-sm font-bold tracking-tight text-[#F8FAFC]">
                  GridGuard AI
                </div>
                <div className="text-[10px] font-medium uppercase tracking-wider text-[#64748B]">
                  Grid Operations
                </div>
              </div>
            )}
          </Link>
          <button
            type="button"
            onClick={() => setCollapsed((prev) => !prev)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="hidden rounded-md p-1.5 text-[#94A3B8] transition-colors hover:bg-[#1E293B] hover:text-[#F8FAFC] lg:inline-flex"
          >
            {collapsed ? (
              <ChevronRight className="h-4 w-4" />
            ) : (
              <ChevronLeft className="h-4 w-4" />
            )}
          </button>
        </div>

        {/* Navigation Domains */}
        <nav className="flex-1 space-y-5 overflow-y-auto px-2.5 py-4">
          {NAV_DOMAINS.map((domain) => {
            const items = NAV_ITEMS.filter((i) => i.domain === domain);
            return (
              <div key={domain}>
                {!collapsed && (
                  <div className="mb-1.5 px-2 text-[10px] font-bold uppercase tracking-wider text-[#64748B]">
                    {domain}
                  </div>
                )}
                <div className="space-y-1">
                  {items.map((item) => {
                    const Icon = ICONS[item.iconName];
                    const isActive = pathname === item.href;
                    return (
                      <Link
                        key={item.id}
                        href={item.href}
                        aria-current={isActive ? "page" : undefined}
                        aria-label={item.label}
                        onClick={() => setMobileOpen(false)}
                        title={collapsed ? item.label : undefined}
                        className={`flex items-center gap-2.5 rounded-md px-2.5 py-2 text-xs font-medium transition-colors ${
                          isActive
                            ? "bg-cyan-500/15 text-[#06B6D4] border border-cyan-500/30"
                            : "text-[#94A3B8] hover:bg-[#1E293B] hover:text-[#F8FAFC] border border-transparent"
                        }`}
                      >
                        <Icon className="h-4 w-4 shrink-0" />
                        {!collapsed && <span className="truncate">{item.label}</span>}
                      </Link>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </nav>

        {/* Footer */}
        {!collapsed && (
          <div className="border-t border-[#1E293B] p-3 text-[11px] text-[#64748B]">
            <div className="flex items-center justify-between">
              <span>API Target</span>
              <span className="font-mono-telemetry text-[#94A3B8]">:8000</span>
            </div>
          </div>
        )}
      </aside>

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Command Bar */}
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-[#1E293B] bg-[#0B0F17]/90 px-4 backdrop-blur-xs lg:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
              className="rounded-md p-1.5 text-[#94A3B8] hover:bg-[#1E293B] hover:text-[#F8FAFC] lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div>
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[#64748B]">
                {activeItem.domain}
              </div>
              <h1 className="text-sm font-semibold text-[#F8FAFC] sm:text-base">
                {activeItem.label}
              </h1>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <StatusBadge
              label={
                apiStatus === "connected"
                  ? "API: Connected"
                  : apiStatus === "offline"
                    ? "API: Offline"
                    : "API: Checking"
              }
              status={
                apiStatus === "connected"
                  ? "success"
                  : apiStatus === "offline"
                    ? "critical"
                    : "info"
              }
            />
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6">{children}</main>
      </div>
    </div>
  );
}
