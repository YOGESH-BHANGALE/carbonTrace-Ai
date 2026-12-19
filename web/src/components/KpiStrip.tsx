"use client";

import type { SnapshotResponse } from "@/lib/types";

interface KpiStripProps {
  snapshot: SnapshotResponse;
}

function DeltaText({
  delta,
  unit,
  digits = 2,
  warnThreshold = 0.05,
  errorThreshold = 0.5,
}: {
  delta: number | null | undefined;
  unit: string;
  digits?: number;
  warnThreshold?: number;
  errorThreshold?: number;
}) {
  if (delta === null || delta === undefined) {
    return <span className="text-[12px] text-inkMuted tabular-nums">No baseline delta</span>;
  }
  const abs = Math.abs(delta);
  const sign = delta > 0 ? "+" : "";
  let cls = "text-inkSecondary";
  if (delta > errorThreshold) cls = "text-statusError";
  else if (delta > warnThreshold) cls = "text-statusWarning";
  else if (delta < -warnThreshold) cls = "text-statusSuccess";

  const label = abs < Math.pow(10, -digits) * 0.5 ? "0" : `${sign}${delta.toFixed(digits)}`;
  return (
    <span className={`text-[12px] tabular-nums ${cls}`}>
      {label} {unit} vs ref
    </span>
  );
}

export function KpiStrip({ snapshot }: KpiStripProps) {
  const { kpis, deltas_vs_baseline: d, baseline } = snapshot;
  const zeroOut = kpis.zero_output_mode;

  const metrics = [
    {
      label: "Total carbon",
      value: kpis.total_kg_co2e.toFixed(2),
      unit: "kg CO₂e",
      sub: (
        <DeltaText
          delta={d?.co2e_kg}
          unit="kg"
          digits={2}
          warnThreshold={0.2}
          errorThreshold={1.0}
        />
      ),
    },
    {
      label: "Carbon intensity",
      value: zeroOut || kpis.co2e_g_per_pack === null ? "No intensity" : kpis.co2e_g_per_pack.toFixed(1),
      unit: zeroOut ? "0 packs" : "g/pack",
      isTextValue: zeroOut || kpis.co2e_g_per_pack === null,
      sub: zeroOut ? (
        <span className="text-[12px] text-statusWarning tabular-nums">
          Absolute waste {kpis.total_kg_co2e.toFixed(2)} kg
        </span>
      ) : (
        <DeltaText
          delta={d?.co2e_g_per_pack}
          unit="g/pk"
          digits={1}
          warnThreshold={2.0}
          errorThreshold={10.0}
        />
      ),
    },
    {
      label: "Energy cost",
      value: `₹${kpis.total_cost_inr.toFixed(2)}`,
      unit: "/batch",
      sub: (
        <DeltaText
          delta={d?.cost_inr}
          unit="INR"
          digits={2}
          warnThreshold={5.0}
          errorThreshold={20.0}
        />
      ),
    },
    {
      label: "Accepted packs",
      value: kpis.accepted_packs.toString(),
      unit: "packs",
      sub: (
        <span className="text-[12px] text-inkSecondary tabular-nums">
          {baseline.status === "available" ? `Ref pool n=${baseline.matched_count}` : "Baseline pending"}
        </span>
      ),
    },
    {
      label: "Grid electricity",
      value: kpis.grid_kwh.toFixed(2),
      unit: "kWh",
      sub: (
        <DeltaText
          delta={d?.grid_kwh}
          unit="kWh"
          digits={2}
          warnThreshold={0.1}
          errorThreshold={0.4}
        />
      ),
    },
    {
      label: "Useful heat",
      value: kpis.total_heat_kwh === null ? "—" : kpis.total_heat_kwh.toFixed(2),
      unit: "kWh_th",
      sub: (
        <DeltaText
          delta={d?.heat_kwh}
          unit="kWh_th"
          digits={2}
          warnThreshold={0.8}
          errorThreshold={3.0}
        />
      ),
    },
  ];

  return (
    <section
      aria-label="Batch metric summary"
      className="border-y border-hairline bg-canvas py-5"
    >
      <div className="grid grid-cols-2 gap-y-5 sm:grid-cols-3 xl:grid-cols-6 xl:divide-x xl:divide-hairline">
        {metrics.map((m, i) => (
          <div
            key={m.label}
            className={`flex flex-col justify-between ${
              i === 0 ? "xl:pr-5" : "xl:px-5"
            } pr-4`}
          >
            <span className="text-[12px] font-medium text-inkSecondary">{m.label}</span>
            <div className="mt-1.5 flex items-baseline gap-1.5">
              <span
                className={`font-semibold tracking-tight text-ink tabular-nums leading-none ${
                  m.isTextValue ? "text-[18px]" : "text-[26px]"
                }`}
              >
                {m.value}
              </span>
              <span className="text-[12px] font-normal text-inkSecondary whitespace-nowrap">
                {m.unit}
              </span>
            </div>
            <div className="mt-1.5">{m.sub}</div>
          </div>
        ))}
      </div>
    </section>
  );
}
