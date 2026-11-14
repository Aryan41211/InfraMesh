export interface Asset {
  asset_id: string;
  domain: string;
  asset_type: string;
  label: string;
  status: string;
  provenance: string;
  properties?: Record<string, unknown>;
}

export interface Scenario {
  scenario_id: string;
  version: string;
  title: string;
  description: string;
  event_count: number;
  horizon_seconds: number;
}

export interface ScenarioEvent {
  event_id: string;
  simulation_time: number;
  event_type: string;
  target_asset_id: string;
}

export interface SimulationRun {
  run_id: string;
  status: string;
  simulation_end_time: number;
  events_processed: number;
  manifest_hash: string;
}

export interface ConditionResult {
  condition_key: string;
  source_asset_id: string | null;
  target_asset_id: string | null;
  condition_type: string;
  expected_state: unknown;
  configuration_state: unknown;
  solver_state: unknown;
  actual_state: unknown;
  lifecycle_state: string;
  verification_level: number;
  failure_reason: string | null;
  solver_executed: boolean;
  solver_error_code: number | null;
  effect_verified: boolean;
  effect_measure: Record<string, unknown> | null;
  simulation_time: number;
  timestep: number;
  adapter: string | null;
}

export interface ConditionSummary {
  total: number;
  received: number;
  applied: number;
  configuration_verified: number;
  solver_verified: number;
  effect_assessed: number;
  rejected: number;
  unresolved: number;
  verification_failed: number;
  solver_failed: number;
  result_unavailable: number;
  not_consumed: number;
}

export interface ConditionListResponse {
  run_id: string;
  summary: ConditionSummary;
  conditions: ConditionResult[];
  total: number;
  limit: number;
  offset: number;
}

export interface ConditionDetailResponse {
  run_id: string;
  condition_key: string;
  summary: ConditionSummary;
  entries: ConditionResult[];
}

export interface MetricsResult {
  service_id: string;
  [key: string]: unknown;
}

export interface MapAsset {
  id: string;
  label: string;
  domain: string;
  lat: number;
  lng: number;
  status: string;
}
