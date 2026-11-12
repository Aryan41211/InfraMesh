import axios, { AxiosInstance } from 'axios';
import type { Asset, Scenario, ScenarioEvent, SimulationRun, MetricsResult } from '../types';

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
}) => api.post<{ run_id: string; status: string; simulation_end_time: number; events_processed: number; manifest_hash: string }>('/simulations/run', params);

export const getSimulation = (runId: string) =>
  api.get(`/simulations/${runId}`);

export const listSimulations = () => api.get<SimulationRun[]>('/simulations/');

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
