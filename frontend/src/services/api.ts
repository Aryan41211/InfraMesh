import axios, { AxiosInstance } from 'axios';
import type {
  Asset,
  MapAsset,
  Scenario,
  ScenarioEvent,
  SimulationRun,
  SimulationRunResponse,
  SimulationRunDetailResponse,
  MetricsResult,
  ConditionListResponse,
  ConditionDetailResponse,
} from '../types';

const API_BASE = '/api/v1';

const api: AxiosInstance = axios.create({
  baseURL: API_BASE,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Assets
export const listAssets = (domain?: string) =>
  api.get<Asset[]>('/assets/', { params: domain ? { domain } : undefined });

export const listMapAssets = () => api.get<MapAsset[]>('/assets/map');

export const getAsset = (assetId: string) =>
  api.get<Asset>(`/assets/${assetId}`);

export const createAsset = (asset: Omit<Asset, 'asset_id'>) =>
  api.post<Asset>('/assets/', asset);

export const listDomains = () => api.get<string[]>('/assets/domains/');

// Scenarios
export const listScenarios = () => api.get<Scenario[]>('/scenarios/');

export const createScenario = (scenario: {
  scenario_id: string;
  version?: string;
  title: string;
  description?: string;
  horizon_seconds?: number;
  macro_step_seconds?: number;
}) => api.post<Scenario>('/scenarios/', scenario);

export const getScenario = (scenarioId: string) =>
  api.get<Scenario & { events: ScenarioEvent[] }>(`/scenarios/${scenarioId}`);

export const addScenarioEvent = (scenarioId: string, event: ScenarioEvent) =>
  api.post<ScenarioEvent>(`/scenarios/${scenarioId}/events`, event);

export const runScenario = (scenarioId: string) =>
  api.post(`/scenarios/${scenarioId}/run`);

// Simulations
export const runSimulation = (params?: {
  horizon_seconds?: number;
  macro_step_seconds?: number;
  seed?: number;
}) =>
  params
    ? api.post<SimulationRunResponse>('/simulations/run', undefined, { params })
    : api.post<SimulationRunResponse>('/simulations/run');

export const getSimulation = (runId: string) =>
  api.get<SimulationRunDetailResponse>(`/simulations/${runId}`);

export const listSimulations = () => api.get<SimulationRun[]>('/simulations/');

// Condition observability
export type ConditionListParams = {
  condition_key?: string;
  target_asset?: string;
  source_asset?: string;
  adapter?: string;
  lifecycle_state?: string;
  verification_level?: number;
  min_simulation_time?: number;
  max_simulation_time?: number;
  limit?: number;
  offset?: number;
};

export const listConditions = (runId: string, params?: ConditionListParams) =>
  api.get<ConditionListResponse>(`/simulations/${runId}/conditions`, { params });

export const getCondition = (runId: string, conditionKey: string) =>
  api.get<ConditionDetailResponse>(`/simulations/${runId}/conditions/${conditionKey}`);

// Metrics
export const computeResilience = (data: {
  service_id: string;
  baseline_availability?: number;
  points: { time: number; availability: number }[];
  horizon_seconds: number;
}) => api.post<MetricsResult>('/metrics/resilience', data);

export const computeDeficit = (data: {
  service_id: string;
  baseline_availability?: number;
  points: { time: number; availability: number }[];
  horizon_seconds: number;
}) => api.post<MetricsResult>('/metrics/deficit', data);

export const computeT90 = (data: {
  service_id: string;
  baseline_availability?: number;
  points: { time: number; availability: number }[];
  threshold_fraction?: number;
  dwell_seconds?: number;
  horizon_seconds?: number;
}) => api.post<MetricsResult>('/metrics/t90', data);

export default api;
