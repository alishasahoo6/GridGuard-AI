export interface NavItem {
  id: string;
  label: string;
  href: string;
  domain: "GRID OPERATIONS & DISPATCH" | "ANALYTICS & BENCHMARKING" | "GOVERNANCE & INFRASTRUCTURE";
  iconName:
    | "Search"
    | "Zap"
    | "Activity"
    | "ShieldAlert"
    | "BarChart3"
    | "Database"
    | "FileText";
}

export const NAV_ITEMS: NavItem[] = [
  {
    id: "dossier",
    label: "Consumer Investigation Dossier",
    href: "/",
    domain: "GRID OPERATIONS & DISPATCH",
    iconName: "Search",
  },
  {
    id: "accounting",
    label: "Grid Energy Accounting",
    href: "/accounting",
    domain: "GRID OPERATIONS & DISPATCH",
    iconName: "Zap",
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
    id: "data-health",
    label: "System Architecture & Data Health",
    href: "/data-health",
    domain: "GOVERNANCE & INFRASTRUCTURE",
    iconName: "Database",
  },
  {
    id: "exports",
    label: "Operational Export Archive",
    href: "/exports",
    domain: "GOVERNANCE & INFRASTRUCTURE",
    iconName: "FileText",
  },
];

export const NAV_DOMAINS = [
  "GRID OPERATIONS & DISPATCH",
  "ANALYTICS & BENCHMARKING",
  "GOVERNANCE & INFRASTRUCTURE",
] as const;
