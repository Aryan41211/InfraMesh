import {
  useQuery,
  useMutation,
  useQueryClient,
  QueryClient,
} from '@tanstack/react-query';
import {
  listAssets,
  listMapAssets,
  getAsset,
  createAsset,
  listDomains,
  listScenarios,
  createScenario,
  addScenarioEvent,
  runScenario,
  listSimulations,
  runSimulation,
  getSimulation,
  listConditions,
  computeResilience,
  computeDeficit,
  computeT90,
} from './api';
import type {
  Asset,
  ScenarioEvent,
  ServiceCurveData,
  ServiceHistoryEntry,
  SimulationDetail,
  SimulationRunDetailResponse,
} from '../types';

// ---------------------------------------------------------------------------
// Query keys
// ---------------------------------------------------------------------------

export const queryKeys = {
  assets: (domain?: string) => ['assets', domain] as const,
  mapAssets: () => ['assets', 'map'] as const,
  asset: (assetId: string) => ['asset', assetId] as const,
  domains: () => ['domains'] as const,
  scenarios: () => ['scenarios'] as const,
  simulations: () => ['simulations'] as const,
  simulation: (runId: string) => ['simulation', runId] as const,
  conditions: (runId: string) => ['conditions', runId] as const,
};

// ---------------------------------------------------------------------------
// Read hooks
// ---------------------------------------------------------------------------

export function useAssets(domain?: string) {
  return useQuery({
    queryKey: queryKeys.assets(domain),
    queryFn: () => listAssets(domain).then((r) => r.data),
    staleTime: 5 * 60 * 1000,
  });
}

export function useMapAssets() {
  return useQuery({
    queryKey: queryKeys.mapAssets(),
    queryFn: () => listMapAssets().then((r) => r.data),
    staleTime: 5 * 60 * 1000,
  });
}

export function useAsset(assetId: string) {
  return useQuery({
    queryKey: queryKeys.asset(assetId),
    queryFn: () => getAsset(assetId).then((r) => r.data),
    enabled: !!assetId,
  });
}

export function useDomains() {
  return useQuery({
    queryKey: queryKeys.domains(),
    queryFn: () => listDomains().then((r) => r.data),
    staleTime: 10 * 60 * 1000,
  });
}

export function useScenarios() {
  return useQuery({
    queryKey: queryKeys.scenarios(),
    queryFn: () => listScenarios().then((r) => r.data),
    staleTime: 5 * 60 * 1000,
  });
}

export function useSimulations() {
  return useQuery({
    queryKey: queryKeys.simulations(),
    queryFn: () => listSimulations().then((r) => r.data),
    staleTime: 5 * 60 * 1000,
  });
}

export function useSimulation(runId: string) {
  return useSimulationDetail(runId);
}

export function useConditions(runId: string) {
  return useQuery({
    queryKey: queryKeys.conditions(runId),
    queryFn: () => listConditions(runId).then((r) => r.data),
    enabled: !!runId,
  });
}

// ---------------------------------------------------------------------------
// Write hooks
// ---------------------------------------------------------------------------

export function useCreateAsset() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (asset: Omit<Asset, 'asset_id'>) =>
      createAsset(asset).then((r) => r.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.assets() });
      queryClient.invalidateQueries({ queryKey: queryKeys.mapAssets() });
    },
  });
}

export function useCreateScenario() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (scenario: {
      scenario_id: string;
      version?: string;
      title: string;
      description?: string;
      horizon_seconds?: number;
      macro_step_seconds?: number;
    }) => createScenario(scenario).then((r) => r.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.scenarios() });
    },
  });
}

export function useAddScenarioEvent() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      scenarioId,
      event,
    }: {
      scenarioId: string;
      event: ScenarioEvent;
    }) => addScenarioEvent(scenarioId, event).then((r) => r.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.scenarios() });
    },
  });
}

export function useRunScenario() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (scenarioId: string) => runScenario(scenarioId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.scenarios() });
      queryClient.invalidateQueries({ queryKey: queryKeys.simulations() });
    },
  });
}

export function useRunSimulation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (params?: {
      horizon_seconds?: number;
      macro_step_seconds?: number;
      seed?: number;
    }) => runSimulation(params).then((r) => r.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.simulations() });
    },
  });
}

// ---------------------------------------------------------------------------
// Metrics computation hooks (write: POST /metrics/*)
//
// These compute resilience, deficit, and T90 metrics from a service curve.
// The curve points must come from real simulation run data
// (manifest.service_history), never from hardcoded sample curves.
// ---------------------------------------------------------------------------

export function useComputeResilience() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: ServiceCurveData) =>
      computeResilience({
        service_id: data.service_id,
        baseline_availability: data.baseline_availability,
        points: data.points.map((p) => ({ time: p.time, availability: p.availability })),
        horizon_seconds: data.horizon_seconds,
      }).then((r) => r.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.simulations() });
    },
  });
}

export function useComputeDeficit() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: ServiceCurveData) =>
      computeDeficit({
        service_id: data.service_id,
        baseline_availability: data.baseline_availability,
        points: data.points.map((p) => ({ time: p.time, availability: p.availability })),
        horizon_seconds: data.horizon_seconds,
      }).then((r) => r.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.simulations() });
    },
  });
}

export function useComputeT90() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      data,
      threshold_fraction,
      dwell_seconds,
    }: {
      data: ServiceCurveData;
      threshold_fraction?: number;
      dwell_seconds?: number;
    }) =>
      computeT90({
        service_id: data.service_id,
        baseline_availability: data.baseline_availability,
        points: data.points.map((p) => ({ time: p.time, availability: p.availability })),
        threshold_fraction,
        dwell_seconds,
        horizon_seconds: data.horizon_seconds,
      }).then((r) => r.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.simulations() });
    },
  });
}

// ---------------------------------------------------------------------------
// Simulation detail query (read: GET /simulations/{run_id})
//
// The backend nests content-describing fields in `manifest`. This adapter
// exposes them to the UI without inventing fields the API does not return.
// ---------------------------------------------------------------------------

export function adaptSimulationDetail(
  response: SimulationRunDetailResponse
): SimulationDetail {
  const manifest = response.manifest ?? {};
  const serviceHistory = Array.isArray(manifest.service_history)
    ? (manifest.service_history as ServiceHistoryEntry[])
    : [];
  const simulationEndTime =
    typeof manifest.simulation_end_time === 'number'
      ? manifest.simulation_end_time
      : 0;
  const manifestHash =
    typeof manifest.manifest_hash === 'string' ? manifest.manifest_hash : '';

  return {
    run_id: response.run_id,
    status: response.status,
    simulation_end_time: simulationEndTime,
    manifest_hash: manifestHash,
    dependency_evaluations: response.dependency_evaluations ?? 0,
    port_availability: response.port_availability ?? {},
    service_history: serviceHistory,
    manifest: manifest,
  };
}

export function useSimulationDetail(runId: string) {
  return useQuery({
    queryKey: queryKeys.simulation(runId),
    queryFn: () =>
      getSimulation(runId).then((response) =>
        adaptSimulationDetail(response.data)
      ),
    enabled: !!runId,
  });
}

// ---------------------------------------------------------------------------
// QueryClient factory
// ---------------------------------------------------------------------------

export function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retry: 1,
        refetchOnWindowFocus: false,
        staleTime: 5 * 60 * 1000,
      },
    },
  });
}
