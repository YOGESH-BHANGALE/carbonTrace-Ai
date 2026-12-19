"use client";

import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { api } from "@/lib/api";

interface FactorsModalProps {
  open: boolean;
  onClose: () => void;
  onUpdated: () => void;
}

export function FactorsModal({ open, onClose, onUpdated }: FactorsModalProps) {
  const [form, setForm] = useState({
    grid_ef: 0.7,
    gas_ef: 0.2,
    grid_tariff: 8.0,
    gas_tariff: 4.0,
    steam_delta_h_kj_per_kg: 2160.0,
    boiler_efficiency: 0.8,
  });
  const [versionId, setVersionId] = useState("");
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setMsg(null);
    api.getConfig().then((cfg) => {
      const f = cfg.factors;
      setVersionId(f.version_id);
      setForm({
        grid_ef: f.grid_emission_factor.value,
        gas_ef: f.gas_emission_factor.value,
        grid_tariff: f.grid_tariff.value,
        gas_tariff: f.gas_tariff.value,
        steam_delta_h_kj_per_kg: f.steam_delta_h_kj_per_kg.value,
        boiler_efficiency: f.boiler_efficiency.value,
      });
    });
  }, [open]);

  if (!open) return null;

  async function handleSave() {
    setSaving(true);
    setMsg(null);
    try {
      const res = await api.updateFactors(form);
      setVersionId(res.factors.version_id);
      setMsg(`Saved immutable version ${res.factors.version_id}. Historical runs retain their original factor IDs.`);
      onUpdated();
    } catch (e: any) {
      setMsg(e?.message || "Failed to save factors.");
    } finally {
      setSaving(false);
    }
  }

  const fields = [
    { key: "grid_ef", label: "Grid emission factor (kg CO₂e/kWh)", step: "0.01" },
    { key: "gas_ef", label: "Gas emission factor (kg CO₂e/kWh LHV)", step: "0.01" },
    { key: "grid_tariff", label: "Grid tariff (INR/kWh)", step: "0.5" },
    { key: "gas_tariff", label: "Gas tariff (INR/kWh LHV)", step: "0.5" },
    { key: "steam_delta_h_kj_per_kg", label: "Steam enthalpy Δh (kJ/kg)", step: "10" },
    { key: "boiler_efficiency", label: "Modeled boiler efficiency (0–1)", step: "0.01" },
  ] as const;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/25 p-4">
      <div className="w-full max-w-lg rounded-lg border border-hairline bg-canvas shadow-xl">
        <div className="flex items-start justify-between border-b border-hairline px-6 py-4">
          <div>
            <h2 className="text-[16px] font-semibold text-ink">Emission factors and tariffs</h2>
            <p className="mt-0.5 text-[12px] text-inkSecondary">
              Active version: <span className="font-mono text-ink">{versionId}</span>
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
          <p className="rounded-md border border-hairline bg-sidebar px-3.5 py-2.5 text-[12px] text-inkSecondary">
            Illustrative test assumptions (not official grid or utility factors). Saving creates a new version in SQLite.
          </p>

          <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2">
            {fields.map((f) => (
              <label key={f.key} className="block">
                <span className="mb-1 block text-[12px] font-medium text-inkSecondary">
                  {f.label}
                </span>
                <input
                  type="number"
                  step={f.step}
                  value={form[f.key]}
                  onChange={(e) => setForm({ ...form, [f.key]: Number(e.target.value) })}
                  className="h-[36px] w-full rounded-md border border-hairline bg-canvas px-3 text-[13px] text-ink tabular-nums outline-none transition-colors focus:border-accent"
                />
              </label>
            ))}
          </div>

          {msg && <p className="text-[12px] text-statusSuccess">{msg}</p>}
        </div>

        <div className="flex justify-end gap-2 border-t border-hairline px-6 py-3">
          <button
            onClick={onClose}
            className="inline-flex h-[34px] items-center rounded-md border border-hairline bg-canvas px-3.5 text-[13px] font-medium text-ink hover:bg-sidebar"
          >
            Close
          </button>
          <button
            onClick={handleSave}
            disabled={saving}
            className="inline-flex h-[34px] items-center rounded-md bg-accent px-4 text-[13px] font-medium text-white transition-colors hover:bg-accentHover disabled:opacity-50"
          >
            {saving ? "Saving…" : "Save new version"}
          </button>
        </div>
      </div>
    </div>
  );
}
