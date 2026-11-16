import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { MetricsView } from './MetricsView';

vi.mock('../services/api', () => ({
  computeResilience: vi.fn(),
  computeDeficit: vi.fn(),
  computeT90: vi.fn(),
}));

describe('MetricsView', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('displays heading', async () => {
    render(<MetricsView />);

    await waitFor(() => {
      expect(screen.getByText('Metrics & Resilience')).toBeInTheDocument();
    });
  });

  it('displays unavailability message when no service curve data', async () => {
    render(<MetricsView />);

    await waitFor(() => {
      expect(screen.getByText(/Service curve data is not available/i)).toBeInTheDocument();
    });
  });

  it('does not have compute button', async () => {
    render(<MetricsView />);

    await waitFor(() => {
      expect(screen.getByText('Metrics & Resilience')).toBeInTheDocument();
    });

    expect(screen.queryByRole('button', { name: /Compute Metric/i })).not.toBeInTheDocument();
  });
});
