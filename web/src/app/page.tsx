"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Sidebar, type NavSection } from "@/components/Sidebar";
import { TopBar } from "@/components/TopBar";
import { KpiStrip } from "@/components/KpiStrip";
import { EnergyCharts } from "@/components/EnergyCharts";
import { FactorySchematic } from "@/components/FactorySchematic";
import { EquipmentTable } from "@/components/EquipmentTable";
import { StageInspectorDrawer } from "@/components/StageInspectorDrawer";
import { InvestigationPanel } from "@/components/InvestigationPanel";
import { WhatIfPanel } from "@/components/WhatIfPanel";
import { BatchHistoryTable } from "@/components/BatchHistoryTable";
import { DemoComparisonModal } from "@/components/DemoComparisonModal";
import { ModelMetricsModal } from "@/components/ModelMetricsModal";
import { ImportCsvModal } from "@/components/ImportCsvModal";
import { FactorsModal } from "@/components/FactorsModal";
import { api } from "@/lib/api";
import type { SnapshotResponse } from "@/lib/types";

const PAGE_HEADINGS: Record<NavSection, { title: string; subtitle: string }> = {
  overview: {
    title: "Overview",
    subtitle: "Multi-vector energy, steam allocation, and process-level carbon accounting.",
  },
  production_lines: {
    title: "Production lines",
    subtitle: "Interactive engineering schematic and equipment performance for Dairy Line L1.",
  },
  energy: {
    title: "Energy analytics",
    subtitle: "Aggregate meter decomposition, useful thermal heat, boiler fuel split, and delivered SEC.",
  },
  carbon: {
    title: "Carbon emissions",
    subtitle: "Scope 1 fuel and Scope 2 grid accounting with zero double counting.",
  },
  anomalies: {
    title: "Anomalies",
    subtitle: "Deterministic timed idle rules and Isolation Forest batch anomaly detection.",
  },
  simulations: {
    title: "Simulations",
    subtitle: "Hypothetical recovery sandbox holding output and modeled boiler efficiency fixed.",
  },
  batch_history: {
    title: "Batch history",
    subtitle: "Persisted simulated, fixture, and imported runs stored in SQLite.",
  },
};

