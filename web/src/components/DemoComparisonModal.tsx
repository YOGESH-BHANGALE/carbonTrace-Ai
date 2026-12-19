"use client";

import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { api } from "@/lib/api";
import type { FixtureVerifyResponse } from "@/lib/types";

interface DemoComparisonModalProps {
  open: boolean;
  onClose: () => void;
}

export function DemoComparisonModal({ open, onClose }: DemoComparisonModalProps) {
  const [data, setData] = useState<FixtureVerifyResponse | null>(null);
  const [revealed, setRevealed] = useState(false);

  useEffect(() => {
    if (!open) return;
    setRevealed(false);
    api.verifyFixture().then(setData).catch(() => {});
  }, [open]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/25 p-4">
      <div className="w-full max-w-3xl max-h-[90vh] overflow-y-auto rounded-lg border border-hairline bg-canvas shadow-xl">
        {/* Header */}
        <div className="flex items-start justify-between border-b border-hairline px-6 py-4">
          <div>
            <h2 className="text-[16px] font-semibold text-ink">
              Steam Reveal comparison
            </h2>
            <p className="mt-0.5 text-[13px] text-inkSecondary">
              Exact fixed regression fixture served from <span className="font-mono text-[12px]">GET /fixture/verify</span>.
            </p>
          </div>
          <button
            onClick={onClose}
            aria-label="Close modal"
            className="rounded-md p-1 text-inkSecondary hover:bg-sidebar hover:text-ink"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="px-6 py-5">
          {!data ? (
            <div className="py-10 text-center text-[13px] text-inkSecondary">
              Loading regression fixture…
            </div>
          ) : (
            <>
              <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-md border border-hairline bg-sidebar px-4 py-3">
                <p className="text-[13px] text-inkSecondary max-w-lg">
                  {revealed
                    ? "Both batches used 10 kWh electricity for 100 packs, but Batch B consumed +10 kg pasteurizer steam (+7.5 kWh boiler gas LHV)."
                    : "Before revealing steam: Batch A and Batch B both produced 100 packs and consumed exactly 10 kWh of grid electricity. Which emitted more?"}
                </p>
                <button
                  onClick={() => setRevealed(!revealed)}
                  className="inline-flex h-[34px] shrink-0 items-center rounded-md bg-accent px-3.5 text-[13px] font-medium text-white transition-colors hover:bg-accentHover"
                >
                  {revealed ? "Hide steam layer" : "Reveal steam layer"}
                </button>
              </div>

              <div className="overflow-x-auto border-y border-hairline">
                <table className="w-full text-left text-[13px]">
                  <thead>
                    <tr className="border-b border-hairline text-[12px] font-medium text-inkSecondary">
                      <th className="py-2.5 pr-4">Batch metric</th>
                      <th className="py-2.5 px-3 text-right">Batch A (Ref)</th>
                      <th className="py-2.5 px-3 text-right">Batch B (Loss)</th>
                      <th className="py-2.5 px-3 text-right">50% recovery</th>
                      <th className="py-2.5 pl-3 text-right">100% recovery</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-hairline tabular-nums">
                    <tr>
                      <td className="py-2.5 pr-4 text-ink">Accepted packs</td>
                      <td className="py-2.5 px-3 text-right">{data.reference.accepted_packs}</td>
                      <td className="py-2.5 px-3 text-right">{data.steam_loss.accepted_packs}</td>
                      <td className="py-2.5 px-3 text-right">100</td>
                      <td className="py-2.5 pl-3 text-right">100</td>
                    </tr>
                    <tr>
                      <td className="py-2.5 pr-4 text-ink">Grid electricity (kWh)</td>
                      <td className="py-2.5 px-3 text-right">{data.reference.grid_kwh.toFixed(1)}</td>
                      <td className="py-2.5 px-3 text-right">{data.steam_loss.grid_kwh.toFixed(1)}</td>
                      <td className="py-2.5 px-3 text-right">10.0</td>
                      <td className="py-2.5 pl-3 text-right">10.0</td>
                    </tr>
                    {revealed && (
                      <>
                        <tr>
                          <td className="py-2.5 pr-4 text-ink">Mixer steam (kg) / gas (kWh)</td>
                          <td className="py-2.5 px-3 text-right">10.0 / {data.reference.gas_mixer_kwh.toFixed(1)}</td>
                          <td className="py-2.5 px-3 text-right">10.0 / {data.steam_loss.gas_mixer_kwh.toFixed(1)}</td>
                          <td className="py-2.5 px-3 text-right">10.0 / 7.5</td>
                          <td className="py-2.5 pl-3 text-right">10.0 / 7.5</td>
                        </tr>
                        <tr className="bg-statusWarningSoft/40">
                          <td className="py-2.5 pr-4 font-medium text-ink">Pasteurizer steam (kg) / gas (kWh)</td>
                          <td className="py-2.5 px-3 text-right">30.0 / {data.reference.gas_pasteurizer_kwh.toFixed(1)}</td>
                          <td className="py-2.5 px-3 text-right font-medium text-statusError">40.0 / {data.steam_loss.gas_pasteurizer_kwh.toFixed(1)}</td>
                          <td className="py-2.5 px-3 text-right text-statusSuccess">35.0 / 26.25</td>
                          <td className="py-2.5 pl-3 text-right text-statusSuccess">30.0 / 22.5</td>
                        </tr>
                        <tr>
                          <td className="py-2.5 pr-4 text-ink">Delivered heat (kWh_th)</td>
                          <td className="py-2.5 px-3 text-right">{data.reference.total_heat_kwh?.toFixed(1)}</td>
                          <td className="py-2.5 px-3 text-right text-statusError">{data.steam_loss.total_heat_kwh?.toFixed(1)}</td>
                          <td className="py-2.5 px-3 text-right">{data.recovery_50.results.projected_heat_kwh.toFixed(1)}</td>
                          <td className="py-2.5 pl-3 text-right">{data.recovery_100.results.projected_heat_kwh.toFixed(1)}</td>
                        </tr>
                        <tr>
                          <td className="py-2.5 pr-4 text-ink">Delivered SEC (kWh/pack)</td>
                          <td className="py-2.5 px-3 text-right">{data.reference.sec_kwh_per_pack?.toFixed(2)}</td>
                          <td className="py-2.5 px-3 text-right text-statusError">{data.steam_loss.sec_kwh_per_pack?.toFixed(2)}</td>
                          <td className="py-2.5 px-3 text-right">{data.recovery_50.results.projected_sec_kwh_per_pack?.toFixed(2)}</td>
                          <td className="py-2.5 pl-3 text-right">{data.recovery_100.results.projected_sec_kwh_per_pack?.toFixed(2)}</td>
                        </tr>
                        <tr>
                          <td className="py-2.5 pr-4 font-medium text-ink">Total kg CO₂e (g/pack)</td>
                          <td className="py-2.5 px-3 text-right">{data.reference.total_kg_co2e.toFixed(1)} ({data.reference.co2e_g_per_pack?.toFixed(0)})</td>
                          <td className="py-2.5 px-3 text-right font-medium text-statusError">{data.steam_loss.total_kg_co2e.toFixed(1)} ({data.steam_loss.co2e_g_per_pack?.toFixed(0)})</td>
                          <td className="py-2.5 px-3 text-right text-statusSuccess">{data.recovery_50.results.projected_total_kg_co2e.toFixed(2)} (−{data.recovery_50.results.co2e_saved_kg.toFixed(2)})</td>
                          <td className="py-2.5 pl-3 text-right text-statusSuccess">{data.recovery_100.results.projected_total_kg_co2e.toFixed(1)} (−{data.recovery_100.results.co2e_saved_kg.toFixed(1)})</td>
                        </tr>
                        <tr>
                          <td className="py-2.5 pr-4 font-medium text-ink">Cost (INR)</td>
                          <td className="py-2.5 px-3 text-right">₹{data.reference.total_cost_inr.toFixed(0)}</td>
                          <td className="py-2.5 px-3 text-right font-medium text-statusError">₹{data.steam_loss.total_cost_inr.toFixed(0)}</td>
                          <td className="py-2.5 px-3 text-right text-statusSuccess">₹{data.recovery_50.results.projected_cost_inr.toFixed(0)} (−₹{data.recovery_50.results.cost_saved_inr.toFixed(0)})</td>
                          <td className="py-2.5 pl-3 text-right text-statusSuccess">₹{data.recovery_100.results.projected_cost_inr.toFixed(0)} (−₹{data.recovery_100.results.cost_saved_inr.toFixed(0)})</td>
                        </tr>
                      </>
                    )}
                  </tbody>
                </table>
              </div>

              <p className="mt-4 text-[12px] text-inkMuted">
                {data.disclaimer} Actual observed batches and hypothetical recovery projections are strictly separated.
              </p>
            </>
          )}
        </div>

        <div className="flex justify-end border-t border-hairline px-6 py-3">
          <button
            onClick={onClose}
            className="inline-flex h-[34px] items-center rounded-md border border-hairline bg-canvas px-3.5 text-[13px] font-medium text-ink hover:bg-sidebar"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
