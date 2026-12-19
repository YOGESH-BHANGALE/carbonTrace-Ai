"use client";

import { useState } from "react";
import { ChevronDown, ChevronRight, X } from "lucide-react";
import type { SnapshotResponse } from "@/lib/types";

interface StageInspectorDrawerProps {
  open: boolean;
  snapshot: SnapshotResponse;
  selectedStage: string | null;
  onClose: () => void;
}

function AccordionSection({
  title,
  defaultOpen = false,
  children,
}: {
  title: string;
  defaultOpen?: boolean;
  children: React.ReactNode;
}) {
  const [expanded, setExpanded] = useState(defaultOpen);
  return (
    <div className="border-b border-hairline py-3.5">
      <button
        onClick={() => setExpanded((e) => !e)}
        className="flex w-full items-center justify-between text-left text-[13px] font-semibold text-ink"
      >
        <span>{title}</span>
        {expanded ? (
          <ChevronDown className="h-4 w-4 text-inkSecondary" />
        ) : (
          <ChevronRight className="h-4 w-4 text-inkSecondary" />
        )}
      </button>
      {expanded && <div className="mt-2.5 space-y-2 text-[13px] text-inkSecondary">{children}</div>}
    </div>
  );
}

function Row({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-4">
      <span className="text-inkSecondary">{label}</span>
      <span className="font-medium text-ink tabular-nums text-right">{value}</span>
    </div>
  );
}

