"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Activity, AlertTriangle, Cpu, Gauge, Zap } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  TopologyResponse,
  TopologyTransformerNode,
  gridGuardApi,
} from "@/lib/api";
import { KpiCard } from "@/components/ui/KpiCard";
import { BadgeStatus, StatusBadge } from "@/components/ui/StatusBadge";
import { StatePanel } from "@/components/ui/StatePanel";
import { ChartContainer } from "@/components/ui/ChartContainer";
import { TruncatedId } from "@/components/ui/TruncatedId";

function statusToBadge(status: string): BadgeStatus {
  const s = status.toUpperCase();
  if (s.includes("SUSPECTED") || s.includes("NEGATIVE")) return "critical";
  if (s.includes("INSUFFICIENT") || s.includes("EXCESS")) return "warning";
  if (s === "BALANCED") return "success";
  return "info";
}

export default function AccountingPage() {
  const [topology, setTopology] = useState<TopologyResponse | null>(null);
  const [selectedTxId, setSelectedTxId] = useState<string>("");
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  // Custom Reconciliation Override State
  const [inputKwh, setInputKwh] = useState<string>("");
  const [lossPct, setLossPct] = useState<string>("3.5");
  const [reconciling, setReconciling] = useState<boolean>(false);
  const [customRec, setCustomRec] = useState<Record<string, unknown> | null>(null);

  const loadTopology = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await gridGuardApi.getTopology(15);
      setTopology(res);
      if (res.topology.transformers.length > 0) {
        const first = res.topology.transformers[0];
        setSelectedTxId(first.transformer.transformer_id);
        setInputKwh(String(first.simulated_input_kwh));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load topology");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadTopology();
  }, [loadTopology]);

  const transformers = topology?.topology.transformers ?? [];
  const selectedTx: TopologyTransformerNode | undefined =
    transformers.find((t) => t.transformer.transformer_id === selectedTxId) ??
    transformers[0];

  const activeRec = customRec ?? selectedTx?.reconciliation ?? {};

  const handleSelectTransformer = (tx: TopologyTransformerNode) => {
    setSelectedTxId(tx.transformer.transformer_id);
    setInputKwh(String(tx.simulated_input_kwh));
    setCustomRec(null);
  };

  const handleRunReconcile = async () => {
    if (!selectedTx) return;
    const parsedInput = Number(inputKwh);
    const parsedLoss = Number(lossPct);
    if (!Number.isFinite(parsedInput) || parsedInput <= 0) return;

    setReconciling(true);
    try {
      const res = await gridGuardApi.reconcileEnergy({
        transformer_id: selectedTx.transformer.transformer_id,
        feeder_id: selectedTx.transformer.feeder_id,
        num_meters: selectedTx.meters.length || 15,
        input_energy_kwh: parsedInput,
        technical_loss_method: "EMPIRICAL_LOSS_FACTOR",
        technical_loss_rate: Number.isFinite(parsedLoss) ? parsedLoss / 100 : 0.035,
      });
      setCustomRec(res.reconciliation);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reconciliation failed");
    } finally {
      setReconciling(false);
    }
  };

  if (loading) return <StatePanel state="loading" title="Loading feeder topology & energy balance" />;
  if (error) return <StatePanel state="error" message={error} onRetry={loadTopology} />;
  if (!selectedTx) return <StatePanel state="empty" />;

  const rawInput = activeRec["transformer_input_kwh"];
  const rawMetered = activeRec["downstream_metered_kwh"];
  const rawTechLoss = activeRec["technical_loss_kwh"];
  const rawResidual = activeRec["residual_loss_kwh"];
  const rawResidualPct = activeRec["residual_loss_pct"];

  const inputEnergy = typeof rawInput === "number" ? rawInput : null;
  const meteredEnergy = typeof rawMetered === "number" ? rawMetered : 0;
  const techLoss = typeof rawTechLoss === "number" ? rawTechLoss : null;
  const residual = typeof rawResidual === "number" ? rawResidual : null;
  const residualPct = typeof rawResidualPct === "number" ? rawResidualPct : null;
  const recStatus = String(activeRec["status"] ?? "UNKNOWN");

  const balanceChartData = [
    { name: "Input Energy", kwh: inputEnergy, fill: "#3B82F6" },
    { name: "Metered Sum", kwh: meteredEnergy, fill: "#10B981" },
    { name: "Tech Loss", kwh: techLoss, fill: "#06B6D4" },
    {
      name: "Unexplained Residual",
      kwh: residual !== null ? Math.max(0, residual) : null,
      fill: residualPct !== null && residualPct > 5 ? "#EF4444" : "#F59E0B",
    },
  ];

  const txComparisonData = transformers.map((t) => ({
    id: t.transformer.transformer_id,
    input:
      typeof t.reconciliation["transformer_input_kwh"] === "number"
        ? t.reconciliation["transformer_input_kwh"]
        : null,
    metered:
      typeof t.reconciliation["downstream_metered_kwh"] === "number"
        ? t.reconciliation["downstream_metered_kwh"]
        : 0,
    residual:
      typeof t.reconciliation["residual_loss_kwh"] === "number"
        ? Math.max(0, t.reconciliation["residual_loss_kwh"])
        : null,
  }));

  return (
    <div className="space-y-4">
      {topology?.simulation_notice && (
        <div className="rounded-lg border border-cyan-500/30 bg-cyan-500/10 px-3.5 py-2 text-[11px] text-cyan-200">
          {topology.simulation_notice} {topology.disclosure}
        </div>
      )}

      {recStatus === "INSUFFICIENT_DATA" && (
        <StatePanel
          state="insufficient_data"
          title={`Insufficient Downstream Coverage (${selectedTx.transformer.transformer_id})`}
          message={String(
            activeRec["status_rationale"] ??
              "Minimum meter coverage ratio was not met; energy balance reconciliation is deferred."
          )}
        />
      )}

      {/* KPI Strip */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard
          label="Transformer Input"
          value={
            inputEnergy !== null
              ? `${inputEnergy.toLocaleString(undefined, { maximumFractionDigits: 1 })} kWh`
              : "UNAVAILABLE"
          }
          accent="blue"
          icon={<Zap className="h-3.5 w-3.5" />}
          subtext={selectedTx.transformer.transformer_id}
        />
        <KpiCard
          label="Downstream Metered"
          value={`${meteredEnergy.toLocaleString(undefined, { maximumFractionDigits: 1 })} kWh`}
          accent="green"
          icon={<Activity className="h-3.5 w-3.5" />}
          subtext={`${selectedTx.meters.length} mapped smart meters`}
        />
        <KpiCard
          label="Est. Technical Loss"
          value={
            techLoss !== null
              ? `${techLoss.toLocaleString(undefined, { maximumFractionDigits: 1 })} kWh`
              : "UNAVAILABLE"
          }
          accent="cyan"
          icon={<Gauge className="h-3.5 w-3.5" />}
          subtext={techLoss !== null ? "Line & core technical loss" : "Deferred (insufficient coverage)"}
        />
        <KpiCard
          label="Unexplained Residual"
          value={
            residual !== null
              ? `${residual.toLocaleString(undefined, { maximumFractionDigits: 1 })} kWh`
              : "UNAVAILABLE"
          }
          delta={residualPct !== null ? `${residualPct.toFixed(1)}%` : undefined}
          deltaTone={residualPct !== null && residualPct > 5 ? "negative" : "neutral"}
          accent={
            residual === null ? "amber" : residualPct !== null && residualPct > 5 ? "red" : "amber"
          }
          icon={<AlertTriangle className="h-3.5 w-3.5" />}
          subtext={recStatus}
        />
      </div>

      {/* Interactive Feeder -> Transformer -> Smart Meter Topology */}
      <ChartContainer
        title="Interactive Feeder-to-Meter Topology"
        subtitle={`Feeder: ${topology?.topology.feeder_id} — Click a transformer node to inspect its energy balance & downstream meters`}
        action={<StatusBadge label={recStatus} status={statusToBadge(recStatus)} />}
      >
        <div className="space-y-4">
          {/* Transformer Selector Nodes */}
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            {transformers.map((tx) => {
              const id = tx.transformer.transformer_id;
              const isSelected = id === selectedTx.transformer.transformer_id;
              const st = String(tx.reconciliation["status"] ?? "UNKNOWN");
              const rawResPct = tx.reconciliation["residual_loss_pct"];
              const resPctText =
                typeof rawResPct === "number" ? `${rawResPct.toFixed(1)}%` : "UNAVAILABLE";
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() => handleSelectTransformer(tx)}
                  className={`flex flex-col items-start rounded-lg border p-3 text-left transition-all ${
                    isSelected
                      ? "border-[#06B6D4] bg-[#06B6D4]/10 shadow-sm"
                      : "border-[#1E293B] bg-[#0B0F17] hover:border-[#334155]"
                  }`}
                >
                  <div className="flex w-full items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 font-mono-telemetry text-xs font-semibold text-[#F8FAFC]">
                      <Cpu className="h-3.5 w-3.5 text-[#06B6D4]" />
                      {id}
                    </span>
                    <StatusBadge label={st.replaceAll("_", " ")} status={statusToBadge(st)} />
                  </div>
                  <div className="mt-2 flex w-full justify-between font-mono-telemetry text-[11px] text-[#94A3B8]">
                    <span>{tx.meters.length} meters</span>
                    <span>Residual: {resPctText}</span>
                  </div>
                </button>
              );
            })}
          </div>

          {/* Downstream Smart Meter Grid */}
          <div className="rounded-md border border-[#1E293B] bg-[#0B0F17] p-3">
            <div className="mb-2 flex items-center justify-between text-[11px] font-semibold uppercase tracking-wider text-[#94A3B8]">
              <span>Downstream Smart Meters ({selectedTx.transformer.transformer_id})</span>
              <span className="font-mono-telemetry text-[#64748B]">
                Window: {selectedTx.window_start} → {selectedTx.window_end}
              </span>
            </div>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 md:grid-cols-5">
              {selectedTx.meters.map((m) => (
                <Link
                  key={m.consumer_id}
                  href={`/?consumer_id=${encodeURIComponent(m.consumer_id)}`}
                  title={`Inspect ${m.consumer_id} in Consumer Investigation Dossier`}
                  className={`block rounded border px-2.5 py-2 text-[11px] transition-colors hover:border-[#06B6D4] ${
                    m.has_readings
                      ? "border-[#1E293B] bg-[#111827]"
                      : "border-amber-500/30 bg-amber-500/5"
                  }`}
                >
                  <TruncatedId id={m.consumer_id} head={6} tail={4} className="text-[#06B6D4]" />
                  <div className="mt-1 font-mono-telemetry text-[11px] text-[#94A3B8]">
                    {m.has_readings ? `${m.total_kwh.toLocaleString()} kWh` : "NO DATA"}
                  </div>
                </Link>
              ))}
            </div>
          </div>
        </div>
      </ChartContainer>

      {/* Charts + Interactive Reconciliation Control */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div className="lg:col-span-6">
          <ChartContainer
            title={`Energy Balance Breakdown (${selectedTx.transformer.transformer_id})`}
            subtitle="Transformer input vs. metered sum, technical loss & unexplained residual"
          >
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={balanceChartData} margin={{ top: 8, right: 12, bottom: 24, left: 8 }}>
                  <CartesianGrid stroke="#1E293B" strokeDasharray="3 3" />
                  <XAxis
                    dataKey="name"
                    tick={{ fill: "#94A3B8", fontSize: 10 }}
                    label={{
                      value: "Balance Component",
                      position: "insideBottom",
                      offset: -12,
                      fill: "#64748B",
                      fontSize: 10,
                    }}
                  />
                  <YAxis
                    tick={{ fill: "#64748B", fontSize: 10 }}
                    width={58}
                    label={{
                      value: "Energy (kWh)",
                      angle: -90,
                      position: "insideLeft",
                      fill: "#64748B",
                      fontSize: 10,
                    }}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#111827",
                      borderColor: "#334155",
                      fontSize: "11px",
                      color: "#F8FAFC",
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: "11px", paddingTop: "14px" }} />
                  <Bar dataKey="kwh" name="Energy (kWh)" radius={[4, 4, 0, 0]} isAnimationActive={false}>
                    {balanceChartData.map((entry, idx) => (
                      <Cell key={idx} fill={entry.fill} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </ChartContainer>
        </div>

        <div className="lg:col-span-6">
          <ChartContainer
            title="Feeder-Wide Transformer Comparison & Simulator"
            subtitle="Override transformer input or technical loss % to test reconciliation"
          >
            <div className="mb-3 flex flex-wrap items-end gap-2 rounded-md border border-[#1E293B] bg-[#0B0F17] p-2.5">
              <div>
                <label className="block text-[10px] font-semibold uppercase text-[#94A3B8]">
                  Input Energy (kWh)
                </label>
                <input
                  type="number"
                  value={inputKwh}
                  onChange={(e) => setInputKwh(e.target.value)}
                  className="mt-1 w-32 rounded border border-[#1E293B] bg-[#111827] px-2 py-1 font-mono-telemetry text-xs text-[#F8FAFC]"
                />
              </div>
              <div>
                <label className="block text-[10px] font-semibold uppercase text-[#94A3B8]">
                  Tech Loss (%)
                </label>
                <input
                  type="number"
                  step="0.5"
                  value={lossPct}
                  onChange={(e) => setLossPct(e.target.value)}
                  className="mt-1 w-24 rounded border border-[#1E293B] bg-[#111827] px-2 py-1 font-mono-telemetry text-xs text-[#F8FAFC]"
                />
              </div>
              <button
                type="button"
                onClick={() => void handleRunReconcile()}
                disabled={reconciling}
                className="rounded border border-[#06B6D4]/40 bg-[#06B6D4]/15 px-3 py-1.5 text-xs font-medium text-[#06B6D4] hover:bg-[#06B6D4]/25 disabled:opacity-40"
              >
                {reconciling ? "Reconciling..." : "Recalculate"}
              </button>
            </div>
            <div className="h-48 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={txComparisonData} margin={{ top: 6, right: 10, bottom: 24, left: 8 }}>
                  <CartesianGrid stroke="#1E293B" strokeDasharray="3 3" />
                  <XAxis
                    dataKey="id"
                    tick={{ fill: "#94A3B8", fontSize: 10 }}
                    label={{
                      value: "Distribution Transformer",
                      position: "insideBottom",
                      offset: -12,
                      fill: "#64748B",
                      fontSize: 10,
                    }}
                  />
                  <YAxis
                    tick={{ fill: "#64748B", fontSize: 10 }}
                    width={58}
                    label={{
                      value: "kWh",
                      angle: -90,
                      position: "insideLeft",
                      fill: "#64748B",
                      fontSize: 10,
                    }}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#111827",
                      borderColor: "#334155",
                      fontSize: "11px",
                      color: "#F8FAFC",
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: "11px", paddingTop: "14px" }} />
                  <Bar dataKey="input" name="Input kWh" fill="#3B82F6" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                  <Bar dataKey="metered" name="Metered kWh" fill="#10B981" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                  <Bar dataKey="residual" name="Residual kWh" fill="#EF4444" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </ChartContainer>
        </div>
      </div>
    </div>
  );
}
