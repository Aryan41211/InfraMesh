import {
  useQuery,
  useMutation,
  useQueryClient,
  QueryClient,
} from '@tanstack/react-query';
import {
  listAssets,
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
} from './api';
import type { Asset, ScenarioEvent } from '../types';

// ---------------------------------------------------------------------------
// Query keys
// ---------------------------------------------------------------------------

export const queryKeys = {
  assets: (domain?: string) => ['assets', domain] as const,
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
  return useQuery({
    queryKey: queryKeys.simulation(runId),
    queryFn: () => getSimulation(runId).then((r) => r.data),
    enabled: !!runId,
  });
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