export function StageInspectorDrawer({
  open,
  snapshot,
  selectedStage,
  onClose,
}: StageInspectorDrawerProps) {
  if (!open || !selectedStage) return null;

  const { kpis, factors, live_equipment: eq } = snapshot;
  const stage = kpis.stages.find((s) => s.stage === selectedStage) ?? kpis.stages[0];
  if (!stage) return null;

  const totalHeat = kpis.total_heat_kwh ?? 0;
  const heatSharePct =
    stage.useful_heat_kwh !== null && totalHeat > 0 ? (stage.useful_heat_kwh / totalHeat) * 100 : 0;

  let liveState = "Modeled";
  let confidence: number | null = null;
  if (stage.stage === "mixing") {
    liveState = eq.mixer.state.replace(/_/g, " ");
    confidence = eq.mixer.confidence;
  } else if (stage.stage === "pasteurization") {
    liveState = eq.pasteurizer_pump.state.replace(/_/g, " ");
    confidence = eq.pasteurizer_pump.confidence;
  } else if (stage.stage === "packaging") {
    liveState = eq.filler.state.replace(/_/g, " ");
    confidence = eq.filler.confidence;
  }

  const elecCost = stage.grid_kwh * factors.grid_tariff;
  const gasCost = stage.gas_allocated_kwh * factors.gas_tariff;

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      {/* Backdrop */}
      <div
        className="absolute inset-0 bg-ink/20 transition-opacity"
        onClick={onClose}
      />

      {/* Slide-over drawer (440px) */}
      <aside className="relative z-10 flex h-full w-full max-w-[440px] flex-col border-l border-hairline bg-canvas shadow-xl">
        {/* Header */}
        <div className="flex items-start justify-between border-b border-hairline px-6 py-4">
          <div className="pr-4">
            <div className="text-[12px] font-medium text-inkSecondary">Stage inspector</div>
            <h2 className="mt-0.5 text-[18px] font-semibold text-ink">{stage.display_name}</h2>
            <div className="mt-1 flex items-center gap-2 text-[12px] text-inkSecondary">
              <span className="capitalize">{liveState}</span>
              {confidence !== null && (
                <>
                  <span>·</span>
                  <span className="tabular-nums">Model confidence {(confidence * 100).toFixed(0)}%</span>
                </>
              )}
            </div>
          </div>
          <button
            onClick={onClose}
            aria-label="Close inspector"
            className="rounded-md p-1.5 text-inkSecondary hover:bg-sidebar hover:text-ink"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Summary strip */}
        <div className="grid grid-cols-3 divide-x divide-hairline border-b border-hairline bg-sidebar/60 px-6 py-3.5">
          <div>
            <div className="text-[11px] text-inkSecondary">Emissions</div>
            <div className="mt-0.5 text-[16px] font-semibold text-ink tabular-nums">
              {stage.total_kg_co2e.toFixed(2)} <span className="text-[11px] font-normal text-inkSecondary">kg</span>
            </div>
          </div>
          <div className="pl-4">
            <div className="text-[11px] text-inkSecondary">Cost</div>
            <div className="mt-0.5 text-[16px] font-semibold text-ink tabular-nums">
              ₹{stage.cost_inr.toFixed(2)}
            </div>
          </div>
          <div className="pl-4">
            <div className="text-[11px] text-inkSecondary">Intensity</div>
            <div className="mt-0.5 text-[16px] font-semibold text-ink tabular-nums">
              {stage.co2e_g_per_pack === null ? (
                <span className="text-[13px] font-medium text-inkMuted">No intensity</span>
              ) : (
                <>
                  {stage.co2e_g_per_pack.toFixed(1)}{" "}
                  <span className="text-[11px] font-normal text-inkSecondary">g/pk</span>
                </>
              )}
            </div>
          </div>
        </div>

        {/* Scrollable expandable calculation sections */}
        <div className="flex-1 overflow-y-auto px-6 py-2">
          <AccordionSection title="Energy consumption" defaultOpen>
            <Row label="Grid electricity" value={`${stage.grid_kwh.toFixed(4)} kWh`} />
            <Row
              label="Steam mass"
              value={stage.steam_kg === null ? "Missing" : `${stage.steam_kg.toFixed(3)} kg`}
            />
            <Row
              label="Useful thermal heat"
              value={
                stage.useful_heat_kwh === null ? "—" : `${stage.useful_heat_kwh.toFixed(4)} kWh_th`
              }
            />
            <Row
              label="Allocated boiler gas (LHV)"
              value={`${stage.gas_allocated_kwh.toFixed(4)} kWh`}
            />
          </AccordionSection>

          <AccordionSection title="Scope 1 and Scope 2 emissions" defaultOpen>
            <Row label="Scope 1 (on-site boiler fuel)" value={`${stage.scope1_kg_co2e.toFixed(4)} kg CO₂e`} />
            <div className="rounded-md bg-sidebar px-3 py-2 font-mono text-[11px] text-inkSecondary tabular-nums">
              {stage.gas_allocated_kwh.toFixed(4)} kWh_LHV × {factors.gas_ef} kg/kWh ={" "}
              {stage.scope1_kg_co2e.toFixed(4)} kg CO₂e
            </div>
            <Row label="Scope 2 (purchased grid)" value={`${stage.scope2_kg_co2e.toFixed(4)} kg CO₂e`} />
            <div className="rounded-md bg-sidebar px-3 py-2 font-mono text-[11px] text-inkSecondary tabular-nums">
              {stage.grid_kwh.toFixed(4)} kWh × {factors.grid_ef} kg/kWh ={" "}
              {stage.scope2_kg_co2e.toFixed(4)} kg CO₂e
            </div>
            <p className="text-[12px] text-inkMuted">
              Fuel is counted once in Scope 1. On-site steam never adds Scope 1 emissions a second time.
            </p>
          </AccordionSection>

          {(stage.stage === "mixing" ||
            stage.stage === "pasteurization" ||
            (stage.useful_heat_kwh ?? 0) > 0) && (
            <AccordionSection title="Steam enthalpy and boiler gas allocation" defaultOpen>
              <div className="rounded-md bg-sidebar px-3 py-2 font-mono text-[11px] text-inkSecondary tabular-nums space-y-1">
                <div>
                  Useful heat = steam_kg × Δh ÷ 3600
                </div>
                <div>
                  = {stage.steam_kg === null ? "missing" : stage.steam_kg.toFixed(3)} kg ×{" "}
                  {factors.steam_delta_h} kJ/kg ÷ 3600 ={" "}
                  {stage.useful_heat_kwh === null ? "—" : stage.useful_heat_kwh.toFixed(4)} kWh_th
                </div>
              </div>
              <div className="rounded-md bg-sidebar px-3 py-2 font-mono text-[11px] text-inkSecondary tabular-nums space-y-1">
                <div>Heat share = {heatSharePct.toFixed(1)}% of total batch heat</div>
                <div>
                  Allocated gas ={" "}
                  {kpis.gas_kwh_lhv === null ? "—" : kpis.gas_kwh_lhv.toFixed(3)} ×{" "}
                  {(heatSharePct / 100).toFixed(4)} = {stage.gas_allocated_kwh.toFixed(4)} kWh_LHV
                </div>
              </div>
              <p className="text-[12px] text-inkMuted">
                Distribution and boiler losses are included in the proportional fuel allocation.
              </p>
            </AccordionSection>
          )}

          <AccordionSection title="Carbon intensity and cost breakdown">
            <Row
              label="Shared output denominator"
              value={`${kpis.accepted_packs} accepted packs`}
            />
            <Row
              label="Carbon intensity"
              value={
                stage.co2e_g_per_pack === null
                  ? "No intensity (0 output)"
                  : `${stage.co2e_g_per_pack.toFixed(2)} g CO₂e/pack`
              }
            />
            <Row label="Electricity cost" value={`₹${elecCost.toFixed(2)} (@ ₹${factors.grid_tariff}/kWh)`} />
            <Row label="Gas cost" value={`₹${gasCost.toFixed(2)} (@ ₹${factors.gas_tariff}/kWh)`} />
            <Row label="Total stage cost" value={`₹${stage.cost_inr.toFixed(2)}`} />
          </AccordionSection>

          <AccordionSection title="Methodology and provenance">
            <Row label="Measurement status" value={stage.measurement_status.replace(/_/g, " ")} />
            <Row label="Coverage status" value={stage.coverage_status} />
            <Row label="Electrical rule" value={<span className="font-mono text-[11px]">{stage.elec_rule}</span>} />
            {stage.therm_rule && (
              <Row label="Thermal rule" value={<span className="font-mono text-[11px]">{stage.therm_rule}</span>} />
            )}
            <Row label="Grid EF ID" value={<span className="font-mono text-[11px]">{factors.grid_ef_id}</span>} />
            <Row label="Gas EF ID" value={<span className="font-mono text-[11px]">{factors.gas_ef_id}</span>} />
            <Row label="Config version" value={<span className="font-mono text-[11px]">{factors.version_id}</span>} />
            <Row label="Applicable date" value={factors.applicable_date} />
            <p className="text-[12px] text-inkMuted">
              All emission factors and tariffs are illustrative assumptions for prototype testing — not official utility factors.
            </p>
          </AccordionSection>
        </div>
      </aside>
    </div>
  );
}
