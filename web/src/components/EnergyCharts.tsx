"use client";

import { useState } from "react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Pause, Play, SkipForward } from "lucide-react";
import type { SnapshotResponse } from "@/lib/types";

interface EnergyChartsProps {
  snapshot: SnapshotResponse;
  onControl: (
    action: "play" | "pause" | "step" | "seek" | "speed",
    stepSeconds?: number,
    cursorIdx?: number
  ) => void;
  showSecBreakdown?: boolean;
}

function CustomTooltip({
  active,
  payload,
  label,
}: {
  active?: boolean;
  payload?: Array<{ name: string; value: number | null; color: string }>;
  label?: string;
}) {
  if (!active || !payload || payload.length === 0) return null;
  return (
    <div className="rounded-lg border border-hairline bg-canvas px-3 py-2.5 shadow-sm text-[12px]">
      <div className="mb-1.5 font-mono text-[11px] font-medium text-inkSecondary">{label} UTC</div>
      <div className="space-y-1">
        {payload.map((entry) => (
          <div key={entry.name} className="flex items-center justify-between gap-4">
            <span className="flex items-center gap-1.5 text-inkSecondary">
              <span
                className="h-2 w-2 rounded-full shrink-0"
                style={{ backgroundColor: entry.color }}
              />
              {entry.name}
            </span>
            <span className="font-medium text-ink tabular-nums">
              {entry.value === null || entry.value === undefined
                ? "—"
                : Number(entry.value).toFixed(2)}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

export function EnergyCharts({ snapshot, onControl, showSecBreakdown = false }: EnergyChartsProps) {
  const [thermalView, setThermalView] = useState<"heat" | "gas">("heat");
  const { series, kpis, run, baseline, factors } = snapshot;

  const progress =
    run.total_rows > 1 ? Math.round((run.cursor_idx / (run.total_rows - 1)) * 100) : 0;

  // Identify contiguous uncertain windows for subtle chart highlighting
  const uncertainRanges: Array<{ start: string; end: string }> = [];
  let uStart: string | null = null;
  let lastTs = "";
  for (const pt of series) {
    if (pt.is_uncertain) {
      if (!uStart) uStart = pt.ts;
      lastTs = pt.ts;
    } else if (uStart) {
      uncertainRanges.push({ start: uStart, end: lastTs });
      uStart = null;
    }
  }
  if (uStart) uncertainRanges.push({ start: uStart, end: lastTs });

  // Average reference power (for subtle horizontal dashed comparison line)
  const refAvgKw =
    baseline.status === "available" && baseline.grid_kwh
      ? (baseline.grid_kwh * 3600) / Math.max(1, run.total_rows)
      : null;

  return (
    <div className="space-y-6">
      {/* Compact playback & timeline toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-hairline pb-3">
        <div className="flex items-center gap-1.5">
          <button
            onClick={() => onControl(run.is_playing ? "pause" : "play")}
            className="inline-flex h-[32px] items-center gap-1.5 rounded-md border border-hairline bg-canvas px-2.5 text-[12px] font-medium text-ink transition-colors hover:bg-sidebar"
          >
            {run.is_playing ? (
              <Pause className="h-3.5 w-3.5 text-inkSecondary" strokeWidth={1.75} />
            ) : (
              <Play className="h-3.5 w-3.5 text-accent" strokeWidth={1.85} />
            )}
            {run.is_playing ? "Pause" : "Replay 20×"}
          </button>
          <button
            onClick={() => onControl("step", 1)}
            className="inline-flex h-[32px] items-center gap-1 rounded-md border border-hairline bg-canvas px-2 text-[12px] text-inkSecondary transition-colors hover:bg-sidebar hover:text-ink tabular-nums"
          >
            <SkipForward className="h-3 w-3" />
            +1s
          </button>
          <button
            onClick={() => onControl("step", 10)}
            className="inline-flex h-[32px] items-center gap-1 rounded-md border border-hairline bg-canvas px-2 text-[12px] text-inkSecondary transition-colors hover:bg-sidebar hover:text-ink tabular-nums"
          >
            <SkipForward className="h-3 w-3" />
            +10s
          </button>
        </div>

        <div className="flex min-w-[200px] flex-1 items-center gap-3">
          <input
            type="range"
            min={0}
            max={Math.max(1, run.total_rows - 1)}
            value={run.cursor_idx}
            onChange={(e) => onControl("seek", undefined, Number(e.target.value))}
            aria-label="Replay timeline"
            className="ct-range flex-1"
          />
          <span className="shrink-0 text-[12px] text-inkSecondary tabular-nums whitespace-nowrap">
            {run.cursor_idx + 1}s / {run.total_rows}s ({progress}%)
          </span>
        </div>
      </div>

      {/* Chart 1: Electrical Main Meter & NILM Stack */}
      <div>
        <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
          <div>
            <h3 className="text-[15px] font-semibold text-ink">
              Electrical demand and NILM decomposition
            </h3>
            <p className="mt-0.5 text-[12px] text-inkSecondary">
              Main meter average power (kW) with estimated machine allocation, 2 kW background, and unassigned residual.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3 text-[11px] text-inkSecondary">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-0.5 w-3 bg-ink" /> Main kW
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-sm bg-[#635BFF]" /> Filler
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-sm bg-[#8B85FF]" /> Mixer
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-sm bg-[#B8B4FF]" /> Pump
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-sm bg-[#CBD5E1]" /> Background
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-sm bg-[#F1C5C9]" /> Residual
            </span>
          </div>
        </div>

        <div className="h-[250px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart
              data={series}
              syncId="carbontrace-sync"
              margin={{ top: 8, right: 12, left: -12, bottom: 0 }}
            >
              <CartesianGrid vertical={false} stroke="#EEF2F6" />
              <XAxis
                dataKey="ts"
                axisLine={{ stroke: "#E3E8EE" }}
                tickLine={false}
                tick={{ fontSize: 11, fill: "#8792A2" }}
                minTickGap={52}
              />
              <YAxis
                axisLine={false}
                tickLine={false}
                tick={{ fontSize: 11, fill: "#8792A2" }}
                unit=" kW"
                width={58}
              />
              <Tooltip content={<CustomTooltip />} />

              {uncertainRanges.slice(0, 12).map((rng, idx) => (
                <ReferenceArea
                  key={idx}
                  x1={rng.start}
                  x2={rng.end}
                  fill="#635BFF"
                  fillOpacity={0.07}
                />
              ))}

              {refAvgKw !== null && (
                <ReferenceLine
                  y={refAvgKw}
                  stroke="#8792A2"
                  strokeDasharray="3 3"
                  strokeWidth={1}
                />
              )}

              <Area
                type="monotone"
                dataKey="background_kw"
                name="Background (kW)"
                stackId="elec"
                stroke="#94A3B8"
                strokeWidth={0.75}
                fill="#CBD5E1"
                fillOpacity={0.45}
                isAnimationActive={false}
              />
              <Area
                type="monotone"
                dataKey="pump_kw"
                name="Pasteurizer pump (kW)"
                stackId="elec"
                stroke="#A5A0FF"
                strokeWidth={0.75}
                fill="#B8B4FF"
                fillOpacity={0.42}
                isAnimationActive={false}
              />
              <Area
                type="monotone"
                dataKey="mixer_kw"
                name="Mixer (kW)"
                stackId="elec"
                stroke="#7A73FF"
                strokeWidth={0.75}
                fill="#8B85FF"
                fillOpacity={0.35}
                isAnimationActive={false}
              />
              <Area
                type="monotone"
                dataKey="filler_kw"
                name="Filler (kW)"
                stackId="elec"
                stroke="#635BFF"
                strokeWidth={0.75}
                fill="#635BFF"
                fillOpacity={0.28}
                isAnimationActive={false}
              />
              <Area
                type="monotone"
                dataKey="residual_kw"
                name="Residual (kW)"
                stackId="elec"
                stroke="#CD3D4B"
                strokeWidth={0.75}
                fill="#F1C5C9"
                fillOpacity={0.5}
                isAnimationActive={false}
              />
              <Line
                type="monotone"
                dataKey="main_kw"
                name="Main meter (kW)"
                stroke="#1A1F36"
                strokeWidth={1.5}
                dot={false}
                activeDot={{ r: 3.5, fill: "#1A1F36", stroke: "#FFFFFF", strokeWidth: 1.5 }}
                isAnimationActive={false}
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Hairline separator */}
      <div className="border-t border-hairline" />

      {/* Chart 2: Separate Aligned Thermal Chart */}
      <div>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-[15px] font-semibold text-ink">
              Thermal energy and boiler fuel allocation
            </h3>
            <p className="mt-0.5 text-[12px] text-inkSecondary">
              Separate axis (Δh = {factors.steam_delta_h} kJ/kg illustrative). Steam is never inferred from electricity.
            </p>
          </div>
          <div className="inline-flex rounded-md border border-hairline bg-sidebar p-0.5 text-[12px]">
            <button
              onClick={() => setThermalView("heat")}
              className={`rounded px-2.5 py-1 font-medium transition-colors ${
                thermalView === "heat"
                  ? "bg-canvas text-ink shadow-sm"
                  : "text-inkSecondary hover:text-ink"
              }`}
            >
              Useful heat (kW_th)
            </button>
            <button
              onClick={() => setThermalView("gas")}
              className={`rounded px-2.5 py-1 font-medium transition-colors ${
                thermalView === "gas"
                  ? "bg-canvas text-ink shadow-sm"
                  : "text-inkSecondary hover:text-ink"
              }`}
            >
              Boiler gas (kW_LHV)
            </button>
          </div>
        </div>

        <div className="h-[195px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart
              data={series}
              syncId="carbontrace-sync"
              margin={{ top: 8, right: 12, left: -12, bottom: 0 }}
            >
              <CartesianGrid vertical={false} stroke="#EEF2F6" />
              <XAxis
                dataKey="ts"
                axisLine={{ stroke: "#E3E8EE" }}
                tickLine={false}
                tick={{ fontSize: 11, fill: "#8792A2" }}
                minTickGap={52}
              />
              <YAxis
                axisLine={false}
                tickLine={false}
                tick={{ fontSize: 11, fill: "#8792A2" }}
                unit=" kW"
                width={58}
              />
              <Tooltip content={<CustomTooltip />} />

              {thermalView === "heat" ? (
                <>
                  <Area
                    type="monotone"
                    dataKey="mixer_heat_kw_th"
                    name="Mixer useful heat (kW_th)"
                    stackId="th"
                    stroke="#D97706"
                    strokeWidth={1.1}
                    fill="#FDE68A"
                    fillOpacity={0.35}
                    isAnimationActive={false}
                  />
                  <Area
                    type="monotone"
                    dataKey="past_heat_kw_th"
                    name="Pasteurizer useful heat (kW_th)"
                    stackId="th"
                    stroke="#B45309"
                    strokeWidth={1.25}
                    fill="#F59E0B"
                    fillOpacity={0.22}
                    isAnimationActive={false}
                  />
                </>
              ) : (
                <>
                  <Area
                    type="monotone"
                    dataKey="gas_mixer_kw"
                    name="Gas to mixer (kW_LHV)"
                    stackId="g"
                    stroke="#D97706"
                    strokeWidth={1.1}
                    fill="#FDE68A"
                    fillOpacity={0.35}
                    isAnimationActive={false}
                  />
                  <Area
                    type="monotone"
                    dataKey="gas_past_kw"
                    name="Gas to pasteurizer (kW_LHV)"
                    stackId="g"
                    stroke="#B45309"
                    strokeWidth={1.25}
                    fill="#F59E0B"
                    fillOpacity={0.22}
                    isAnimationActive={false}
                  />
                  <Area
                    type="monotone"
                    dataKey="gas_unalloc_kw"
                    name="Unallocated gas (kW_LHV)"
                    stackId="g"
                    stroke="#CD3D4B"
                    strokeWidth={1}
                    fill="#F1C5C9"
                    fillOpacity={0.45}
                    isAnimationActive={false}
                  />
                </>
              )}
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Delivered SEC breakdown (displayed on dedicated Energy/Carbon views) */}
      {showSecBreakdown && (
        <div className="border-t border-hairline pt-5">
          <h4 className="text-[14px] font-semibold text-ink mb-3">
            Delivered specific energy consumption (SEC)
          </h4>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div className="rounded-lg border border-hairline p-4">
              <div className="text-[12px] text-inkSecondary">Total delivered SEC</div>
              <div className="mt-1 text-[22px] font-semibold text-ink tabular-nums">
                {kpis.zero_output_mode || kpis.sec_kwh_per_pack === null
                  ? "No intensity"
                  : `${kpis.sec_kwh_per_pack.toFixed(3)} kWh/pack`}
              </div>
              <div className="mt-1 text-[12px] text-inkMuted tabular-nums">
                {kpis.delivered_energy_kwh.toFixed(2)} kWh across {kpis.accepted_packs} packs
              </div>
            </div>
            <div className="rounded-lg border border-hairline p-4">
              <div className="text-[12px] text-inkSecondary">Electric component</div>
              <div className="mt-1 text-[22px] font-semibold text-ink tabular-nums">
                {kpis.sec_elec_kwh_per_pack === null
                  ? "—"
                  : `${kpis.sec_elec_kwh_per_pack.toFixed(3)} kWh/pack`}
              </div>
              <div className="mt-1 text-[12px] text-inkMuted tabular-nums">
                Grid total: {kpis.grid_kwh.toFixed(2)} kWh
              </div>
            </div>
            <div className="rounded-lg border border-hairline p-4">
              <div className="text-[12px] text-inkSecondary">Useful thermal component</div>
              <div className="mt-1 text-[22px] font-semibold text-ink tabular-nums">
                {kpis.sec_therm_kwh_per_pack === null
                  ? "—"
                  : `${kpis.sec_therm_kwh_per_pack.toFixed(3)} kWh/pack`}
              </div>
              <div className="mt-1 text-[12px] text-inkMuted tabular-nums">
                Heat total: {kpis.total_heat_kwh === null ? "—" : `${kpis.total_heat_kwh.toFixed(2)} kWh_th`}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
