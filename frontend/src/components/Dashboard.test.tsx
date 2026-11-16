import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Dashboard } from './Dashboard';
import type { Asset, Scenario, SimulationRun } from '../types';

vi.mock('../services/api', () => ({
  listAssets: vi.fn(),
  listScenarios: vi.fn(),
  listSimulations: vi.fn(),
}));

import { listAssets, listScenarios, listSimulations } from '../services/api';

const mockedListAssets = vi.mocked(listAssets);
const mockedListScenarios = vi.mocked(listScenarios);
const mockedListSimulations = vi.mocked(listSimulations);

function mockResponse<T>(data: T) {
  return {
    data,
    status: 200,
    statusText: 'OK',
    headers: {},
    config: {},
  } as any;
}

const mockAssets: Asset[] = [
  {
    asset_id: 'asset:power:bus_1',
    domain: 'power',
    asset_type: 'bus',
    label: 'Bus 1',
    status: 'active',
    provenance: 'benchmark',
  },
  {
    asset_id: 'asset:water:pump_1',
    domain: 'water',
    asset_type: 'pump',
    label: 'Pump 1',
    status: 'active',
    provenance: 'benchmark',
  },
  {
    asset_id: 'asset:transport:node_1',
    domain: 'transport',
    asset_type: 'road_node',
    label: 'Node 1',
    status: 'inactive',
    provenance: 'synthetic',
  },
];

const mockScenarios: Scenario[] = [
  {
    scenario_id: 'scenario:1',
    version: '1.0',
    title: 'Test Scenario',
    description: 'A test',
    event_count: 2,
    horizon_seconds: 3600,
  },
];

const mockSimulations: SimulationRun[] = [
  {
    run_id: 'run:1',
    status: 'completed',
    simulation_end_time: 3600,
    events_processed: 10,
    manifest_hash: 'abc123',
  },
];

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 0,
    },
  },
});

function renderDashboard() {
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <Dashboard />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe('Dashboard', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    queryClient.clear();
  });

  it('shows loading state while fetching data', async () => {
    mockedListAssets.mockImplementation(() => new Promise(() => {}));
    mockedListScenarios.mockResolvedValue(mockResponse([]));
    mockedListSimulations.mockResolvedValue(mockResponse([]));

    renderDashboard();

    expect(screen.getByText(/Loading/)).toBeInTheDocument();
  });

  it('displays summary cards with correct counts', async () => {
    mockedListAssets.mockResolvedValue(mockResponse(mockAssets));
    mockedListScenarios.mockResolvedValue(mockResponse(mockScenarios));
    mockedListSimulations.mockResolvedValue(mockResponse(mockSimulations));

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText('Total Assets')).toBeInTheDocument();
    });
    const totalCard = screen.getByText('Total Assets').closest('div');
    expect(totalCard).toHaveTextContent('3');
    await waitFor(() => {
      expect(screen.getByText('Scenarios')).toBeInTheDocument();
    });
    const scenariosCard = screen.getByText('Scenarios').closest('div');
    expect(scenariosCard).toHaveTextContent('1');
    await waitFor(() => {
      expect(screen.getByText('Simulation Runs')).toBeInTheDocument();
    });
    const simulationsCard = screen.getByText('Simulation Runs').closest('div');
    expect(simulationsCard).toHaveTextContent('1');
  });

  it('displays domain-specific asset counts', async () => {
    mockedListAssets.mockResolvedValue(mockResponse(mockAssets));
    mockedListScenarios.mockResolvedValue(mockResponse([]));
    mockedListSimulations.mockResolvedValue(mockResponse([]));

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText('Power Assets')).toBeInTheDocument();
    });
    const powerCard = screen.getByText('Power Assets').closest('div');
    expect(powerCard).toHaveTextContent('1');
    await waitFor(() => {
      expect(screen.getByText('Water Assets')).toBeInTheDocument();
    });
    const waterCard = screen.getByText('Water Assets').closest('div');
    expect(waterCard).toHaveTextContent('1');
    await waitFor(() => {
      expect(screen.getByText('Transport Assets')).toBeInTheDocument();
    });
    const transportCard = screen.getByText('Transport Assets').closest('div');
    expect(transportCard).toHaveTextContent('1');
  });

  it('displays recent assets table', async () => {
    mockedListAssets.mockResolvedValue(mockResponse(mockAssets));
    mockedListScenarios.mockResolvedValue(mockResponse([]));
    mockedListSimulations.mockResolvedValue(mockResponse([]));

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText('Recent Assets')).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText('Bus 1')).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText('Pump 1')).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText('Node 1')).toBeInTheDocument();
    });
  });

  it('shows empty state when no assets', async () => {
    mockedListAssets.mockResolvedValue(mockResponse([]));
    mockedListScenarios.mockResolvedValue(mockResponse([]));
    mockedListSimulations.mockResolvedValue(mockResponse([]));

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText('No assets found')).toBeInTheDocument();
    });
  });

  it('displays dashboard heading', async () => {
    mockedListAssets.mockResolvedValue(mockResponse([]));
    mockedListScenarios.mockResolvedValue(mockResponse([]));
    mockedListSimulations.mockResolvedValue(mockResponse([]));

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText('Infrastructure Overview')).toBeInTheDocument();
    });
  });

  it('shows error state when API fails', async () => {
    const errorMsg = 'Failed to load dashboard data';
    mockedListAssets.mockRejectedValue({ response: { data: { detail: errorMsg } } });
    mockedListScenarios.mockResolvedValue(mockResponse([]));
    mockedListSimulations.mockResolvedValue(mockResponse([]));

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText('Unable to load dashboard')).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText(errorMsg)).toBeInTheDocument();
    });
  });
});
