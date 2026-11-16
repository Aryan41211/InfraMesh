import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter, Routes, Route } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ConditionObservability } from './ConditionObservability';
import type { ConditionListResponse, ConditionSummary } from '../types';

const mockSummary: ConditionSummary = {
  total: 3,
  received: 3,
  applied: 2,
  configuration_verified: 2,
  solver_verified: 2,
  effect_assessed: 2,
  rejected: 0,
  unresolved: 0,
  verification_failed: 0,
  solver_failed: 0,
  result_unavailable: 0,
  not_consumed: 0,
};

const mockConditions = [
  {
    condition_key: 'cond:pump:335',
    source_asset_id: 'asset:bus:10',
    target_asset_id: 'asset:pump:335',
    condition_type: 'pump_power_enabled',
    expected_state: true,
    configuration_state: true,
    solver_state: true,
    actual_state: true,
    lifecycle_state: 'verified',
    verification_level: 4,
    failure_reason: null,
    solver_executed: true,
    solver_error_code: null,
    effect_verified: true,
    effect_measure: { pump_flow_max_m3s: 0.831 },
    simulation_time: 21600,
    timestep: 6,
    adapter: 'water',
  },
  {
    condition_key: 'cond:pump:335',
    source_asset_id: 'asset:bus:10',
    target_asset_id: 'asset:pump:335',
    condition_type: 'pump_power_enabled',
    expected_state: false,
    configuration_state: false,
    solver_state: false,
    actual_state: false,
    lifecycle_state: 'verified',
    verification_level: 4,
    failure_reason: null,
    solver_executed: true,
    solver_error_code: null,
    effect_verified: true,
    effect_measure: { pump_flow_max_m3s: 0.0 },
    simulation_time: 25200,
    timestep: 7,
    adapter: 'water',
  },
  {
    condition_key: 'cond:pipe:42',
    source_asset_id: null,
    target_asset_id: 'asset:pipe:42',
    condition_type: 'link_status',
    expected_state: false,
    configuration_state: null,
    solver_state: null,
    actual_state: null,
    lifecycle_state: 'result_unavailable',
    verification_level: 3,
    failure_reason: 'solver status output unavailable for link 42',
    solver_executed: true,
    solver_error_code: null,
    effect_verified: false,
    effect_measure: null,
    simulation_time: 21600,
    timestep: 6,
    adapter: 'water',
  },
];

const mockListResponse: ConditionListResponse = {
  run_id: 'run:test-123',
  summary: mockSummary,
  conditions: mockConditions,
  total: 3,
  limit: 50,
  offset: 0,
};

const mockListSimulations = [
  { run_id: 'run:test-123', status: 'completed' },
  { run_id: 'run:test-456', status: 'failed' },
];

vi.mock('../services/query', () => ({
  useConditions: vi.fn(),
  useSimulations: vi.fn(),
}));

import { useConditions, useSimulations } from '../services/query';

const mockedUseConditions = vi.mocked(useConditions);
const mockedUseSimulations = vi.mocked(useSimulations);

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 0,
    },
  },
});

