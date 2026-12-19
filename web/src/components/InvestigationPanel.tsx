"use client";

import { AlertTriangle, CheckCircle2, ChevronRight, Info } from "lucide-react";
import type { SnapshotResponse } from "@/lib/types";

interface InvestigationPanelProps {
  snapshot: SnapshotResponse;
  onInspectStage: (stage: string) => void;
  onOpenSimulations?: () => void;
  expanded?: boolean;
}

export function InvestigationPanel({
  snapshot,
  onInspectStage,
  onOpenSimulations,
  expanded = false,
}: InvestigationPanelProps) {
  const { alerts, stage_rankings, ml_anomaly, run, kpis, live_equipment: eq } = snapshot;

  return (
    <div className={expanded ? "grid grid-cols-1 gap-8 lg:grid-cols-12" : "space-y-6"}>
      {/* Insights & Anomalies */}
      <div className={expanded ? "lg:col-span-7" : ""}>
        <div className="mb-3 flex items-baseline justify-between gap-2">
          <h3 className="text-[15px] font-semibold text-ink">
            Investigation and anomalies
          </h3>
          {ml_anomaly && (
            <span
              className={`text-[12px] font-medium tabular-nums ${
                ml_anomaly.is_anomaly ? "text-statusError" : "text-statusSuccess"
              }`}
            >
              IF score {ml_anomaly.anomaly_score.toFixed(3)}
            </span>
          )}
        </div>

        {alerts.length === 0 ? (
          <div className="flex items-start gap-2.5 rounded-md border border-hairline bg-sidebar/50 px-3.5 py-3 text-[13px] text-inkSecondary">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-statusSuccess" />
            <div>
              No active idle rule alerts or batch anomalies detected for this run.
            </div>
          </div>
        ) : (
          <div className="divide-y divide-hairline border-y border-hairline">
            {alerts.map((al, i) => {
              const isML = al.alert_type === "ML";
              return (
                <div key={`${al.code}-${i}`} className="py-3.5">
                  <div className="flex items-center justify-between gap-2">
                    <span
                      className={`inline-flex items-center gap-1.5 text-[11px] font-medium ${
                        isML ? "text-accent" : "text-statusWarning"
                      }`}
                    >
                      {isML ? (
                        <Info className="h-3.5 w-3.5" />
                      ) : (
                        <AlertTriangle className="h-3.5 w-3.5" />
                      )}
                      {isML ? "Isolation Forest (ML)" : "Deterministic rule (not ML)"}
                    </span>
                    {!isML && al.metrics?.avoidable_inr_per_hr !== undefined && (
                      <span className="text-[12px] font-medium text-statusWarning tabular-nums">
                        ₹{Number(al.metrics.avoidable_inr_per_hr).toFixed(0)}/hr avoidable
                      </span>
                    )}
                  </div>
                  <div className="mt-1 text-[13px] font-semibold text-ink">{al.title}</div>
                  <p className="mt-1 text-[12px] leading-relaxed text-inkSecondary">
                    {al.message}
                  </p>
                  <p className="mt-1.5 text-[12px] text-ink">
                    <span className="font-medium">Recommended check:</span>{" "}
                    <span className="text-inkSecondary">{al.recommendation}</span>
                  </p>
                  {isML && (
                    <p className="mt-1 text-[11px] text-inkMuted">
                      Statistical anomaly flags measured deviations for operator inspection; it does not prove a specific root cause.
                    </p>
                  )}
                  {al.stage && (
                    <button
                      onClick={() => onInspectStage(al.stage!)}
                      className="mt-2 inline-flex items-center gap-0.5 text-[12px] font-medium text-accent hover:underline"
                    >
                      Inspect {al.stage}
                      <ChevronRight className="h-3 w-3" />
                    </button>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Stage loss ranking + data quality summary */}
      <div className={expanded ? "space-y-6 lg:col-span-5" : "space-y-6"}>
        <div>
          <div className="mb-2.5 flex items-baseline justify-between">
            <h3 className="text-[15px] font-semibold text-ink">Loss ranking</h3>
            <span className="text-[12px] text-inkSecondary">vs Golden Batch</span>
          </div>

          {stage_rankings.length === 0 ? (
            <p className="text-[12px] text-inkMuted">
              Baseline unavailable until at least 10 healthy completed batches match this line, recipe, and output.
            </p>
          ) : (
            <div className="divide-y divide-hairline border-y border-hairline">
              {stage_rankings.map((r) => (
                <button
                  key={r.stage}
                  onClick={() => onInspectStage(r.stage)}
                  className="flex w-full items-center justify-between py-2.5 text-left transition-colors hover:bg-sidebar px-1 -mx-1 rounded"
                >
                  <div className="min-w-0 pr-3">
                    <div className="truncate text-[13px] font-medium text-ink">
                      {r.display_name}
                    </div>
                    <div className="text-[11px] text-inkSecondary tabular-nums">
                      Δ heat {r.excess_heat_kwh >= 0 ? "+" : ""}
                      {r.excess_heat_kwh.toFixed(2)} kWh · Δ cost {r.excess_cost_inr >= 0 ? "+" : ""}
                      ₹{r.excess_cost_inr.toFixed(1)}
                    </div>
                  </div>
                  <span
                    className={`shrink-0 text-[13px] font-medium tabular-nums ${
                      r.excess_kg_co2e > 0.5
                        ? "text-statusError"
                        : r.excess_kg_co2e > 0.15
                        ? "text-statusWarning"
                        : "text-inkSecondary"
                    }`}
                  >
                    {r.excess_kg_co2e > 0 ? "+" : ""}
                    {r.excess_kg_co2e.toFixed(2)} kg
                  </span>
                </button>
              ))}
            </div>
          )}

          {onOpenSimulations && stage_rankings.some((r) => r.excess_kg_co2e > 0.15) && (
            <button
              onClick={onOpenSimulations}
              className="mt-3 inline-flex h-[32px] items-center rounded-md border border-hairline bg-canvas px-3 text-[12px] font-medium text-ink hover:bg-sidebar"
            >
              Simulate recovery savings
            </button>
          )}
        </div>

        {/* Accessible data quality summary */}
        <div className="border-t border-hairline pt-4">
          <h4 className="mb-2 text-[13px] font-semibold text-ink">Data quality</h4>
          <dl className="space-y-1.5 text-[12px]">
            <div className="flex justify-between">
              <dt className="text-inkSecondary">Coverage status</dt>
              <dd className="font-medium text-ink capitalize">{run.coverage_status.replace(/_/g, " ")}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-inkSecondary">Reconciliation error</dt>
              <dd className="font-mono text-[11px] text-ink tabular-nums">
                {kpis.reconciliation_error_kwh.toExponential(1)} kWh
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-inkSecondary">Capped conflicts</dt>
              <dd className="text-ink tabular-nums">{kpis.over_allocated_conflict_count}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-inkSecondary">Uncertain NILM windows</dt>
              <dd className="text-ink tabular-nums">{eq.uncertain_pct.toFixed(1)}%</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-inkSecondary">Timestamp gaps</dt>
              <dd className="text-ink tabular-nums">{run.gap_count}</dd>
            </div>
          </dl>
        </div>
      </div>
    </div>
  );
}
