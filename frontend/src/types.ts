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
