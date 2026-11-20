import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { MetricsView } from './MetricsView';

// Mock the query hooks so the component can render without a backend.
vi.mock('../services/query', () => ({
  useSimulations: vi.fn(),
  useSimulationDetail: vi.fn(),
  useComputeResilience: vi.fn(),
  useComputeDeficit: vi.fn(),
  useComputeT90: vi.fn(),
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

});
