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
    mockedListConditions.mockResolvedValue(mockResponse(mockListResponse));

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
    mockedListConditions.mockResolvedValue(mockResponse(mockListResponse));

    renderComponent('run:test-123');

    await waitFor(() => {
      expect(screen.getByText('Solver-verified')).toBeInTheDocument();
    });
    const greenBadge = document.querySelector('.bg-green-100.text-green-700');
    expect(greenBadge).not.toBeNull();
    expect(greenBadge?.textContent).toContain('Solver-verified');

    const unavailableMatches = screen.getAllByText('Result unavailable');
    const unavailableBadge = unavailableMatches.find((el: HTMLElement) =>
      el.classList.contains('bg-slate-100') &&
      el.classList.contains('border')
    );
    expect(unavailableBadge).toBeDefined();
    expect(unavailableBadge).toHaveClass('text-slate-700');
  });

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

    await waitFor(() => {
      const keys = screen.queryAllByText('cond:pump:335');
      expect(keys.length).toBeGreaterThanOrEqual(1);
    });
    expect(screen.getByText('cond:pipe:42')).toBeInTheDocument();

    const levelSelect = screen.getAllByRole('combobox')[0];
    fireEvent.change(levelSelect, { target: { value: '3' } });

    await waitFor(() => {
      const pipe42 = screen.getByText('cond:pipe:42');
      expect(pipe42).toBeInTheDocument();
    });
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

  it('shows run picker with failed run status', async () => {
    mockedListConditions.mockResolvedValue(mockResponse(mockListResponse));
    mockedListSimulations.mockResolvedValue(
      mockResponse([
        { run_id: 'run:failed-1', status: 'completed' },
        { run_id: 'run:failed-2', status: 'failed' },
      ]) as any
    );

    renderComponent();

    await waitFor(() => {
      expect(screen.getByText('run:failed-2')).toBeInTheDocument();
    });

    const failedRunItem = screen.getByText('run:failed-2').closest('li')!;
    expect(failedRunItem).toBeInTheDocument();
    expect(failedRunItem.textContent).toContain('failed');
  });

  it('shows failed status and solver failure summary for failed run', async () => {
    const failedRunResult = {
      ...mockListResponse,
      summary: {
        ...mockSummary,
        total: 3,
        solver_verified: 0,
        solver_failed: 2,
        result_unavailable: 1,
      },
      conditions: [
        ...mockConditions,
        {
          condition_key: 'cond:pump:335',
          source_asset_id: 'asset:bus:10',
          target_asset_id: 'asset:pump:335',
          condition_type: 'pump_power_enabled',
          expected_state: true,
          configuration_state: true,
          solver_state: false,
          actual_state: false,
          lifecycle_state: 'solver_failed',
          verification_level: 2,
          failure_reason: 'solver did not complete',
          solver_executed: false,
          solver_error_code: 1,
          effect_verified: false,
          effect_measure: null,
          simulation_time: 21600,
          timestep: 6,
          adapter: 'water',
        },
      ],
    };
    mockedListConditions.mockResolvedValue(mockResponse(failedRunResult));

    renderComponent('run:failed-123');

    await waitFor(() => {
      expect(screen.getAllByText('Solver-verified').length).toBeGreaterThan(0);
    });

    const summaryCardLabel = screen.getAllByText('Solver-verified').find(
      (el: HTMLElement) => el.tagName === 'P'
    )!;
    expect(summaryCardLabel).toBeDefined();
    expect(summaryCardLabel.closest('.bg-white')).toHaveTextContent('0');

    const solverFailedBadge = screen.getAllByText('Solver failed').find((el: HTMLElement) =>
      el.classList.contains('bg-red-100')
    );
    expect(solverFailedBadge).toBeDefined();
    expect(solverFailedBadge).toHaveClass('text-red-700');
  });

  it('shows result_unavailable condition result for failed run', async () => {
    const failedRunResult = {
      ...mockListResponse,
      summary: {
        ...mockSummary,
        total: 1,
        solver_verified: 0,
        result_unavailable: 1,
      },
      conditions: [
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
      ],
    };
    mockedListConditions.mockResolvedValue(mockResponse(failedRunResult));

    renderComponent('run:failed-123');

    await waitFor(() => {
      expect(screen.getByText('cond:pipe:42')).toBeInTheDocument();
    });

    const pipeRow = screen.getByText('cond:pipe:42').closest('tr')!;
    expect(pipeRow).toBeInTheDocument();
    expect(pipeRow.textContent).toContain('Result unavailable');
  });

  it('switching between failed and successful runs updates display', async () => {
    const failingRun = {
      ...mockListResponse,
      summary: {
        ...mockSummary,
        total: 1,
        solver_failed: 1,
      },
      conditions: [
        {
          condition_key: 'cond:pump:335',
          source_asset_id: 'asset:bus:10',
          target_asset_id: 'asset:pump:335',
          condition_type: 'pump_power_enabled',
          expected_state: true,
          configuration_state: false,
          solver_state: false,
          actual_state: false,
          lifecycle_state: 'solver_failed',
          verification_level: 2,
          failure_reason: 'hydraulic solver failed',
          solver_executed: false,
          solver_error_code: 1,
          effect_verified: false,
          effect_measure: null,
          simulation_time: 21600,
          timestep: 1,
          adapter: 'water',
        },
      ],
    };

    mockedListConditions.mockResolvedValue(mockResponse(failingRun));
    renderComponent('run:failed-run');
    await waitFor(() => {
      expect(screen.getByText('cond:pump:335')).toBeInTheDocument();
    });
    const failBadge = screen.getAllByText('Solver failed').find((el: HTMLElement) =>
      el.classList.contains('bg-red-100')
    );
    expect(failBadge).toBeDefined();
    expect(failBadge).toHaveClass('text-red-700');

    // Now switch to a successful run
    mockedListConditions.mockResolvedValue(mockResponse(mockListResponse));
    fireEvent.click(screen.getByText('Pick another run'));

    await waitFor(() => {
      expect(screen.getByText(/Select a simulation run/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText('run:test-123'));

    await waitFor(() => {
      expect(screen.getByText('cond:pump:335')).toBeInTheDocument();
    });
    // The old failed condition should no longer be shown
    await waitFor(() => {
      const pumpKeys = screen.queryAllByText('cond:pump:335');
      expect(pumpKeys.length).toBeGreaterThanOrEqual(1);
      const failureBadge = screen.getAllByText('Solver failed').find((el: HTMLElement) =>
        el.classList.contains('bg-red-100')
      );
      expect(failureBadge).not.toBeDefined();
    });
  });

  it('shows empty state for failed run with no conditions', async () => {
    mockedListConditions.mockResolvedValue(
      mockResponse({
        ...mockListResponse,
        summary: {
          ...mockSummary,
          total: 0,
          solver_verified: 0,
          solver_failed: 0,
          result_unavailable: 0,
          not_consumed: 0,
        },
        conditions: [],
        total: 0,
      })
    );

    renderComponent('run:failed-empty');

    await waitFor(() => {
      expect(
        screen.getByText(/No conditions match the current filters/)
      ).toBeInTheDocument();
    });
  });

  it('shows error state for failed run API error', async () => {
    mockedListConditions.mockRejectedValue({
      response: { data: { detail: 'Internal server error' } },
    });

    renderComponent('run:failed-error');

    await waitFor(() => {
      expect(document.body.textContent).toContain('Internal server error');
    });
  });
});
