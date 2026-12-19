"use client";

import { ChevronRight } from "lucide-react";
import type { MachineState, SnapshotResponse } from "@/lib/types";

interface EquipmentTableProps {
  snapshot: SnapshotResponse;
  selectedStage: string | null;
  onOpenInspector: (stage: string) => void;
}

const STATE_LABEL: Record<MachineState, { label: string; dot: string }> = {
  off: { label: "Off", dot: "#A3ACB9" },
  idle: { label: "Idle", dot: "#B45309" },
  productive: { label: "Productive", dot: "#087F5B" },
  suspected_degraded: { label: "Suspected degraded", dot: "#CD3D4B" },
  uncertain: { label: "Uncertain", dot: "#635BFF" },
};

export function EquipmentTable({ snapshot, selectedStage, onOpenInspector }: EquipmentTableProps) {
  const { kpis, live_equipment: eq, stage_rankings } = snapshot;

  const getLiveState = (stage: string): { label: string; dot: string } => {
    if (stage === "mixing") return STATE_LABEL[eq.mixer.state] ?? STATE_LABEL.off;
    if (stage === "pasteurization") return STATE_LABEL[eq.pasteurizer_pump.state] ?? STATE_LABEL.off;
    if (stage === "packaging") return STATE_LABEL[eq.filler.state] ?? STATE_LABEL.off;
    if (stage === "facility_background") return { label: "Constant", dot: "#8792A2" };
    if (stage === "residual_unassigned") return { label: "Unassigned", dot: "#8792A2" };
    return { label: "Bucket", dot: "#B45309" };
  };

  const getDeviation = (stage: string): number | null => {
    const r = stage_rankings.find((x) => x.stage === stage);
    return r ? r.excess_kg_co2e : null;
  };

  return (
    <section aria-label="Equipment performance">
      <div className="mb-3 flex items-baseline justify-between gap-2">
        <div>
          <h2 className="text-[16px] font-semibold text-ink">Equipment performance</h2>
          <p className="mt-0.5 text-[12px] text-inkSecondary">
            Stage-level electricity, steam heat, allocated gas, and emissions using a shared output denominator ({kpis.accepted_packs} packs).
          </p>
        </div>
      </div>

      <div className="overflow-x-auto border-y border-hairline bg-canvas">
        <table className="w-full min-w-[760px] text-left border-collapse">
          <thead>
            <tr className="border-b border-hairline text-[12px] font-medium text-inkSecondary">
              <th className="py-3 pr-4">Equipment</th>
              <th className="py-3 px-3">Operating state</th>
              <th className="py-3 px-3 text-right">Electricity</th>
              <th className="py-3 px-3 text-right">Useful heat</th>
              <th className="py-3 px-3 text-right">Allocated gas</th>
              <th className="py-3 px-3 text-right">Carbon emissions</th>
              <th className="py-3 px-3 text-right">Deviation</th>
              <th className="py-3 pl-3 text-right">Details</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-hairline text-[14px]">
            {kpis.stages.map((st) => {
              const ls = getLiveState(st.stage);
              const dev = getDeviation(st.stage);
              const selected = selectedStage === st.stage;
              return (
                <tr
                  key={st.stage}
                  onClick={() => onOpenInspector(st.stage)}
                  className={`h-[52px] cursor-pointer transition-colors ${
                    selected ? "bg-accentSoft/45" : "hover:bg-sidebar"
                  }`}
                >
                  <td className="py-2.5 pr-4">
                    <div className="font-medium text-ink">{st.display_name}</div>
                    <div className="text-[12px] text-inkSecondary">
                      {st.measurement_status.replace(/_/g, " ")}
                    </div>
                  </td>
                  <td className="py-2.5 px-3">
                    <span className="inline-flex items-center gap-2 text-[13px] text-inkSecondary whitespace-nowrap">
                      <span
                        className="h-2 w-2 rounded-full shrink-0"
                        style={{ backgroundColor: ls.dot }}
                      />
                      {ls.label}
                    </span>
                  </td>
                  <td className="py-2.5 px-3 text-right tabular-nums text-ink whitespace-nowrap">
                    {st.grid_kwh.toFixed(2)} <span className="text-[12px] text-inkSecondary">kWh</span>
                  </td>
                  <td className="py-2.5 px-3 text-right tabular-nums text-ink whitespace-nowrap">
                    {st.useful_heat_kwh === null ? (
                      <span className="text-inkMuted">—</span>
                    ) : (
                      <>
                        {st.useful_heat_kwh.toFixed(2)}{" "}
                        <span className="text-[12px] text-inkSecondary">kWh_th</span>
                      </>
                    )}
                  </td>
                  <td className="py-2.5 px-3 text-right tabular-nums text-ink whitespace-nowrap">
                    {st.gas_allocated_kwh.toFixed(2)}{" "}
                    <span className="text-[12px] text-inkSecondary">kWh</span>
                  </td>
                  <td className="py-2.5 px-3 text-right tabular-nums font-medium text-ink whitespace-nowrap">
                    {st.total_kg_co2e.toFixed(2)}{" "}
                    <span className="text-[12px] font-normal text-inkSecondary">kg CO₂e</span>
                  </td>
                  <td className="py-2.5 px-3 text-right tabular-nums whitespace-nowrap text-[13px]">
                    {dev === null ? (
                      <span className="text-inkMuted">—</span>
                    ) : (
                      <span
                        className={
                          dev > 0.5
                            ? "text-statusError font-medium"
                            : dev > 0.15
                            ? "text-statusWarning font-medium"
                            : dev < -0.15
                            ? "text-statusSuccess"
                            : "text-inkSecondary"
                        }
                      >
                        {dev > 0 ? "+" : ""}
                        {dev.toFixed(2)} kg
                      </span>
                    )}
                  </td>
                  <td className="py-2.5 pl-3 text-right">
                    <span className="inline-flex items-center gap-0.5 text-[13px] font-medium text-accent">
                      Inspect
                      <ChevronRight className="h-3.5 w-3.5" />
                    </span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
