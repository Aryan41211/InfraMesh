import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MetricsView } from './MetricsView';

vi.mock('../services/api', () => ({
  computeResilience: vi.fn(),
  computeDeficit: vi.fn(),
  computeT90: vi.fn(),
}));

import { computeResilience, computeDeficit, computeT90 } from '../services/api';

const mockedComputeResilience = vi.mocked(computeResilience);
const mockedComputeDeficit = vi.mocked(computeDeficit);
const mockedComputeT90 = vi.mocked(computeT90);

function mockResponse<T>(data: T) {
  return {
    data,
    status: 200,
    statusText: 'OK',
    headers: {},
    config: {},
  } as any;
}

describe('MetricsView', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('displays heading', async () => {
    mockedComputeResilience.mockResolvedValue(mockResponse({ resilience_score: 0.85 }));

    render(<MetricsView />);

    await waitFor(() => {
      expect(screen.getByText('Metrics & Resilience')).toBeInTheDocument();
    });
  });

  it('displays metric type selector', async () => {
    mockedComputeResilience.mockResolvedValue(mockResponse({ resilience_score: 0.85 }));

    render(<MetricsView />);

    const select = screen.getByRole('combobox');
    expect(select).toBeInTheDocument();
    const resilienceOptions = screen.getAllByText('Resilience Score');
    expect(resilienceOptions.length).toBeGreaterThanOrEqual(1);
    const t90Options = screen.getAllByText('T90 Recovery Time');
    expect(t90Options.length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('Service Deficit')).toBeInTheDocument();
  });

  it('shows loading state on compute button', async () => {
    mockedComputeResilience.mockImplementation(() => new Promise(() => {}));

    render(<MetricsView />);

    const computeButton = screen.getByRole('button', { name: /Compute Metric/i });
    fireEvent.click(computeButton);

    expect(computeButton).toBeDisabled();
    expect(screen.getByText(/Computing\.\.\./)).toBeInTheDocument();
  });

  it('computes resilience metric and displays result', async () => {
    mockedComputeResilience.mockResolvedValue(
      mockResponse({ resilience_score: 0.85, service_id: 'service:demo' })
    );

    render(<MetricsView />);

    const computeButton = screen.getByRole('button', { name: /Compute Metric/i });
    fireEvent.click(computeButton);

    await waitFor(() => {
      expect(screen.getByText('service:demo')).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText('resilience')).toBeInTheDocument();
    });
    const scoreCells = screen.getAllByText('0.850');
    expect(scoreCells.length).toBeGreaterThanOrEqual(1);
  });

  it('computes deficit metric', async () => {
    mockedComputeDeficit.mockResolvedValue(
      mockResponse({ cumulative_deficit: 150.5, service_id: 'service:demo' })
    );

    const user = userEvent.setup();
    render(<MetricsView />);

    const metricTypeSelect = screen.getByRole('combobox');
    await user.selectOptions(metricTypeSelect, 'deficit');

    const computeButton = screen.getByRole('button', { name: /Compute Metric/i });
    fireEvent.click(computeButton);

    await waitFor(() => {
      expect(mockedComputeDeficit).toHaveBeenCalled();
    });
  });

  it('computes T90 metric', async () => {
    mockedComputeT90.mockResolvedValue(
      mockResponse({ t90_seconds: 500.0, service_id: 'service:demo', recovered: true })
    );

    const user = userEvent.setup();
    render(<MetricsView />);

    const metricTypeSelect = screen.getByRole('combobox');
    await user.selectOptions(metricTypeSelect, 't90');

    const computeButton = screen.getByRole('button', { name: /Compute Metric/i });
    fireEvent.click(computeButton);

    await waitFor(() => {
      expect(mockedComputeT90).toHaveBeenCalled();
    });
  });

  it('shows empty state when no results', async () => {
    mockedComputeResilience.mockResolvedValue(mockResponse({ resilience_score: 0.85 }));

    render(<MetricsView />);

    await waitFor(() => {
      expect(screen.getByText('Compute a metric to see results')).toBeInTheDocument();
    });
  });

  it('shows error banner on compute failure', async () => {
    mockedComputeResilience.mockRejectedValue(new Error('Server error'));

    render(<MetricsView />);

    const computeButton = screen.getByRole('button', { name: /Compute Metric/i });
    fireEvent.click(computeButton);

    await waitFor(() => {
      expect(screen.getByText(/Metric computation error/)).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText(/Failed to compute metric/)).toBeInTheDocument();
    });
  });
});
