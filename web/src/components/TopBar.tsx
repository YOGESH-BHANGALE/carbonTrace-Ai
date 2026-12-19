"use client";

import { useEffect, useRef, useState } from "react";
import {
  ChevronDown,
  Download,
  Menu,
  MoreHorizontal,
  PanelLeft,
  RotateCcw,
  SlidersHorizontal,
  Upload,
  Cpu,
  BarChart3,
} from "lucide-react";
import type { RunSummary } from "@/lib/types";
import type { NavSection } from "./Sidebar";

interface TopBarProps {
  activeNav: NavSection;
  run: RunSummary | null;
  dataLabel: string;
  loading: boolean;
  sidebarCollapsed: boolean;
  evidenceUrl: string | null;
  onToggleCollapse: () => void;
  onOpenMobileMenu: () => void;
  onScenarioChange: (scenario: string, startReplay?: boolean) => void;
  onReset: () => void;
  onOpenModal: (modal: "demo" | "metrics" | "import" | "factors") => void;
}

const SECTION_TITLES: Record<NavSection, string> = {
  overview: "Overview",
  production_lines: "Production lines",
  energy: "Energy analytics",
  carbon: "Carbon emissions",
  anomalies: "Anomalies",
  simulations: "Simulations",
  batch_history: "Batch history",
};

const SCENARIOS = [
  { id: "normal", label: "Normal batch" },
  { id: "excess_pasteurizer_steam", label: "Excess steam" },
  { id: "filler_idle", label: "Filler idle" },
  { id: "fixture_reference", label: "Fixture: Reference" },
  { id: "fixture_steam_loss", label: "Fixture: Steam loss" },
];