export default function DashboardPage() {
  const [activeNav, setActiveNav] = useState<NavSection>("overview");
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const [runId, setRunId] = useState<string | null>(null);
  const [snapshot, setSnapshot] = useState<SnapshotResponse | null>(null);
  const [inspectorStage, setInspectorStage] = useState<string | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [modal, setModal] = useState<"demo" | "metrics" | "import" | "factors" | null>(null);

  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const activeRunIdRef = useRef<string | null>(null);

  const stopPolling = useCallback(() => {
    if (pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, []);

  const fetchSnapshot = useCallback(async (id: string) => {
    try {
      const snap = await api.getSnapshot(id);
      if (activeRunIdRef.current !== id) return;
      setSnapshot(snap);
      setError(null);
    } catch (e: any) {
      if (activeRunIdRef.current === id) {
        setError(e?.message || "Failed to reach CarbonTrace backend.");
      }
    }
  }, []);

  useEffect(() => {
    let mounted = true;
    (async () => {
      try {
        const list = await api.listRuns();
        const preferred =
          list.runs.find((r) => r.run_id === "run-demo-steam-loss") ??
          list.runs.find((r) => r.scenario === "excess_pasteurizer_steam") ??
          list.runs[0];
        if (preferred && mounted) {
          activeRunIdRef.current = preferred.run_id;
          setRunId(preferred.run_id);
          const snap = await api.getSnapshot(preferred.run_id);
          if (mounted) setSnapshot(snap);
        } else if (mounted) {
          const created = await api.createRun({
            scenario: "excess_pasteurizer_steam",
            seed: 42,
            start_at_end: true,
          });
          activeRunIdRef.current = created.run_id;
          setRunId(created.run_id);
          setSnapshot(created.snapshot);
        }
      } catch (e: any) {
        if (mounted) setError(e?.message || "Cannot connect to API at http://127.0.0.1:8000");
      } finally {
        if (mounted) setLoading(false);
      }
    })();
    return () => {
      mounted = false;
      stopPolling();
    };
  }, [stopPolling]);

  useEffect(() => {
    stopPolling();
    if (!runId) return;
    pollRef.current = setInterval(() => {
      fetchSnapshot(runId);
    }, 1000);
    return stopPolling;
  }, [runId, fetchSnapshot, stopPolling]);

  const handleOpenInspector = (stage: string) => {
    setInspectorStage(stage);
    setDrawerOpen(true);
  };

  const handleScenarioChange = async (scenario: string, startReplay = false) => {
    stopPolling();
    setLoading(true);
    try {
      const seed = Math.floor(Math.random() * 900) + 10;
      const created = await api.createRun({
        scenario,
        seed,
        replay_speed: 20.0,
        auto_play: startReplay,
        start_at_end: !startReplay,
      });
      activeRunIdRef.current = created.run_id;
      setRunId(created.run_id);
      setSnapshot(created.snapshot);
      setError(null);
    } catch (e: any) {
      setError(e?.message || "Failed to start new run.");
    } finally {
      setLoading(false);
    }
  };

  const handleReset = async () => {
    const scenario = snapshot?.run.scenario ?? "excess_pasteurizer_steam";
    await handleScenarioChange(scenario, true);
  };

  const handleControl = async (
    action: "play" | "pause" | "step" | "seek" | "speed",
    stepSeconds?: number,
    cursorIdx?: number
  ) => {
    if (!runId) return;
    try {
      await api.controlRun(runId, { action, step_seconds: stepSeconds, cursor_idx: cursorIdx });
      await fetchSnapshot(runId);
    } catch (e: any) {
      setError(e?.message || "Control command failed.");
    }
  };

  const handleSelectRun = async (newRunId: string) => {
    stopPolling();
    activeRunIdRef.current = newRunId;
    setRunId(newRunId);
    await fetchSnapshot(newRunId);
    setActiveNav("overview");
  };

  const heading = PAGE_HEADINGS[activeNav];
  const mainPadClass = sidebarCollapsed ? "lg:pl-[64px]" : "lg:pl-[224px]";

  return (
    <div className="min-h-screen bg-canvas text-ink">
      <Sidebar
        activeNav={activeNav}
        collapsed={sidebarCollapsed}
        mobileOpen={mobileMenuOpen}
        lineId={snapshot?.run.line_id ?? "L1"}
        onSelectNav={setActiveNav}
        onOpenModal={setModal}
        onCloseMobile={() => setMobileMenuOpen(false)}
      />

      <div className={`transition-all duration-180 ${mainPadClass}`}>
        <TopBar
          activeNav={activeNav}
          run={snapshot?.run ?? null}
          dataLabel={snapshot?.data_label ?? "SIMULATED"}
          loading={loading}
          sidebarCollapsed={sidebarCollapsed}
          evidenceUrl={runId ? api.evidenceUrl(runId) : null}
          onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
          onScenarioChange={handleScenarioChange}
          onReset={handleReset}
          onOpenModal={setModal}
        />

        <main className="mx-auto max-w-[1440px] px-4 py-7 sm:px-8 space-y-8">
          {/* Page heading & batch metadata */}
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <h1 className="text-[26px] font-semibold tracking-tight text-ink leading-tight">
                {heading.title}
              </h1>
              <p className="mt-1 text-[14px] text-inkSecondary">{heading.subtitle}</p>
            </div>
            {snapshot && (
              <div className="text-[12px] text-inkSecondary tabular-nums">
                Batch <span className="font-medium text-ink">{snapshot.run.batch_id}</span> ·{" "}
                {snapshot.run.recipe} ·{" "}
                <span className="font-mono text-[11px]">{snapshot.run.run_id}</span>
              </div>
            )}
          </div>

          {error && (
            <div className="rounded-md border border-statusError/30 bg-statusErrorSoft px-4 py-3 text-[13px] text-statusError">
              {error} — ensure the FastAPI backend is running at{" "}
              <span className="font-mono">{api.baseUrl}</span>.
            </div>
          )}

          {!snapshot ? (
            <div className="flex h-[360px] items-center justify-center rounded-lg border border-hairline text-[14px] text-inkSecondary">
              {loading ? "Loading batch telemetry…" : "No active run loaded."}
            </div>
          ) : (
            <>
              {/* Overview */}
              {activeNav === "overview" && (
                <>
                  <KpiStrip snapshot={snapshot} />

                  {/* 70 / 30 Energy visualization + investigation summary */}
                  <div className="grid grid-cols-1 gap-8 xl:grid-cols-12">
                    <div className="xl:col-span-8">
                      <EnergyCharts snapshot={snapshot} onControl={handleControl} />
                    </div>
                    <div className="xl:col-span-4 xl:border-l xl:border-hairline xl:pl-8">
                      <InvestigationPanel
                        snapshot={snapshot}
                        onInspectStage={handleOpenInspector}
                        onOpenSimulations={() => setActiveNav("simulations")}
                      />
                    </div>
                  </div>

                  <div className="border-t border-hairline pt-8">
                    <FactorySchematic
                      snapshot={snapshot}
                      selectedStage={drawerOpen ? inspectorStage : null}
                      onSelectStage={handleOpenInspector}
                    />
                  </div>

                  <div className="pt-2">
                    <EquipmentTable
                      snapshot={snapshot}
                      selectedStage={drawerOpen ? inspectorStage : null}
                      onOpenInspector={handleOpenInspector}
                    />
                  </div>
                </>
              )}

              {/* Production lines */}
              {activeNav === "production_lines" && (
                <>
                  <KpiStrip snapshot={snapshot} />
                  <FactorySchematic
                    snapshot={snapshot}
                    selectedStage={drawerOpen ? inspectorStage : null}
                    onSelectStage={handleOpenInspector}
                  />
                  <EquipmentTable
                    snapshot={snapshot}
                    selectedStage={drawerOpen ? inspectorStage : null}
                    onOpenInspector={handleOpenInspector}
                  />
                </>
              )}

              {/* Energy analytics */}
              {activeNav === "energy" && (
                <>
                  <KpiStrip snapshot={snapshot} />
                  <EnergyCharts
                    snapshot={snapshot}
                    onControl={handleControl}
                    showSecBreakdown
                  />
                </>
              )}

              {/* Carbon emissions */}
              {activeNav === "carbon" && (
                <>
                  <KpiStrip snapshot={snapshot} />
                  <div className="flex flex-wrap items-center justify-between gap-4 border-b border-hairline pb-4">
                    <div className="grid grid-cols-2 gap-8 sm:grid-cols-3">
                      <div>
                        <div className="text-[12px] text-inkSecondary">Scope 1 (on-site gas)</div>
                        <div className="mt-1 text-[22px] font-semibold text-ink tabular-nums">
                          {snapshot.kpis.scope1_kg_co2e.toFixed(2)}{" "}
                          <span className="text-[12px] font-normal text-inkSecondary">kg CO₂e</span>
                        </div>
                      </div>
                      <div>
                        <div className="text-[12px] text-inkSecondary">Scope 2 (grid electricity)</div>
                        <div className="mt-1 text-[22px] font-semibold text-ink tabular-nums">
                          {snapshot.kpis.scope2_kg_co2e.toFixed(2)}{" "}
                          <span className="text-[12px] font-normal text-inkSecondary">kg CO₂e</span>
                        </div>
                      </div>
                      <div>
                        <div className="text-[12px] text-inkSecondary">Delivered SEC</div>
                        <div className="mt-1 text-[22px] font-semibold text-ink tabular-nums">
                          {snapshot.kpis.sec_kwh_per_pack === null
                            ? "No intensity"
                            : `${snapshot.kpis.sec_kwh_per_pack.toFixed(3)}`}
                          {snapshot.kpis.sec_kwh_per_pack !== null && (
                            <span className="text-[12px] font-normal text-inkSecondary"> kWh/pack</span>
                          )}
                        </div>
                      </div>
                    </div>
                    <button
                      onClick={() => setModal("demo")}
                      className="inline-flex h-[34px] items-center rounded-md border border-hairline bg-canvas px-3 text-[13px] font-medium text-ink hover:bg-sidebar"
                    >
                      Open Steam Reveal comparison
                    </button>
                  </div>
                  <EquipmentTable
                    snapshot={snapshot}
                    selectedStage={drawerOpen ? inspectorStage : null}
                    onOpenInspector={handleOpenInspector}
                  />
                </>
              )}

              {/* Anomalies */}
              {activeNav === "anomalies" && (
                <InvestigationPanel
                  snapshot={snapshot}
                  onInspectStage={handleOpenInspector}
                  onOpenSimulations={() => setActiveNav("simulations")}
                  expanded
                />
              )}

              {/* Simulations */}
              {activeNav === "simulations" && (
                <WhatIfPanel
                  snapshot={snapshot}
                  onWhatIfSaved={() => runId && fetchSnapshot(runId)}
                />
              )}

              {/* Batch history */}
              {activeNav === "batch_history" && (
                <BatchHistoryTable activeRunId={runId} onSelectRun={handleSelectRun} />
              )}

              <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-hairline pt-5 pb-6 text-[12px] text-inkMuted">
                <span>
                  CarbonTrace · All telemetry, emission factors, and tariffs are illustrative simulated data.
                </span>
                <span>
                  Advisory only · Config version{" "}
                  <span className="font-mono text-[11px]">{snapshot.factors.version_id}</span>
                </span>
              </footer>
            </>
          )}
        </main>
      </div>

      {/* Stage Inspector Slide-Over Drawer */}
      {snapshot && (
        <StageInspectorDrawer
          open={drawerOpen}
          snapshot={snapshot}
          selectedStage={inspectorStage}
          onClose={() => setDrawerOpen(false)}
        />
      )}

      {/* Consistent Stripe-inspired Dialogs */}
      <DemoComparisonModal open={modal === "demo"} onClose={() => setModal(null)} />
      <ModelMetricsModal open={modal === "metrics"} onClose={() => setModal(null)} />
      <ImportCsvModal
        open={modal === "import"}
        onClose={() => setModal(null)}
        onImported={handleSelectRun}
      />
      <FactorsModal
        open={modal === "factors"}
        onClose={() => setModal(null)}
        onUpdated={() => runId && fetchSnapshot(runId)}
      />
    </div>
  );
}
