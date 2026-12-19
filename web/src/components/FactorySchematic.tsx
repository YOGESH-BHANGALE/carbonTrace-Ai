"use client";

import type { MachineState, SnapshotResponse } from "@/lib/types";

interface FactorySchematicProps {
  snapshot: SnapshotResponse;
  selectedStage: string | null;
  onSelectStage: (stage: string) => void;
}

const STATE_DOT: Record<MachineState, { color: string; label: string }> = {
  off: { color: "#A3ACB9", label: "Off" },
  idle: { color: "#B45309", label: "Idle" },
  productive: { color: "#087F5B", label: "Productive" },
  suspected_degraded: { color: "#CD3D4B", label: "Degraded" },
  uncertain: { color: "#635BFF", label: "Uncertain" },
};

/* Crisp original monochrome engineering SVG icons */
function MeterIcon() {
  return (
    <svg width="28" height="28" viewBox="0 0 28 28" fill="none" aria-hidden="true">
      <rect x="4" y="4" width="20" height="20" rx="3" stroke="#1A1F36" strokeWidth="1.4" />
      <path d="M8.5 14A5.5 5.5 0 0 1 19.5 14" stroke="#1A1F36" strokeWidth="1.3" />
      <line x1="14" y1="14" x2="17.5" y2="10.5" stroke="#635BFF" strokeWidth="1.5" strokeLinecap="round" />
      <line x1="8" y1="19" x2="20" y2="19" stroke="#8792A2" strokeWidth="1.2" />
    </svg>
  );
}

function BoilerIcon() {
  return (
    <svg width="28" height="28" viewBox="0 0 28 28" fill="none" aria-hidden="true">
      <rect x="5" y="7" width="18" height="15" rx="4" stroke="#1A1F36" strokeWidth="1.4" />
      <path d="M10 7V4H13V7" stroke="#1A1F36" strokeWidth="1.3" />
      <path d="M14 18.5C15.8 18.5 16.5 17 16.5 15.8C16.5 14.3 15 13.3 14 11.8C13 13.3 11.5 14.3 11.5 15.8C11.5 17 12.2 18.5 14 18.5Z" stroke="#B45309" strokeWidth="1.3" />
      <line x1="8" y1="22" x2="8" y2="24.5" stroke="#1A1F36" strokeWidth="1.3" />
      <line x1="20" y1="22" x2="20" y2="24.5" stroke="#1A1F36" strokeWidth="1.3" />
    </svg>
  );
}

function MixerIcon() {
  return (
    <svg width="32" height="32" viewBox="0 0 32 32" fill="none" aria-hidden="true">
      <path d="M7 9H25V20C25 23.3 21 25 16 25C11 25 7 23.3 7 20V9Z" stroke="#1A1F36" strokeWidth="1.4" />
      <line x1="16" y1="4" x2="16" y2="21" stroke="#1A1F36" strokeWidth="1.4" />
      <line x1="11.5" y1="18.5" x2="20.5" y2="18.5" stroke="#1A1F36" strokeWidth="1.4" strokeLinecap="round" />
      <rect x="13" y="4" width="6" height="3" rx="1" stroke="#1A1F36" strokeWidth="1.2" />
    </svg>
  );
}

