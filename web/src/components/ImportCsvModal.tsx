"use client";

import { useState } from "react";
import { Download, Upload, X } from "lucide-react";
import { api } from "@/lib/api";

interface ImportCsvModalProps {
  open: boolean;
  onClose: () => void;
  onImported: (runId: string) => void;
}

export function ImportCsvModal({ open, onClose, onImported }: ImportCsvModalProps) {
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<{ run_id: string; validation: Record<string, any> } | null>(null);

  if (!open) return null;

  async function handleUpload() {
    if (!file) return;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const res = await api.importCsv(file);
      setResult(res);
      onImported(res.run_id);
    } catch (err: any) {
      setError(err?.message || "CSV validation failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/25 p-4">
      <div className="w-full max-w-xl rounded-lg border border-hairline bg-canvas shadow-xl">
        <div className="flex items-start justify-between border-b border-hairline px-6 py-4">
          <div>
            <h2 className="text-[16px] font-semibold text-ink">Import canonical CSV</h2>
            <p className="mt-0.5 text-[13px] text-inkSecondary">
              Runs through the identical NILM, thermal, reconciliation, and ledger pipeline.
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

        <div className="px-6 py-5 space-y-4">
          <div className="overflow-x-auto rounded-md border border-hairline bg-sidebar px-3 py-2 font-mono text-[11px] text-inkSecondary">
            timestamp_utc,line_id,batch_id,recipe,main_kw,gas_kwh_lhv,mixer_steam_kg,pasteurizer_steam_kg,good_units_delta
          </div>

          <div className="flex items-center justify-between gap-3">
            <p className="text-[12px] text-inkSecondary">
              Rejects duplicate timestamps, negatives, and bad units. Flags gaps without extending power.
            </p>
            <a
              href={api.sampleCsvUrl()}
              download
              className="inline-flex h-[32px] shrink-0 items-center gap-1.5 rounded-md border border-hairline bg-canvas px-2.5 text-[12px] font-medium text-ink hover:bg-sidebar"
            >
              <Download className="h-3.5 w-3.5 text-inkSecondary" />
              Sample CSV
            </a>
          </div>

          <label className="flex cursor-pointer flex-col items-center justify-center rounded-md border border-dashed border-[#C5CED9] bg-sidebar/50 px-6 py-8 text-center transition-colors hover:border-accent hover:bg-accentSoft/30">
            <Upload className="mb-2 h-5 w-5 text-inkSecondary" strokeWidth={1.75} />
            <span className="text-[13px] font-medium text-ink">
              {file ? file.name : "Choose a canonical .csv file"}
            </span>
            <span className="mt-0.5 text-[12px] text-inkMuted">UTF-8 encoded</span>
            <input
              type="file"
              accept=".csv,text/csv"
              className="hidden"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
          </label>

          {error && (
            <div className="rounded-md border border-statusError/30 bg-statusErrorSoft px-3.5 py-2.5 text-[12px] text-statusError">
              {error}
            </div>
          )}

          {result && (
            <div className="rounded-md border border-statusSuccess/30 bg-statusSuccessSoft px-3.5 py-2.5 text-[12px] text-statusSuccess">
              Imported <strong>{result.validation.rows_accepted}</strong> intervals as{" "}
              <span className="font-mono">{result.run_id}</span>.
              {result.validation.warnings?.length > 0 && (
                <ul className="mt-1 list-disc pl-4 text-statusWarning">
                  {result.validation.warnings.map((w: string, i: number) => (
                    <li key={i}>{w}</li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>

        <div className="flex justify-end gap-2 border-t border-hairline px-6 py-3">
          <button
            onClick={onClose}
            className="inline-flex h-[34px] items-center rounded-md border border-hairline bg-canvas px-3.5 text-[13px] font-medium text-ink hover:bg-sidebar"
          >
            Close
          </button>
          <button
            onClick={handleUpload}
            disabled={!file || loading}
            className="inline-flex h-[34px] items-center rounded-md bg-accent px-4 text-[13px] font-medium text-white transition-colors hover:bg-accentHover disabled:opacity-50"
          >
            {loading ? "Validating…" : "Import and analyze"}
          </button>
        </div>
      </div>
    </div>
  );
}
