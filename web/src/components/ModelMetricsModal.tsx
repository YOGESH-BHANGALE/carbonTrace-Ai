"use client";

import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { api } from "@/lib/api";

interface ModelMetricsModalProps {
  open: boolean;
  onClose: () => void;
}

export function ModelMetricsModal({ open, onClose }: ModelMetricsModalProps) {
  const [data, setData] = useState<Record<string, any> | null>(null);

  useEffect(() => {
    if (!open) return;
    api.getModelMetrics().then(setData).catch(() => {});
  }, [open]);

  if (!open) return null;

  const nilm = data?.nilm_random_forest?.metrics;
  const iso = data?.isolation_forest?.metrics;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/25 p-4">
      <div className="w-full max-w-2xl max-h-[90vh] overflow-y-auto rounded-lg border border-hairline bg-canvas shadow-xl">
        <div className="flex items-start justify-between border-b border-hairline px-6 py-4">
          <div>
            <h2 className="text-[16px] font-semibold text-ink">Model performance</h2>
            <p className="mt-0.5 text-[13px] text-inkSecondary">
              Held-out whole-batch evaluation with zero timestamp or label leakage.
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

        <div className="px-6 py-5 space-y-6">
          {!nilm ? (
            <div className="py-10 text-center text-[13px] text-inkSecondary">Loading metrics…</div>
          ) : (
            <>
              <div className="rounded-md border border-hairline bg-sidebar px-4 py-2.5 text-[13px] text-inkSecondary">
                Train/test batch overlap:{" "}
                <span className="font-semibold text-statusSuccess tabular-nums">
                  {nilm.train_test_batch_overlap}
                </span>{" "}
                · {nilm.n_train_batches} train batches / {nilm.n_test_batches} unseen test batches (
                {nilm.total_test_intervals} intervals)
              </div>

              <div>
                <h3 className="mb-2.5 text-[14px] font-semibold text-ink">
                  NILM Random Forest (aggregate main_kw features only)
                </h3>
                <div className="border-y border-hairline">
                  <table className="w-full text-left text-[13px]">
                    <thead>
                      <tr className="border-b border-hairline text-[12px] font-medium text-inkSecondary">
                        <th className="py-2.5 pr-4">Machine</th>
                        <th className="py-2.5 px-3 text-right">Macro F1</th>
                        <th className="py-2.5 px-3 text-right">Resolved F1</th>
                        <th className="py-2.5 pl-3 text-right">Allocated kWh MAE</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-hairline tabular-nums">
                      {Object.entries(nilm.macro_f1_per_machine as Record<string, number>).map(
                        ([m, f1]) => (
                          <tr key={m}>
                            <td className="py-2.5 pr-4 capitalize text-ink">
                              {m.replace(/_/g, " ")}
                            </td>
                            <td className="py-2.5 px-3 text-right font-medium text-ink">
                              {f1.toFixed(4)}
                            </td>
                            <td className="py-2.5 px-3 text-right text-inkSecondary">
                              {nilm.macro_f1_resolved_only[m].toFixed(4)}
                            </td>
                            <td className="py-2.5 pl-3 text-right text-inkSecondary">
                              {nilm.allocated_kwh_mae_per_machine[m].toFixed(4)} kWh
                            </td>
                          </tr>
                        )
                      )}
                    </tbody>
                  </table>
                </div>

                <div className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-[12px] text-inkSecondary tabular-nums">
                  <span>Filler cycle count MAE: <strong className="text-ink">{nilm.filler_cycle_count_mae}</strong></span>
                  <span>Uncertain coverage: <strong className="text-ink">{nilm.uncertain_coverage_pct}%</strong></span>
                </div>
                <p className="mt-2 text-[12px] text-inkMuted">
                  Excluded from inference: {(nilm.forbidden_inputs_excluded as string[]).join(", ")}.
                </p>
              </div>

              {iso && (
                <div className="border-t border-hairline pt-5">
                  <h3 className="mb-3 text-[14px] font-semibold text-ink">
                    Golden Batch baseline and Isolation Forest
                  </h3>
                  <div className="grid grid-cols-3 divide-x divide-hairline border-y border-hairline py-3">
                    <div className="pr-4">
                      <div className="text-[12px] text-inkSecondary">Golden batch pool</div>
                      <div className="mt-1 text-[20px] font-semibold text-ink tabular-nums">
                        {data.golden_batch_pool_size}
                      </div>
                    </div>
                    <div className="px-4">
                      <div className="text-[12px] text-inkSecondary">Calibrated threshold</div>
                      <div className="mt-1 text-[20px] font-semibold text-ink tabular-nums">
                        {iso.calibrated_threshold}
                      </div>
                    </div>
                    <div className="pl-4">
                      <div className="text-[12px] text-inkSecondary">Held-out healthy FPR</div>
                      <div className="mt-1 text-[20px] font-semibold text-ink tabular-nums">
                        {(iso.false_positive_rate_on_held_out * 100).toFixed(1)}%
                      </div>
                    </div>
                  </div>
                </div>
              )}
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