function PasteurizerIcon() {
  return (
    <svg width="32" height="32" viewBox="0 0 32 32" fill="none" aria-hidden="true">
      <rect x="6" y="7" width="20" height="18" rx="2" stroke="#1A1F36" strokeWidth="1.4" />
      <line x1="10.5" y1="7" x2="10.5" y2="25" stroke="#8792A2" strokeWidth="1.1" />
      <line x1="14" y1="7" x2="14" y2="25" stroke="#8792A2" strokeWidth="1.1" />
      <line x1="17.5" y1="7" x2="17.5" y2="25" stroke="#8792A2" strokeWidth="1.1" />
      <line x1="21" y1="7" x2="21" y2="25" stroke="#8792A2" strokeWidth="1.1" />
      <path d="M4 12H8M24 20H28" stroke="#B45309" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}

function FillerIcon() {
  return (
    <svg width="32" height="32" viewBox="0 0 32 32" fill="none" aria-hidden="true">
      <rect x="8" y="5" width="16" height="7" rx="1.5" stroke="#1A1F36" strokeWidth="1.4" />
      <path d="M13 12L14 16H18L19 12" stroke="#1A1F36" strokeWidth="1.3" />
      <rect x="11.5" y="18.5" width="9" height="7.5" rx="1" stroke="#1A1F36" strokeWidth="1.3" />
      <line x1="5" y1="26" x2="27" y2="26" stroke="#8792A2" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}

function BackgroundIcon() {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <rect x="3" y="5" width="18" height="14" rx="2" stroke="#697386" strokeWidth="1.3" />
      <path d="M6.5 14H10L11.5 10L13.5 15L15 12H17.5" stroke="#697386" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function FactorySchematic({ snapshot, selectedStage, onSelectStage }: FactorySchematicProps) {
  const { live_equipment: eq, kpis, stage_rankings } = snapshot;

  const isElevated = (stage: string) =>
    stage_rankings.some((r) => r.stage === stage && r.status === "elevated");

  const machines = [
    {
      stage: "mixing",
      name: "High-shear mixer",
      note: "Electric + steam jacket",
      state: eq.mixer.state,
      kw: eq.mixer.kw,
      heat: kpis.mixer_heat_kwh,
      gas: kpis.gas_mixer_kwh,
      hasSteam: true,
      icon: <MixerIcon />,
    },
    {
      stage: "pasteurization",
      name: "Pasteurizer & HX",
      note: "Feed pump + steam branch",
      state: eq.pasteurizer_pump.state,
      kw: eq.pasteurizer_pump.kw,
      heat: kpis.pasteurizer_heat_kwh,
      gas: kpis.gas_pasteurizer_kwh,
      hasSteam: true,
      icon: <PasteurizerIcon />,
    },
    {
      stage: "packaging",
      name: "Rotary carton filler",
      note: `Electric only · ${eq.filler.cycles_detected} cycles`,
      state: eq.filler.state,
      kw: eq.filler.kw,
      heat: null as number | null,
      gas: 0,
      hasSteam: false,
      icon: <FillerIcon />,
    },
  ];

  return (
    <section aria-label="Production line schematic">
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <h2 className="text-[16px] font-semibold text-ink">
            Production line schematic
          </h2>
          <p className="mt-0.5 text-[12px] text-inkSecondary">
            Dairy Line L1 multi-vector routing. Select any equipment node to inspect calculations.
          </p>
        </div>
        <div className="flex items-center gap-4 text-[12px] text-inkSecondary">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-[2px] w-4 bg-accent" /> Electrical
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-[2px] w-4 bg-statusWarning" /> Steam / gas
          </span>
        </div>
      </div>

      <div className="rounded-lg border border-hairline bg-canvas p-5 sm:p-6">
        {/* Supply row: Main Grid Meter, Background Load, Shared Gas Boiler */}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <button
            onClick={() => onSelectStage("residual_unassigned")}
            className={`flex items-center gap-3 rounded-md border px-3.5 py-2.5 text-left transition-colors ${
              selectedStage === "residual_unassigned"
                ? "border-accent bg-accentSoft/60"
                : "border-hairline hover:bg-sidebar"
            }`}
          >
            <MeterIcon />
            <div className="min-w-0 flex-1">
              <div className="text-[13px] font-medium text-ink">Main grid meter</div>
              <div className="text-[12px] text-inkSecondary tabular-nums">
                {eq.main_kw.toFixed(2)} kW · residual {eq.residual_kw.toFixed(2)} kW
              </div>
            </div>
          </button>

          <button
            onClick={() => onSelectStage("facility_background")}
            className={`flex items-center gap-3 rounded-md border px-3.5 py-2.5 text-left transition-colors ${
              selectedStage === "facility_background"
                ? "border-accent bg-accentSoft/60"
                : "border-hairline hover:bg-sidebar"
            }`}
          >
            <BackgroundIcon />
            <div className="min-w-0 flex-1">
              <div className="text-[13px] font-medium text-ink">Background load</div>
              <div className="text-[12px] text-inkSecondary tabular-nums">
                {eq.background_kw.toFixed(2)} kW constant ({kpis.background_kwh.toFixed(2)} kWh)
              </div>
            </div>
          </button>

          <div className="flex items-center gap-3 rounded-md border border-hairline px-3.5 py-2.5">
            <BoilerIcon />
            <div className="min-w-0 flex-1">
              <div className="text-[13px] font-medium text-ink">Shared gas boiler</div>
              <div className="text-[12px] text-inkSecondary tabular-nums">
                {kpis.gas_kwh_lhv === null ? "—" : `${kpis.gas_kwh_lhv.toFixed(2)} kWh LHV`} ·{" "}
                {kpis.total_heat_kwh === null ? "—" : `${kpis.total_heat_kwh.toFixed(2)} kWh_th`}
              </div>
            </div>
          </div>
        </div>

        {/* Clean thin SVG engineering bus lines */}
        <svg
          viewBox="0 0 900 44"
          className="my-1 hidden h-11 w-full sm:block"
          aria-hidden="true"
        >
          {/* Electrical bus from main meter (x=150) across all three machines */}
          <line x1="150" y1="0" x2="150" y2="14" stroke="#635BFF" strokeWidth="1.25" />
          <line x1="150" y1="14" x2="750" y2="14" stroke="#635BFF" strokeWidth="1.25" />
          {/* Drops to Mixer, Pasteurizer, Filler */}
          <line x1="150" y1="14" x2="150" y2="44" stroke="#635BFF" strokeWidth="1.25" />
          <line x1="450" y1="14" x2="450" y2="44" stroke="#635BFF" strokeWidth="1.25" />
          <line x1="750" y1="14" x2="750" y2="44" stroke="#635BFF" strokeWidth="1.25" />
          <circle cx="150" cy="14" r="2.5" fill="#635BFF" />
          <circle cx="450" cy="14" r="2.5" fill="#635BFF" />

          {/* Thermal steam header from shared boiler (x=750) ONLY to Mixer & Pasteurizer (Filler stays electric-only!) */}
          <line x1="750" y1="0" x2="750" y2="28" stroke="#B45309" strokeWidth="1.25" strokeDasharray="4 3" />
          <line x1="172" y1="28" x2="750" y2="28" stroke="#B45309" strokeWidth="1.25" />
          <line x1="172" y1="28" x2="172" y2="44" stroke="#B45309" strokeWidth="1.25" />
          <line x1="472" y1="28" x2="472" y2="44" stroke="#B45309" strokeWidth="1.25" />
          <circle cx="472" cy="28" r="2.5" fill="#B45309" />
          <circle cx="172" cy="28" r="2.5" fill="#B45309" />
        </svg>

        {/* Machine process nodes */}
        <div className="mt-3 grid grid-cols-1 gap-3 sm:mt-0 sm:grid-cols-3">
          {machines.map((m) => {
            const st = STATE_DOT[m.state] ?? STATE_DOT.off;
            const active = selectedStage === m.stage;
            const elevated = isElevated(m.stage);
            return (
              <button
                key={m.stage}
                onClick={() => onSelectStage(m.stage)}
                className={`group rounded-md border px-4 py-3.5 text-left transition-colors ${
                  active
                    ? "border-accent bg-accentSoft/40"
                    : elevated
                    ? "border-statusWarning/50 bg-statusWarningSoft/30 hover:border-statusWarning"
                    : "border-hairline hover:border-[#C5CED9] hover:bg-sidebar/70"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    {m.icon}
                    <div>
                      <div className="text-[14px] font-medium text-ink">{m.name}</div>
                      <div className="text-[11px] text-inkSecondary">{m.note}</div>
                    </div>
                  </div>
                </div>

                <div className="mt-3 flex items-center justify-between border-t border-hairline pt-2.5 text-[12px]">
                  <span className="inline-flex items-center gap-1.5 text-inkSecondary">
                    <span
                      className="h-1.5 w-1.5 rounded-full"
                      style={{ backgroundColor: st.color }}
                    />
                    {st.label}
                  </span>
                  <span className="font-medium text-ink tabular-nums">
                    {m.kw.toFixed(2)} kW
                    {m.hasSteam && m.heat !== null ? ` · ${m.heat.toFixed(1)} kWh_th` : ""}
                  </span>
                </div>
              </button>
            );
          })}
        </div>
      </div>
    </section>
  );
}