export function TopBar({
  activeNav,
  run,
  dataLabel,
  loading,
  sidebarCollapsed,
  evidenceUrl,
  onToggleCollapse,
  onOpenMobileMenu,
  onScenarioChange,
  onReset,
  onOpenModal,
}: TopBarProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function handleClick(e: MouseEvent) {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClick);
    return () => document.removeEventListener("mousedown", handleClick);
  }, []);

  const currentScenario = run?.scenario ?? "excess_pasteurizer_steam";

  return (
    <header className="sticky top-0 z-20 flex h-[60px] items-center justify-between border-b border-hairline bg-canvas px-4 sm:px-8">
      {/* Left: Toggle + Breadcrumb + Status */}
      <div className="flex items-center gap-3 min-w-0">
        <button
          onClick={onOpenMobileMenu}
          aria-label="Open navigation"
          className="inline-flex h-8 w-8 items-center justify-center rounded-md text-inkSecondary hover:bg-sidebar hover:text-ink lg:hidden"
        >
          <Menu className="h-[18px] w-[18px]" strokeWidth={1.75} />
        </button>

        <button
          onClick={onToggleCollapse}
          aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          className="hidden h-8 w-8 items-center justify-center rounded-md text-inkSecondary transition-colors hover:bg-sidebar hover:text-ink lg:inline-flex"
        >
          <PanelLeft className="h-[17px] w-[17px]" strokeWidth={1.75} />
        </button>

        <div className="flex items-center gap-2 text-[13px] min-w-0">
          <span className="hidden text-inkSecondary sm:inline">Workspace</span>
          <span className="hidden text-inkMuted sm:inline">/</span>
          <span className="truncate font-medium text-ink">{SECTION_TITLES[activeNav]}</span>
        </div>

        <div className="hidden items-center gap-2 border-l border-hairline pl-3 md:flex">
          <span className="rounded bg-sidebar px-1.5 py-0.5 text-[11px] font-medium text-inkSecondary border border-hairline">
            {dataLabel}
          </span>
          <span className="text-[12px] text-inkMuted whitespace-nowrap">Advisory only</span>
        </div>
      </div>

      {/* Right: Scenario selector, Reset, Export, Overflow */}
      <div className="flex items-center gap-2 shrink-0">
        <div className="relative">
          <select
            value={SCENARIOS.some((s) => s.id === currentScenario) ? currentScenario : "custom"}
            onChange={(e) => {
              const val = e.target.value;
              if (val !== "custom") {
                onScenarioChange(val, val === "filler_idle");
              }
            }}
            disabled={loading}
            aria-label="Select scenario"
            className="h-[34px] appearance-none rounded-md border border-hairline bg-canvas pl-3 pr-8 text-[13px] font-medium text-ink transition-colors hover:border-[#C5CED9] focus:border-accent focus:outline-none disabled:opacity-50"
          >
            {SCENARIOS.map((s) => (
              <option key={s.id} value={s.id}>
                {s.label}
              </option>
            ))}
            {!SCENARIOS.some((s) => s.id === currentScenario) && (
              <option value="custom">CSV import</option>
            )}
          </select>
          <ChevronDown className="pointer-events-none absolute right-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-inkSecondary" />
        </div>

        <button
          onClick={onReset}
          disabled={loading}
          title="Start a fresh run ID and stop polling the previous run"
          className="inline-flex h-[34px] items-center gap-1.5 rounded-md border border-hairline bg-canvas px-3 text-[13px] font-medium text-ink transition-colors hover:bg-sidebar disabled:opacity-50"
        >
          <RotateCcw className="h-3.5 w-3.5 text-inkSecondary" strokeWidth={1.75} />
          <span className="hidden sm:inline">Reset</span>
        </button>

        {evidenceUrl && (
          <a
            href={evidenceUrl}
            download
            className="inline-flex h-[34px] items-center gap-1.5 rounded-md bg-accent px-3 text-[13px] font-medium text-white transition-colors hover:bg-accentHover"
          >
            <Download className="h-3.5 w-3.5" strokeWidth={1.85} />
            <span className="hidden sm:inline">Export</span>
          </a>
        )}

        {/* Overflow menu for secondary utilities */}
        <div className="relative" ref={menuRef}>
          <button
            onClick={() => setMenuOpen((o) => !o)}
            aria-label="More actions"
            className="inline-flex h-[34px] w-[34px] items-center justify-center rounded-md border border-hairline bg-canvas text-inkSecondary transition-colors hover:bg-sidebar hover:text-ink"
          >
            <MoreHorizontal className="h-4 w-4" strokeWidth={1.75} />
          </button>

          {menuOpen && (
            <div className="absolute right-0 top-[40px] z-40 w-[210px] rounded-lg border border-hairline bg-canvas py-1.5 shadow-md">
              <button
                onClick={() => {
                  setMenuOpen(false);
                  onOpenModal("demo");
                }}
                className="flex w-full items-center gap-2.5 px-3 py-2 text-left text-[13px] text-ink hover:bg-sidebar"
              >
                <BarChart3 className="h-4 w-4 text-inkSecondary" strokeWidth={1.75} />
                Steam Reveal fixture
              </button>
              <button
                onClick={() => {
                  setMenuOpen(false);
                  onOpenModal("metrics");
                }}
                className="flex w-full items-center gap-2.5 px-3 py-2 text-left text-[13px] text-ink hover:bg-sidebar"
              >
                <Cpu className="h-4 w-4 text-inkSecondary" strokeWidth={1.75} />
                Model performance
              </button>
              <button
                onClick={() => {
                  setMenuOpen(false);
                  onOpenModal("import");
                }}
                className="flex w-full items-center gap-2.5 px-3 py-2 text-left text-[13px] text-ink hover:bg-sidebar"
              >
                <Upload className="h-4 w-4 text-inkSecondary" strokeWidth={1.75} />
                Import CSV
              </button>
              <button
                onClick={() => {
                  setMenuOpen(false);
                  onOpenModal("factors");
                }}
                className="flex w-full items-center gap-2.5 px-3 py-2 text-left text-[13px] text-ink hover:bg-sidebar"
              >
                <SlidersHorizontal className="h-4 w-4 text-inkSecondary" strokeWidth={1.75} />
                Emission factors
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
