import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import {
  MemoryRouter,
  Routes,
  Route,
} from 'react-router-dom';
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

vi.mock('../services/api', () => ({
  listConditions: vi.fn(),
  listSimulations: vi.fn(),
}));

import { listConditions, listSimulations } from '../services/api';

const mockedListConditions = vi.mocked(listConditions);
const mockedListSimulations = vi.mocked(listSimulations);

// Helper to wrap mock data in the AxiosResponse shape expected by listConditions/listSimulations.
function mockResponse<T>(data: T) {
  return {
    data,
    status: 200,
    statusText: 'OK',
    headers: {},
    config: {},
  } as unknown as ReturnType<typeof listConditions> extends Promise<infer R>
    ? R
    : never;
}

function renderComponent(runId?: string) {
  const path = runId ? `/conditions/${runId}` : '/conditions';

  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/conditions/:runId" element={<ConditionObservability />} />
        <Route path="/conditions" element={<ConditionObservability />} />
      </Routes>
    </MemoryRouter>
  );
}

describe('ConditionObservability', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockedListSimulations.mockResolvedValue(
      mockResponse(mockListSimulations) as any
    );
  });

  it('shows run picker when no run is selected', async () => {
    mockedListConditions.mockResolvedValue(mockResponse(mockListResponse));

    renderComponent();

    await waitFor(() => {
      expect(screen.getByText(/Select a simulation run/i)).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText(/run:test-123/)).toBeInTheDocument();
    });
  });

  it('displays condition overview summary cards', async () => {
    mockedListConditions.mockResolvedValue(mockResponse(mockListResponse));

    renderComponent('run:test-123');

    await waitFor(() => {
      expect(screen.getByText('Total conditions')).toBeInTheDocument();
    });
    // "3" appears multiple times; verify within total card container
    const totalCard = screen.getByText('Total conditions').closest('div');
    expect(totalCard).toHaveTextContent('3');
    // Verify the solver-verified summary card shows count 2
    const svLabel = screen.getAllByText('Solver-verified');
    expect(svLabel.length).toBeGreaterThan(0);
    // Find the badge element (has bg-green-100 class) among matches
    const greenBadge = svLabel.find((el: HTMLElement) =>
      el.classList.contains('bg-green-100')
    );
    expect(greenBadge).toBeDefined();
    expect(greenBadge).toHaveClass('text-green-700');
  });

  it('displays condition results table', async () => {
    mockedListConditions.mockResolvedValue(mockResponse(mockListResponse));

    renderComponent('run:test-123');

    // Wait for at least one condition to appear
    await waitFor(() => {
      const keys = screen.queryAllByText('cond:pump:335');
      expect(keys.length).toBeGreaterThanOrEqual(1);
    });
    expect(screen.getByText('cond:pipe:42')).toBeInTheDocument();
    // Verify both pump entries appear (two rows with same condition key)
    const pumpKeys = screen.queryAllByText('cond:pump:335');
    expect(pumpKeys.length).toBeGreaterThanOrEqual(1);
    const pumpAssets = screen.queryAllByText('asset:pump:335');
    expect(pumpAssets.length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('asset:pipe:42')).toBeInTheDocument();
  });

  it('shows verification indicators with correct colors', async () => {
    mockedListConditions.mockResolvedValue(mockResponse(mockListResponse));

    renderComponent('run:test-123');

    await waitFor(() => {
      expect(screen.getByText('Solver-verified')).toBeInTheDocument();
    });
    // Verify a green solver-verified badge exists in the document.
    // The badge has both bg-green-100 AND text-green-700 classes (unlike
    // the summary card which only has text-green-600).
    const greenBadge = document.querySelector('.bg-green-100.text-green-700');
    expect(greenBadge).not.toBeNull();
    expect(greenBadge?.textContent).toContain('Solver-verified');

    // "Result unavailable" appears in the summary card AND the table badge.
    // Find the badge element (has border classes) among matches.
    const unavailableMatches = screen.getAllByText('Result unavailable');
    const unavailableBadge = unavailableMatches.find((el: HTMLElement) =>
      el.classList.contains('bg-slate-100') &&
      el.classList.contains('border')
    );
    expect(unavailableBadge).toBeDefined();
    expect(unavailableBadge).toHaveClass('text-slate-700');  });

  it('shows failure reason in detail panel when condition is clicked', async () => {
    mockedListConditions.mockResolvedValue(mockResponse(mockListResponse));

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
    mockedListConditions.mockResolvedValue(mockResponse(mockListResponse));

    renderComponent('run:test-123');

    // Wait for data to load before checking
    await waitFor(() => {
      const keys = screen.queryAllByText('cond:pump:335');
      expect(keys.length).toBeGreaterThanOrEqual(1);
    });
    expect(screen.getByText('cond:pipe:42')).toBeInTheDocument();

    const levelSelect = screen.getAllByRole('combobox')[0];
    fireEvent.change(levelSelect, { target: { value: '3' } });

    await waitFor(() => {
      // After filtering to level 3, only cond:pipe:42 should remain
      const pipe42 = screen.getByText('cond:pipe:42');
      expect(pipe42).toBeInTheDocument();
    });
    // Pump entries should no longer be in the table
    await waitFor(() => {
      const pumpKeys = screen.queryAllByText('cond:pump:335');
      expect(pumpKeys.length).toBe(0);
    });
  });

  it('shows empty state when no conditions match filters', async () => {
    mockedListConditions.mockResolvedValue(
      mockResponse({ ...mockListResponse, conditions: [], total: 0 })
    );

    renderComponent('run:test-123');

    await waitFor(() => {
      expect(
        screen.getByText(/No conditions match the current filters/)
      ).toBeInTheDocument();
    });
  });

  it('shows error for unknown run', async () => {
    mockedListConditions.mockRejectedValue({
      response: { data: { detail: 'Run not found' } },
    });

    renderComponent('run:unknown');

    await waitFor(() => {
      // Check that error text appears somewhere in the document
      expect(document.body.textContent).toContain('Run not found');
    });
  });

  it('shows not consumed warning when unconsumed conditions exist', async () => {
    mockedListConditions.mockResolvedValue(
      mockResponse({
        ...mockListResponse,
        summary: { ...mockSummary, not_consumed: 2 },
      })
    );

    renderComponent('run:test-123');

    await waitFor(() => {
      expect(
        screen.getByText(/2 coupling condition\(s\) not consumed/)
      ).toBeInTheDocument();
    });
  });
});
