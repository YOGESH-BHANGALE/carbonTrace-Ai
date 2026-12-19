import type { FixtureVerifyResponse, RunListItem, SnapshotResponse, WhatIfRecord } from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    cache: "no-store",
  });
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body?.detail === "string") message = body.detail;
      else if (body?.detail?.message) message = body.detail.message;
    } catch {
      // ignore parse error
    }
    throw new Error(message);
  }
  return res.json() as Promise<T>;
}

export const api = {
  baseUrl: API_BASE,

  listRuns: () => request<{ runs: RunListItem[] }>("/runs"),

  createRun: (payload: {
    scenario: string;
    seed?: number;
    replay_speed?: number;
    auto_play?: boolean;
    start_at_end?: boolean;
  }) =>
    request<{ run_id: string; snapshot: SnapshotResponse }>("/runs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  controlRun: (
    runId: string,
    payload: { action: "play" | "pause" | "step" | "seek" | "speed"; step_seconds?: number; cursor_idx?: number; replay_speed?: number }
  ) =>
    request<{ run_id: string; cursor_idx: number; is_playing: boolean; replay_speed: number; status: string }>(
      `/runs/${runId}/control`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }
    ),

  getSnapshot: (runId: string) => request<SnapshotResponse>(`/runs/${runId}/snapshot`),

  runWhatIf: (
    runId: string,
    payload: { recovery_pct: number; idle_reduction_pct?: number; reference_pasteurizer_steam_kg?: number }
  ) =>
    request<WhatIfRecord & { run_id: string }>(`/runs/${runId}/what-if`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  importCsv: async (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return request<{ run_id: string; validation: Record<string, any> }>("/import", {
      method: "POST",
      body: fd,
    });
  },

  getModelMetrics: () => request<Record<string, any>>("/model-metrics"),

  verifyFixture: () => request<FixtureVerifyResponse>("/fixture/verify"),

  getConfig: () => request<{ equipment: any; factors: any; versions: any[] }>("/config"),

  updateFactors: (payload: {
    grid_ef: number;
    gas_ef: number;
    grid_tariff: number;
    gas_tariff: number;
    steam_delta_h_kj_per_kg: number;
    boiler_efficiency: number;
    notes?: string;
  }) =>
    request<{ status: string; factors: any }>("/config/factors", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  evidenceUrl: (runId: string) => `${API_BASE}/runs/${runId}/evidence.csv`,
  sampleCsvUrl: (scenario = "excess_pasteurizer_steam", seed = 77) =>
    `${API_BASE}/sample-csv?scenario=${scenario}&seed=${seed}`,
};
