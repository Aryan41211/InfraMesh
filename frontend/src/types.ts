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

/** Response returned by POST /simulations/run (SimulationRunResponse). */
export interface SimulationRunResponse extends SimulationRun {
  simulation_end_time: number;
  events_processed: number;
}

/** Row returned by GET /simulations/ (SimulationRunSummaryResponse). */
export interface SimulationRun {
  run_id: string;
  status: string;
  manifest_hash: string;
}

/** Raw response returned by GET /simulations/{run_id}. */
export interface SimulationRunDetailResponse {
  run_id: string;
  status: string;
  manifest: Record<string, unknown>;
  dependency_evaluations: number | null;
  port_availability: Record<string, number> | null;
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

// ---------------------------------------------------------------------------
// Service curve types — real data from simulation run manifests.
// Each simulation run records domain service availability sampled after
// every macro step in `manifest.service_history`:
//   [{"simulation_time": seconds, "services": {adapter: availability}}]
// These are direct simulation outputs, never fabricated sample curves.
// ---------------------------------------------------------------------------

export interface ServiceHistoryEntry {
  simulation_time: number;
  services: Record<string, number>;
}

export interface ServiceCurvePoint {
  time: number;
  availability: number;
}

export interface ServiceCurveData {
  service_id: string;
  domain: string;
  points: ServiceCurvePoint[];
  horizon_seconds: number;
  baseline_availability: number;
}

/** UI-facing detail adapted from SimulationRunDetailResponse.manifest. */
export interface SimulationDetail {
  run_id: string;
  status: string;
  simulation_end_time: number;
  manifest_hash: string;
  dependency_evaluations: number;
  port_availability: Record<string, number>;
  service_history: ServiceHistoryEntry[];
  /** Full manifest record from the backend, including experiment identity
   *  fields (benchmark_id, scenario_id, policy_id, config_hash, etc.) when
   *  present. Used for experiment provenance inspection. */
  manifest: Record<string, unknown>;
}

/** Map response from GET /api/v1/assets/map. */
export interface MapAsset {
  asset_id: string;
  domain: string;
  asset_type: string;
  label: string;
  status: string;
  provenance: string;
  latitude: number | null;
  longitude: number | null;
  crs: 'EPSG:4326' | null;
}
