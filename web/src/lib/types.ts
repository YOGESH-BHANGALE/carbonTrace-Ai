export type MachineState = "off" | "idle" | "productive" | "suspected_degraded" | "uncertain";

export interface RunSummary {
  run_id: string;
  source_type: "simulated" | "imported" | "fixture";
  scenario: string;
  seed: number | null;
  line_id: string;
  batch_id: string;
  recipe: string;
  status: string;
  is_playing: boolean;
  replay_speed: number;
  cursor_idx: number;
  total_rows: number;
  is_complete: boolean;
  coverage_status: string;
  has_gaps: boolean;
  gap_count: number;
  missing_thermal_count: number;
  over_allocated_count: number;
  config_version_id: string;
  validation: {
    filename?: string;
    rows_accepted?: number;
    has_gaps?: boolean;
    gap_count?: number;
    missing_thermal_count?: number;
    warnings?: string[];
  };
  created_at: string;
}

export interface StageLedgerSummary {
  stage: string;
  display_name: string;
  grid_kwh: number;
  steam_kg: number | null;
  useful_heat_kwh: number | null;
  gas_allocated_kwh: number;
  scope1_kg_co2e: number;
  scope2_kg_co2e: number;
  total_kg_co2e: number;
  cost_inr: number;
  grid_kwh_per_pack: number | null;
  heat_kwh_per_pack: number | null;
  co2e_g_per_pack: number | null;
  cost_inr_per_pack: number | null;
  measurement_status: string;
  elec_rule: string;
  therm_rule: string | null;
  coverage_status: string;
}

export interface BatchKpis {
  batch_id: string;
  interval_count: number;
  accepted_packs: number;
  output_source: string;
  zero_output_mode: boolean;
  grid_kwh: number;
  background_kwh: number;
  mixer_kwh: number;
  pump_kwh: number;
  filler_kwh: number;
  residual_kwh: number;
  reconciliation_sum_kwh: number;
  reconciliation_error_kwh: number;
  over_allocated_conflict_count: number;
  allocation_correction_kwh: number;
  mixer_steam_kg: number | null;
  pasteurizer_steam_kg: number | null;
  mixer_heat_kwh: number | null;
  pasteurizer_heat_kwh: number | null;
  total_heat_kwh: number | null;
  gas_kwh_lhv: number | null;
  gas_mixer_kwh: number;
  gas_pasteurizer_kwh: number;
  gas_unallocated_kwh: number;
  gas_unassigned_thermal_kwh: number;
  thermal_coverage: string;
  coverage_status: string;
  delivered_energy_kwh: number;
  sec_kwh_per_pack: number | null;
  sec_elec_kwh_per_pack: number | null;
  sec_therm_kwh_per_pack: number | null;
  scope1_kg_co2e: number;
  scope2_kg_co2e: number;
  total_kg_co2e: number;
  co2e_g_per_pack: number | null;
  grid_cost_inr: number;
  gas_cost_inr: number;
  total_cost_inr: number;
  cost_inr_per_pack: number | null;
  stages: StageLedgerSummary[];
  factors_snapshot: {
    version_id: string;
    status: string;
    applicable_date: string;
    grid_ef: number;
    gas_ef: number;
    grid_tariff: number;
    gas_tariff: number;
    steam_delta_h_kj_per_kg: number;
    boiler_efficiency: number;
  };
}

export interface SeriesPoint {
  t: number;
  ts: string;
  main_kw: number;
  background_kw: number;
  mixer_kw: number;
  pump_kw: number;
  filler_kw: number;
  residual_kw: number;
  mixer_state: MachineState;
  pump_state: MachineState;
  filler_state: MachineState;
  is_uncertain: boolean;
  conflict: boolean;
  is_gap: boolean;
  mixer_heat_kw_th: number | null;
  past_heat_kw_th: number | null;
  gas_mixer_kw: number | null;
  gas_past_kw: number | null;
  gas_unalloc_kw: number | null;
  good_units: number;
}

export interface StageRanking {
  stage: string;
  display_name: string;
  actual_kg_co2e: number;
  reference_kg_co2e: number;
  excess_kg_co2e: number;
  excess_heat_kwh: number;
  excess_grid_kwh: number;
  excess_cost_inr: number;
  advisory_action: string;
  status: "elevated" | "normal" | "below_ref";
}