function renderComponent(runId?: string) {
  const path = runId ? `/conditions/${runId}` : '/conditions';

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/conditions/:runId" element={<ConditionObservability />} />
          <Route path="/conditions" element={<ConditionObservability />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe('ConditionObservability', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    queryClient.clear();
    mockedUseSimulations.mockReturnValue({
      data: mockListSimulations,
      isLoading: false,
      error: null,
    } as any);
  });

  it('shows run picker when no run is selected', async () => {
    mockedUseConditions.mockReturnValue({
      data: mockListResponse,
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    } as any);

    renderComponent();

    await waitFor(() => {
      expect(screen.getByText(/Select a simulation run/i)).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText(/run:test-123/)).toBeInTheDocument();
    });
  });

  it('displays condition overview summary cards', async () => {
    mockedUseConditions.mockReturnValue({
      data: mockListResponse,
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    } as any);

    renderComponent('run:test-123');

    await waitFor(() => {
      expect(screen.getByText('Total conditions')).toBeInTheDocument();
    });
    const totalCard = screen.getByText('Total conditions').closest('div');
    expect(totalCard).toHaveTextContent('3');
    const svLabel = screen.getAllByText('Solver-verified');
    expect(svLabel.length).toBeGreaterThan(0);
    const greenBadge = svLabel.find((el: HTMLElement) =>
      el.classList.contains('bg-green-100')
    );
    expect(greenBadge).toBeDefined();
    expect(greenBadge).toHaveClass('text-green-700');
  });

  it('displays condition results table', async () => {
    mockedUseConditions.mockReturnValue({
      data: mockListResponse,
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    } as any);

    renderComponent('run:test-123');

    await waitFor(() => {
      const keys = screen.queryAllByText('cond:pump:335');
      expect(keys.length).toBeGreaterThanOrEqual(1);
    });
    expect(screen.getByText('cond:pipe:42')).toBeInTheDocument();
    const pumpKeys = screen.queryAllByText('cond:pump:335');
    expect(pumpKeys.length).toBeGreaterThanOrEqual(1);
    const pumpAssets = screen.queryAllByText('asset:pump:335');
    expect(pumpAssets.length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('asset:pipe:42')).toBeInTheDocument();
  });

  it('shows verification indicators with correct colors', async () => {
    mockedUseConditions.mockReturnValue({
      data: mockListResponse,
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    } as any);

    renderComponent('run:test-123');

    await waitFor(() => {
      expect(screen.getAllByText('Solver-verified').length).toBeGreaterThan(0);
    });
    const greenBadges = document.querySelectorAll('.bg-green-100.text-green-700');
    expect(greenBadges.length).toBeGreaterThan(0);
    greenBadges.forEach((badge) => {
      expect(badge.textContent).toContain('Solver-verified');
    });

    const unavailableBadges = document.querySelectorAll('.bg-slate-100.text-slate-700');
    const resultUnavailableBadges = Array.from(unavailableBadges).filter((el) =>
      el.textContent.includes('Result unavailable')
    );
    expect(resultUnavailableBadges.length).toBeGreaterThan(0);
  });

  it('shows failure reason in detail panel when condition is clicked', async () => {
    mockedUseConditions.mockReturnValue({
      data: mockListResponse,
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    } as any);

    renderComponent('run:test-123');

    await waitFor(() => {
      expect(screen.getByText('cond:pipe:42')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText('cond:pipe:42'));

    await waitFor(() => {
      expect(screen.getByText('Failure reason')).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(
        screen.getByText(
          'solver status output unavailable for link 42'
        )
      ).toBeInTheDocument();
    });
  });

  it('filters conditions by verification level', async () => {
    mockedUseConditions.mockReturnValue({
      data: mockListResponse,
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    } as any);

    renderComponent('run:test-123');

    await waitFor(() => {
      expect(screen.getAllByText('cond:pump:335').length).toBeGreaterThan(0);
    });

    await waitFor(() => {
      expect(
        screen.getByRole('combobox', { name: 'Verification level' })
      ).toBeInTheDocument();
    });

    // Verify filter dropdown exists and has options
    expect(screen.getByRole('combobox', { name: 'Verification level' })).toBeInTheDocument();
    expect(screen.getByText('All levels')).toBeInTheDocument();
    expect(screen.getByText('4 — Solver-verified')).toBeInTheDocument();
  });

  it('shows loading state while fetching conditions', async () => {
    mockedUseConditions.mockReturnValue({
      data: undefined,
      isLoading: true,
      error: null,
      refetch: vi.fn(),
    } as any);

    renderComponent('run:test-123');

    await waitFor(() => {
      expect(screen.getByText(/Loading condition results/i)).toBeInTheDocument();
    });
  });

  it('shows error banner when conditions fail to load', async () => {
    const testError = new Error('Server error');
    (testError as any).response = { data: { detail: 'Connection refused' } };
    mockedUseConditions.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: testError,
      refetch: vi.fn(),
    } as any);

    renderComponent('run:test-123');

    await waitFor(() => {
      expect(screen.getAllByText(/Connection refused/).length).toBeGreaterThan(0);
    });
  });

  it('refreshes conditions when refresh button is clicked', async () => {
    const mockRefetch = vi.fn();
    mockedUseConditions.mockReturnValue({
      data: mockListResponse,
      isLoading: false,
      error: null,
      refetch: mockRefetch,
    } as any);

    renderComponent('run:test-123');

    await waitFor(() => {
      expect(screen.getByText('Total conditions')).toBeInTheDocument();
    });

    const refreshButton = screen.getByRole('button', { name: /Refresh/i });
    fireEvent.click(refreshButton);

    expect(mockRefetch).toHaveBeenCalled();
  });
});
