"use client";

import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "@/lib/api";
import type { SnapshotResponse, WhatIfRecord } from "@/lib/types";

interface WhatIfPanelProps {
  snapshot: SnapshotResponse;
  onWhatIfSaved: () => void;
}

export function WhatIfPanel({ snapshot, onWhatIfSaved }: WhatIfPanelProps) {
  const { kpis, baseline, run, live_equipment: eq, what_if_history } = snapshot;

  const [recoveryPct, setRecoveryPct] = useState(50);
  const [idleReductionPct, setIdleReductionPct] = useState(0);
  const [simResult, setSimResult] = useState<WhatIfRecord | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    setSimResult(what_if_history[0] ?? null);
  }, [run.run_id]);

  const refPastSteam =
    run.source_type === "fixture"
      ? 30.0
      : baseline.status === "available" && baseline.pasteurizer_steam_kg
      ? baseline.pasteurizer_steam_kg
      : 30.0;

  const excessSteamKg = Math.max(0, (kpis.pasteurizer_steam_kg ?? 0) - refPastSteam);
  const hasExcessIdle = eq.excess_filler_idle_kwh > 0.001;

  async function handleRun() {
    setLoading(true);
    try {
      const res = await api.runWhatIf(run.run_id, {
        recovery_pct: recoveryPct,
        idle_reduction_pct: idleReductionPct,
        reference_pasteurizer_steam_kg: refPastSteam,
      });
      setSimResult(res);
      onWhatIfSaved();
    } finally {
      setLoading(false);
    }
  }

  const compareData = simResult
    ? [
        {
          metric: "Total CO₂e (kg)",
          Observed: Number(simResult.results.baseline_total_kg_co2e.toFixed(2)),
          Projected: Number(simResult.results.projected_total_kg_co2e.toFixed(2)),
        },
        {
          metric: "Gas LHV (kWh)",
          Observed: Number((kpis.gas_kwh_lhv ?? 0).toFixed(2)),
          Projected: Number(simResult.results.projected_gas_kwh_lhv.toFixed(2)),
        },
        {
          metric: "Heat (kWh_th)",
          Observed: Number((kpis.total_heat_kwh ?? 0).toFixed(2)),
          Projected: Number(simResult.results.projected_heat_kwh.toFixed(2)),
        },
      ]
    : [];

  return (
    <div className="space-y-8">
      <div className="grid grid-cols-1 gap-8 lg:grid-cols-12">
        {/* Controls */}
        <div className="lg:col-span-5 space-y-6">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-[16px] font-semibold text-ink">Recovery parameters</h2>
              <span className="rounded bg-sidebar border border-hairline px-1.5 py-0.5 text-[11px] font-medium text-inkSecondary">
                HYPOTHETICAL
              </span>
            </div>
            <p className="mt-1 text-[13px] text-inkSecondary">
              Models excess pasteurizer steam recovery while holding output ({kpis.accepted_packs} packs) and boiler efficiency ({(snapshot.factors.boiler_efficiency * 100).toFixed(0)}%) fixed. Observed batch records are never overwritten.
            </p>
          </div>

          <div className="space-y-5 border-y border-hairline py-5">
            <div>
              <div className="mb-2 flex items-baseline justify-between text-[13px]">
                <label htmlFor="recovery-slider" className="font-medium text-ink">
                  Excess steam recovery
                </label>
                <span className="font-semibold text-ink tabular-nums">
                  {recoveryPct}% · {((excessSteamKg * recoveryPct) / 100).toFixed(2)} of{" "}
                  {excessSteamKg.toFixed(2)} kg
                </span>
              </div>
              <input
                id="recovery-slider"
                type="range"
                min={0}
                max={100}
                step={5}
                value={recoveryPct}
                onChange={(e) => setRecoveryPct(Number(e.target.value))}
                className="ct-range w-full"
              />
              <div className="mt-1.5 flex justify-between text-[11px] text-inkMuted tabular-nums">
                <span>0%</span>
                <span>50%</span>
                <span>100%</span>
              </div>
            </div>

            {hasExcessIdle && (
              <div>
                <div className="mb-2 flex items-baseline justify-between text-[13px]">
                  <label htmlFor="idle-slider" className="font-medium text-ink">
                    Filler idle reduction
                  </label>
                  <span className="font-semibold text-ink tabular-nums">
                    {idleReductionPct}% · {(eq.excess_filler_idle_kwh * (idleReductionPct / 100)).toFixed(3)} kWh
                  </span>
                </div>
                <input
                  id="idle-slider"
                  type="range"
                  min={0}
                  max={100}
                  step={10}
                  value={idleReductionPct}
                  onChange={(e) => setIdleReductionPct(Number(e.target.value))}
                  className="ct-range w-full"
                />
              </div>
            )}
          </div>

          <button
            onClick={handleRun}
            disabled={loading}
            className="inline-flex h-[36px] items-center justify-center rounded-md bg-accent px-4 text-[14px] font-medium text-white transition-colors hover:bg-accentHover disabled:opacity-50"
          >
            {loading ? "Calculating…" : "Calculate and save projection"}
          </button>
        </div>

        {/* Observed vs Projected financial table + bar chart */}
        <div className="lg:col-span-7 space-y-6">
          {!simResult ? (
            <div className="flex h-[240px] items-center justify-center rounded-lg border border-hairline bg-sidebar/40 text-[13px] text-inkSecondary">
              Adjust the recovery slider and run a simulation to view projected savings.
            </div>
          ) : (
            <>
              {/* Key savings strip */}
              <div className="grid grid-cols-2 gap-4 border-y border-hairline py-4 sm:grid-cols-4 sm:divide-x sm:divide-hairline">
                <div className="sm:pr-4">
                  <div className="text-[12px] text-inkSecondary">Carbon reduction</div>
                  <div className="mt-1 text-[22px] font-semibold text-statusSuccess tabular-nums">
                    −{simResult.results.co2e_saved_kg.toFixed(2)} <span className="text-[12px] font-normal text-inkSecondary">kg</span>
                  </div>
                </div>
                <div className="sm:px-4">
                  <div className="text-[12px] text-inkSecondary">Cost reduction</div>
                  <div className="mt-1 text-[22px] font-semibold text-statusSuccess tabular-nums">
                    −₹{simResult.results.cost_saved_inr.toFixed(2)}
                  </div>
                </div>
                <div className="sm:px-4">
                  <div className="text-[12px] text-inkSecondary">Gas saved</div>
                  <div className="mt-1 text-[22px] font-semibold text-ink tabular-nums">
                    {simResult.results.gas_saved_kwh_lhv.toFixed(2)} <span className="text-[12px] font-normal text-inkSecondary">kWh</span>
                  </div>
                </div>
                <div className="sm:pl-4">
                  <div className="text-[12px] text-inkSecondary">Heat recovered</div>
                  <div className="mt-1 text-[22px] font-semibold text-ink tabular-nums">
                    {simResult.results.recovered_heat_kwh.toFixed(2)} <span className="text-[12px] font-normal text-inkSecondary">kWh_th</span>
                  </div>
                </div>
              </div>

              {/* Before-and-after chart */}
              <div className="h-[210px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={compareData} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                    <CartesianGrid vertical={false} stroke="#EEF2F6" />
                    <XAxis
                      dataKey="metric"
                      axisLine={{ stroke: "#E3E8EE" }}
                      tickLine={false}
                      tick={{ fontSize: 12, fill: "#697386" }}
                    />
                    <YAxis
                      axisLine={false}
                      tickLine={false}
                      tick={{ fontSize: 11, fill: "#8792A2" }}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#FFFFFF",
                        border: "1px solid #E3E8EE",
                        borderRadius: "6px",
                        fontSize: "12px",
                      }}
                    />
                    <Bar dataKey="Observed" fill="#CBD5E1" radius={[4, 4, 0, 0]} maxBarSize={44} isAnimationActive={false} />
                    <Bar dataKey="Projected" fill="#635BFF" radius={[4, 4, 0, 0]} maxBarSize={44} isAnimationActive={false} />
                  </BarChart>
                </ResponsiveContainer>
              </div>

              {/* Comparison table */}
              <table className="w-full text-left text-[13px] border-t border-hairline">
                <thead>
                  <tr className="border-b border-hairline text-[12px] font-medium text-inkSecondary">
                    <th className="py-2.5">Metric</th>
                    <th className="py-2.5 text-right">Observed</th>
                    <th className="py-2.5 text-right">Projected (Hypothetical)</th>
                    <th className="py-2.5 text-right">Delta</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-hairline tabular-nums">
                  <tr>
                    <td className="py-2.5 text-ink">Total emissions</td>
                    <td className="py-2.5 text-right text-inkSecondary">{simResult.results.baseline_total_kg_co2e.toFixed(2)} kg</td>
                    <td className="py-2.5 text-right font-medium text-ink">{simResult.results.projected_total_kg_co2e.toFixed(2)} kg</td>
                    <td className="py-2.5 text-right text-statusSuccess">−{simResult.results.co2e_saved_kg.toFixed(2)} kg</td>
                  </tr>
                  <tr>
                    <td className="py-2.5 text-ink">Batch energy cost</td>
                    <td className="py-2.5 text-right text-inkSecondary">₹{simResult.results.baseline_cost_inr.toFixed(2)}</td>
                    <td className="py-2.5 text-right font-medium text-ink">₹{simResult.results.projected_cost_inr.toFixed(2)}</td>
                    <td className="py-2.5 text-right text-statusSuccess">−₹{simResult.results.cost_saved_inr.toFixed(2)}</td>
                  </tr>
                  <tr>
                    <td className="py-2.5 text-ink">Carbon intensity</td>
                    <td className="py-2.5 text-right text-inkSecondary">
                      {kpis.co2e_g_per_pack === null ? "No intensity" : `${kpis.co2e_g_per_pack.toFixed(1)} g/pack`}
                    </td>
                    <td className="py-2.5 text-right font-medium text-ink">
                      {simResult.results.projected_co2e_g_per_pack === null
                        ? "No intensity"
                        : `${simResult.results.projected_co2e_g_per_pack.toFixed(1)} g/pack`}
                    </td>
                    <td className="py-2.5 text-right text-statusSuccess">
                      {kpis.co2e_g_per_pack !== null && simResult.results.projected_co2e_g_per_pack !== null
                        ? `−${(kpis.co2e_g_per_pack - simResult.results.projected_co2e_g_per_pack).toFixed(1)} g/pk`
                        : "—"}
                    </td>
                  </tr>
                  <tr>
                    <td className="py-2.5 text-ink">Delivered SEC</td>
                    <td className="py-2.5 text-right text-inkSecondary">
                      {kpis.sec_kwh_per_pack === null ? "No intensity" : `${kpis.sec_kwh_per_pack.toFixed(3)} kWh/pack`}
                    </td>
                    <td className="py-2.5 text-right font-medium text-ink">
                      {simResult.results.projected_sec_kwh_per_pack === null
                        ? "No intensity"
                        : `${simResult.results.projected_sec_kwh_per_pack.toFixed(3)} kWh/pack`}
                    </td>
                    <td className="py-2.5 text-right text-statusSuccess">
                      {kpis.sec_kwh_per_pack !== null && simResult.results.projected_sec_kwh_per_pack !== null
                        ? `−${(kpis.sec_kwh_per_pack - simResult.results.projected_sec_kwh_per_pack).toFixed(3)}`
                        : "—"}
                    </td>
                  </tr>
                </tbody>
              </table>
            </>
          )}
        </div>
      </div>

      {/* Saved hypothetical history */}
      {what_if_history.length > 0 && (
        <div>
          <h3 className="mb-2.5 text-[14px] font-semibold text-ink">Saved hypothetical scenarios</h3>
          <div className="overflow-x-auto border-y border-hairline">
            <table className="w-full min-w-[600px] text-left text-[13px]">
              <thead>
                <tr className="border-b border-hairline text-[12px] font-medium text-inkSecondary">
                  <th className="py-2.5 pr-4">Scenario ID</th>
                  <th className="py-2.5 px-3">Status</th>
                  <th className="py-2.5 px-3 text-right">Recovery</th>
                  <th className="py-2.5 px-3 text-right">Carbon saved</th>
                  <th className="py-2.5 pl-3 text-right">Cost saved</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline tabular-nums">
                {what_if_history.map((w) => (
                  <tr
                    key={w.what_if_id}
                    onClick={() => setSimResult(w)}
                    className="cursor-pointer hover:bg-sidebar"
                  >
                    <td className="py-2.5 pr-4 font-mono text-[12px] text-ink">{w.what_if_id}</td>
                    <td className="py-2.5 px-3 text-[12px] text-inkSecondary">{w.record_status}</td>
                    <td className="py-2.5 px-3 text-right">{w.recovery_pct}%</td>
                    <td className="py-2.5 px-3 text-right text-statusSuccess">
                      −{w.results.co2e_saved_kg.toFixed(2)} kg
                    </td>
                    <td className="py-2.5 pl-3 text-right text-statusSuccess">
                      −₹{w.results.cost_saved_inr.toFixed(2)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