export interface AlertItem {
  alert_type: "RULE" | "ML";
  code: string;
  severity: string;
  stage: string | null;
  title: string;
  message: string;
  recommendation: string;
  triggered_at_seq: number | null;
  triggered_at_ts: string | null;
  metrics: Record<string, any>;
}

export interface WhatIfRecord {
  what_if_id: string;
  record_status: string;
  mode: string;
  recovery_pct: number;
  idle_reduction_pct: number;
  assumptions: Record<string, any>;
  results: {
    recovered_steam_kg: number;
    recovered_heat_kwh: number;
    gas_saved_kwh_lhv: number;
    grid_saved_kwh: number;
    co2e_saved_kg: number;
    co2e_saved_gas_kg: number;
    co2e_saved_grid_kg: number;
    cost_saved_inr: number;
    cost_saved_gas_inr: number;
    cost_saved_grid_inr: number;
    projected_mixer_steam_kg: number;
    projected_pasteurizer_steam_kg: number;
    projected_heat_kwh: number;
    projected_gas_kwh_lhv: number;
    projected_grid_kwh: number;
    projected_sec_kwh_per_pack: number | null;
    projected_total_kg_co2e: number;
    projected_co2e_g_per_pack: number | null;
    projected_cost_inr: number;
    baseline_total_kg_co2e: number;
    baseline_cost_inr: number;
  };
  created_at: string;
}

export interface SnapshotResponse {
  data_label: string;
  advisory_only: boolean;
  run: RunSummary;
  kpis: BatchKpis;
  baseline: {
    status: "available" | "baseline_unavailable";
    reason?: string;
    matched_count: number;
    required_min: number;
    accepted_packs?: number;
    grid_kwh?: number;
    total_heat_kwh?: number;
    pasteurizer_steam_kg?: number;
    mixer_steam_kg?: number;
    gas_kwh_lhv?: number;
    sec_kwh_per_pack?: number;
    co2e_kg?: number;
    co2e_g_per_pack?: number;
    cost_inr?: number;
  };
  deltas_vs_baseline: {
    accepted_packs: number;
    grid_kwh: number;
    heat_kwh: number | null;
    co2e_g_per_pack: number | null;
    cost_inr: number;
    sec_kwh_per_pack: number | null;
    co2e_kg: number;
  } | null;
  live_equipment: {
    timestamp_utc: string | null;
    main_kw: number;
    background_kw: number;
    residual_kw: number;
    mixer: { kw: number; state: MachineState; confidence: number; steam_kg_s: number | null };
    pasteurizer_pump: { kw: number; state: MachineState; confidence: number; steam_kg_s: number | null };
    filler: {
      kw: number;
      state: MachineState;
      confidence: number;
      cycles_detected: number;
      calibrated_packs_est: number;
    };
    uncertain_intervals: number;
    uncertain_pct: number;
    excess_filler_idle_kwh: number;
  };
  series: SeriesPoint[];
  stage_rankings: StageRanking[];
  alerts: AlertItem[];
  ml_anomaly: {
    alert_type: string;
    is_anomaly: boolean;
    anomaly_score: number;
    threshold: number;
    largest_deltas: Array<{
      stage: string;
      label: string;
      delta_co2e_kg: number;
      delta_heat_kwh: number;
      delta_grid_kwh: number;
    }>;
  } | null;
  what_if_history: WhatIfRecord[];
  factors: {
    version_id: string;
    status: string;
    applicable_date: string;
    grid_ef: number;
    grid_ef_id: string;
    gas_ef: number;
    gas_ef_id: string;
    grid_tariff: number;
    grid_tariff_id: string;
    gas_tariff: number;
    gas_tariff_id: string;
    steam_delta_h: number;
    steam_delta_h_id: string;
    boiler_efficiency: number;
    boiler_efficiency_id: string;
  };
}

export interface RunListItem {
  run_id: string;
  source_type: string;
  scenario: string;
  seed: number | null;
  batch_id: string;
  recipe: string;
  coverage_status: string;
  created_at: string;
}

export interface FixtureVerifyResponse {
  disclaimer: string;
  factors: Record<string, number>;
  reference: BatchKpis;
  steam_loss: BatchKpis;
  recovery_50: { record_status: string; results: WhatIfRecord["results"]; assumptions: Record<string, any> };
  recovery_100: { record_status: string; results: WhatIfRecord["results"]; assumptions: Record<string, any> };
}
