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
  KeyRound,
  LayoutDashboard,
  Menu,
  Moon,
  Radio,
  Search,
  ShieldAlert,
  Sun,
  Zap,
} from "lucide-react";
import { NAV_DOMAINS, NAV_ITEMS, NavItem } from "@/lib/navigation";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { gridGuardApi } from "@/lib/api";
import { useTheme } from "@/components/layout/ThemeProvider";
import { useOperatorAuth } from "@/components/layout/OperatorAuthContext";

const ICONS: Record<NavItem["iconName"], React.ComponentType<{ className?: string }>> = {
  LayoutDashboard,
  Radio,
  Search,
  Zap,
  Cpu,
  Activity,
  ShieldAlert,
  BarChart3,
  FlaskConical,
  Database,
  FileText,
};

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [apiStatus, setApiStatus] = useState<"checking" | "connected" | "offline">("checking");
  const { theme, toggleTheme } = useTheme();
  const { token } = useOperatorAuth();

  useEffect(() => {
    let mounted = true;
    let timer: ReturnType<typeof setTimeout>;
    async function checkHealth() {
      try {
        await gridGuardApi.health();
        if (mounted) setApiStatus("connected");
      } catch {
        if (mounted) setApiStatus("offline");
      }
      if (mounted) timer = setTimeout(checkHealth, 10000);
    }
    void checkHealth();
    return () => {
      mounted = false;
      clearTimeout(timer);
    };
  }, []);

  const activeItem =
    NAV_ITEMS.find((item) => item.href === pathname) ?? NAV_ITEMS[0];

  return (
    <div className="flex min-h-screen bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/60 lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Collapsible Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-50 flex flex-col border-r border-[var(--border-subtle)] bg-[var(--bg-surface)] transition-all duration-200 lg:static ${
          collapsed ? "w-[68px]" : "w-[264px]"
        } ${mobileOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"}`}
      >
        <div className="flex h-14 items-center justify-between border-b border-[var(--border-subtle)] px-3">
          <Link href="/command-center" className="flex items-center gap-2.5 overflow-hidden">
            <div
              style={{
                backgroundColor: "var(--badge-info-bg)",
                borderColor: "var(--badge-info-border)",
                color: "var(--accent-cyan)",
              }}
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md border"
            >
              <Zap className="h-4 w-4" />
            </div>
            {!collapsed && (
              <div className="truncate">
                <div className="text-sm font-bold tracking-tight text-[var(--text-primary)]">
                  GridGuard AI
                </div>
                <div className="text-[10px] font-medium uppercase tracking-wider text-[var(--text-muted)]">
                  Grid Operations
                </div>
              </div>
            )}
          </Link>
          <button
            type="button"
            onClick={() => setCollapsed((prev) => !prev)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="hidden rounded-md p-1.5 text-[var(--text-secondary)] transition-colors hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)] lg:inline-flex"
          >
            {collapsed ? (
              <ChevronRight className="h-4 w-4" />
            ) : (
              <ChevronLeft className="h-4 w-4" />
            )}
          </button>
        </div>

        <nav className="flex-1 space-y-5 overflow-y-auto px-2.5 py-4">
          {NAV_DOMAINS.map((domain) => {
            const items = NAV_ITEMS.filter((i) => i.domain === domain);
            return (
              <div key={domain}>
                {!collapsed && (
                  <div className="mb-1.5 px-2 text-[10px] font-bold uppercase tracking-wider text-[var(--text-muted)]">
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
                        onClick={() => setMobileOpen(false)}
                        title={collapsed ? item.label : undefined}
                        style={
                          isActive
                            ? {
                                backgroundColor: "var(--badge-info-bg)",
                                borderColor: "var(--badge-info-border)",
                                color: "var(--accent-cyan)",
                              }
                            : undefined
                        }
                        className={`flex items-center gap-2.5 rounded-md border px-2.5 py-2 text-xs font-medium transition-colors ${
                          isActive
                            ? ""
                            : "border-transparent text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)]"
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

        {!collapsed && (
          <div className="border-t border-[var(--border-subtle)] p-3 text-[11px] text-[var(--text-muted)]">
            <div className="flex items-center justify-between">
              <span>API Target</span>
              <span className="font-mono-telemetry text-[var(--text-secondary)]">:8000</span>
            </div>
          </div>
        )}
      </aside>

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex min-h-14 items-center gap-2 py-1 justify-between border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)]/90 px-4 backdrop-blur-xs lg:px-6">
          <div className="flex min-w-0 items-center gap-2 sm:gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
              className="rounded-md p-1.5 text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--text-primary)] lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div>
              <div className="hidden text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)] sm:block">
                {activeItem.domain}
              </div>
              <h1 className="text-sm font-semibold text-[var(--text-primary)] sm:text-base">
                {activeItem.label}
              </h1>
            </div>
          </div>
          <div className="flex items-center gap-2">
            {token && (
              <span
                title="Operator key loaded in memory"
                style={{
                  backgroundColor: "var(--badge-success-bg)",
                  borderColor: "var(--badge-success-border)",
                  color: "var(--badge-success-text)",
                }}
                className="hidden items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-semibold sm:inline-flex"
              >
                <KeyRound className="h-3 w-3" /> Key Active
              </span>
            )}
            <button
              type="button"
              onClick={toggleTheme}
              aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
              className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-1.5 text-[var(--text-secondary)] transition-colors hover:border-[var(--border-light)] hover:text-[var(--text-primary)]"
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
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

        <main className="min-w-0 flex-1 p-4 lg:p-6">{children}</main>
      </div>
    </div>
  );
}
