export interface NavItem {
  id: string;
  label: string;
  href: string;
  domain:
    | "COMMAND & TELEMETRY"
    | "GRID OPERATIONS & DISPATCH"
    | "ANALYTICS & BENCHMARKING"
    | "GOVERNANCE & INFRASTRUCTURE";
  iconName:
    | "LayoutDashboard"
    | "Radio"
    | "Search"
    | "Zap"
    | "Activity"
    | "ShieldAlert"
    | "BarChart3"
    | "FlaskConical"
    | "Database"
    | "FileText"
    | "Cpu";
}

export const NAV_ITEMS: NavItem[] = [
  {
    id: "command-center",
    label: "Grid Command Center",
    href: "/command-center",
    domain: "COMMAND & TELEMETRY",
    iconName: "LayoutDashboard",
  },
  {
    id: "telemetry",
    label: "Live Smart Meters & Diagnostics",
    href: "/telemetry",
    domain: "COMMAND & TELEMETRY",
    iconName: "Radio",
  },
  {
    id: "dossier",
    label: "Consumer Investigation Dossier",
    href: "/",
    domain: "GRID OPERATIONS & DISPATCH",
    iconName: "Search",
  },
  {
    id: "accounting",
    label: "Transformer & Feeder Analysis",
    href: "/accounting",
    domain: "GRID OPERATIONS & DISPATCH",
    iconName: "Zap",
  },
  {
    id: "ceew",
    label: "Indian CEEW Investigation",
    href: "/ceew",
    domain: "GRID OPERATIONS & DISPATCH",
    iconName: "Cpu",
  },
  {
    id: "streaming",
    label: "Virtual IoT Streaming Monitor",
    href: "/streaming",
    domain: "GRID OPERATIONS & DISPATCH",
    iconName: "Activity",
  },
  {
    id: "fp-audit",
    label: "False-Positive & Dispatch Audit",
    href: "/fp-audit",
    domain: "ANALYTICS & BENCHMARKING",
    iconName: "ShieldAlert",
  },
  {
    id: "benchmark",
    label: "Model Performance Benchmark",
    href: "/benchmark",
    domain: "ANALYTICS & BENCHMARKING",
    iconName: "BarChart3",
  },
  {
    id: "research",
    label: "ML Research Lab",
    href: "/research",
    domain: "ANALYTICS & BENCHMARKING",
    iconName: "FlaskConical",
  },
  {
    id: "data-health",
    label: "Data & System Health",
    href: "/data-health",
    domain: "GOVERNANCE & INFRASTRUCTURE",
    iconName: "Database",
  },
  {
    id: "exports",
    label: "Reports & Exports",
    href: "/exports",
    domain: "GOVERNANCE & INFRASTRUCTURE",
    iconName: "FileText",
  },
];

export const NAV_DOMAINS = [
  "COMMAND & TELEMETRY",
  "GRID OPERATIONS & DISPATCH",
  "ANALYTICS & BENCHMARKING",
  "GOVERNANCE & INFRASTRUCTURE",
] as const;
