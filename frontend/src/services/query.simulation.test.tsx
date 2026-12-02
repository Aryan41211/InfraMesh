import type { ReactNode } from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { renderHook, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

vi.mock('./api', () => ({
  listAssets: vi.fn(),
  listMapAssets: vi.fn(),
  getAsset: vi.fn(),
  createAsset: vi.fn(),
  listDomains: vi.fn(),
  listScenarios: vi.fn(),
  createScenario: vi.fn(),
  addScenarioEvent: vi.fn(),
  runScenario: vi.fn(),
  listSimulations: vi.fn(),
  runSimulation: vi.fn(),
  getSimulation: vi.fn(),
  listConditions: vi.fn(),
  computeResilience: vi.fn(),
  computeDeficit: vi.fn(),
  computeT90: vi.fn(),
}));

import { getSimulation } from './api';
import { adaptSimulationDetail, useSimulationDetail } from './query';

const mockedGetSimulation = vi.mocked(getSimulation);

function mockResponse<T>(data: T) {
  return {
    data,
    status: 200,
    statusText: 'OK',
    headers: {},
    config: {},
  } as any;
}

const rawDetail = {
  run_id: 'run:1',
  status: 'completed',
  manifest: {
    simulation_end_time: 3600,
    manifest_hash: 'hash',
    service_history: [
      { simulation_time: 300, services: { 'water:pump': 0.9 } },
    ],
  },
  dependency_evaluations: 4,
  port_availability: { 'water:pump:out': 0.8 },
};

const expectedDetail = {
  run_id: 'run:1',
  status: 'completed',
  simulation_end_time: 3600,
  manifest_hash: 'hash',
  dependency_evaluations: 4,
  port_availability: { 'water:pump:out': 0.8 },
  service_history: [
    { simulation_time: 300, services: { 'water:pump': 0.9 } },
  ],
  manifest: {
    simulation_end_time: 3600,
    manifest_hash: 'hash',
    service_history: [
      { simulation_time: 300, services: { 'water:pump': 0.9 } },
    ],
  },
};

describe('simulation detail adapter', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('maps backend manifest fields to the UI detail contract', () => {
    expect(adaptSimulationDetail(rawDetail)).toEqual(expectedDetail);
  });

  it('uses safe defaults for absent optional manifest data', () => {
    expect(
      adaptSimulationDetail({
        run_id: 'run:2',
        status: 'completed',
        manifest: {},
        dependency_evaluations: null,
        port_availability: null,
      })
    ).toEqual({
      run_id: 'run:2',
      status: 'completed',
      simulation_end_time: 0,
      manifest_hash: '',
      dependency_evaluations: 0,
      port_availability: {},
      service_history: [],
      manifest: {},
    });
  });

  it('exposes the adapted detail through the query hook', async () => {
    mockedGetSimulation.mockResolvedValue(mockResponse(rawDetail));
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: 0 } },
    });
    const wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    );

    const { result } = renderHook(() => useSimulationDetail('run:1'), {
      wrapper,
    });

    await waitFor(() => {
      expect(result.current.data).toEqual(expectedDetail);
    });
    expect(mockedGetSimulation).toHaveBeenCalledWith('run:1');
  });
});
