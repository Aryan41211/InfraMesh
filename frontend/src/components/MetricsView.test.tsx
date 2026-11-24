import { describe, it, expect, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MetricsView } from './MetricsView';

// Mock the query hooks so the component can render without a backend.
vi.mock('../services/query', () => ({
  useSimulations: vi.fn(),
  useSimulationDetail: vi.fn(),
  useComputeResilience: vi.fn(),
  useComputeDeficit: vi.fn(),
  useComputeT90: vi.fn(),
}));
vi.mock('echarts-for-react', () => ({
  default: () => null,
}));

import {
  useSimulations,
  useSimulationDetail,
  useComputeResilience,
  useComputeDeficit,
  useComputeT90,
} from '../services/query';

const mockUseSimulations = useSimulations as ReturnType<typeof vi.fn>;
const mockUseSimulationDetail = useSimulationDetail as ReturnType<typeof vi.fn>;
const mockUseComputeResilience = useComputeResilience as ReturnType<typeof vi.fn>;
const mockUseComputeDeficit = useComputeDeficit as ReturnType<typeof vi.fn>;
const mockUseComputeT90 = useComputeT90 as ReturnType<typeof vi.fn>;

const oneSimulation = [
  { run_id: 'run:1', status: 'completed', manifest_hash: 'abc123' },
];

describe('MetricsView', () => {
  beforeEach(() => {
    vi.clearAllMocks();

    mockUseSimulations.mockReturnValue({
      data: [],
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    });

    mockUseSimulationDetail.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: null,
    });

    mockUseComputeResilience.mockReturnValue({
      mutateAsync: vi.fn().mockResolvedValue({}),
      isPending: false,
    });
    mockUseComputeDeficit.mockReturnValue({
      mutateAsync: vi.fn().mockResolvedValue({}),
      isPending: false,
    });
    mockUseComputeT90.mockReturnValue({
      mutateAsync: vi.fn().mockResolvedValue({}),
      isPending: false,
    });
  });

  it('displays heading', async () => {
    render(<MetricsView />);

    await waitFor(() => {
      expect(screen.getByText('Metrics & Resilience')).toBeInTheDocument();
    });
  });

  it('shows empty state when no simulation runs exist', async () => {
    render(<MetricsView />);

    await waitFor(() => {
      expect(screen.getByText('No simulation runs')).toBeInTheDocument();
    });
  });

  it('does not show compute button when no run is selected', async () => {
    render(<MetricsView />);

    await waitFor(() => {
      expect(screen.getByText('No simulation runs')).toBeInTheDocument();
    });

    expect(
      screen.queryByRole('button', { name: /Compute Metrics/i })
    ).not.toBeInTheDocument();
  });

  it('shows a load error instead of an empty state when runs fail', async () => {
    mockUseSimulations.mockReturnValue({
      data: [],
      isLoading: false,
      error: new Error('list failed'),
      refetch: vi.fn(),
    });

    render(<MetricsView />);

    await waitFor(() => {
      expect(screen.getByText('Unable to load simulation runs')).toBeInTheDocument();
    });
    expect(screen.getByText('list failed')).toBeInTheDocument();
    expect(screen.queryByText('No simulation runs')).not.toBeInTheDocument();
  });

  it('does not show a missing-data state while selected run detail loads', async () => {
    mockUseSimulations.mockReturnValue({
      data: oneSimulation,
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    });
    mockUseSimulationDetail.mockReturnValue({
      data: undefined,
      isLoading: true,
      error: null,
      refetch: vi.fn(),
    });

    render(<MetricsView />);
    fireEvent.change(screen.getByLabelText('Select run'), {
      target: { value: 'run:1' },
    });

    expect(screen.queryByText('No service data recorded')).not.toBeInTheDocument();
  });

  it('shows an error state when selected run detail fails', async () => {
    mockUseSimulations.mockReturnValue({
      data: oneSimulation,
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    });
    mockUseSimulationDetail.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: new Error('detail failed'),
      refetch: vi.fn(),
    });

    render(<MetricsView />);
    fireEvent.change(screen.getByLabelText('Select run'), {
      target: { value: 'run:1' },
    });

    await waitFor(() => {
      expect(screen.getByText('Unable to load run details')).toBeInTheDocument();
    });
    expect(screen.getByText('detail failed')).toBeInTheDocument();
  });

  it('labels T90 as verified service restoration timing', async () => {
    mockUseSimulations.mockReturnValue({
      data: oneSimulation,
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    });
    mockUseSimulationDetail.mockReturnValue({
      data: {
        run_id: 'run:1',
        status: 'completed',
        simulation_end_time: 3600,
        manifest_hash: 'abc123',
        dependency_evaluations: 1,
        port_availability: {},
        service_history: [
          { simulation_time: 0, services: { water: 1 } },
          { simulation_time: 300, services: { water: 0.5 } },
        ],
      },
      isLoading: false,
      error: null,
      refetch: vi.fn(),
    });

    render(<MetricsView />);
    fireEvent.change(screen.getByLabelText('Select run'), {
      target: { value: 'run:1' },
    });

    await waitFor(() => {
      expect(
        screen.getAllByText(/T90 verified service restoration/i)[0]
      ).toBeInTheDocument();
    });
  });

});
