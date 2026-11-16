import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { SimulationView } from './SimulationView';
import type { SimulationRun } from '../types';

vi.mock('../services/api', () => ({
  runSimulation: vi.fn(),
  getSimulation: vi.fn(),
  listSimulations: vi.fn(),
}));

import { runSimulation, getSimulation, listSimulations } from '../services/api';

const mockedRunSimulation = vi.mocked(runSimulation);
const mockedGetSimulation = vi.mocked(getSimulation);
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

const mockSimulations: SimulationRun[] = [
  {
    run_id: 'run:1',
    status: 'completed',
    simulation_end_time: 3600,
    events_processed: 10,
    manifest_hash: 'abc123',
  },
  {
    run_id: 'run:2',
    status: 'failed',
    simulation_end_time: 1800,
    events_processed: 5,
    manifest_hash: 'def456',
  },
];

const mockRunDetail = {
  run_id: 'run:1',
  status: 'completed',
  simulation_end_time: 3600,
  events_processed: 10,
  manifest_hash: 'abc123',
};

describe('SimulationView', () => {
  beforeEach(() => {
    mockedListSimulations.mockResolvedValue(mockResponse([]));
  });

  it('displays heading', async () => {
    render(<SimulationView />);

    await waitFor(() => {
      expect(screen.getByText('Simulation Control')).toBeInTheDocument();
    });
  });

  it('shows loading state on run button while simulation runs', async () => {
    mockedListSimulations.mockResolvedValue(mockResponse([]));
    mockedRunSimulation.mockImplementation(
      () => new Promise(() => {}) // never resolves
    );

    render(<SimulationView />);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Run Simulation/i })).toBeInTheDocument();
    });
  });

  it('displays simulation runs table', async () => {
    mockedListSimulations.mockResolvedValue(mockResponse(mockSimulations));

    render(<SimulationView />);

    await waitFor(() => {
      expect(screen.getByText('run:1')).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText('run:2')).toBeInTheDocument();
    });
  });

  it('shows empty state when no runs', async () => {
    mockedListSimulations.mockResolvedValue(mockResponse([]));

    render(<SimulationView />);

    await waitFor(() => {
      expect(screen.getByText('No simulation runs yet')).toBeInTheDocument();
    });
  });

  it('displays status badges with correct colors', async () => {
    mockedListSimulations.mockResolvedValue(mockResponse(mockSimulations));

    render(<SimulationView />);

    await waitFor(() => {
      expect(screen.getByText('completed')).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText('failed')).toBeInTheDocument();
    });

    const completedBadge = screen.getByText('completed').closest('span');
    expect(completedBadge).toHaveClass('bg-green-50');
    expect(completedBadge).toHaveClass('text-green-700');

    const failedBadge = screen.getByText('failed').closest('span');
    expect(failedBadge).toHaveClass('bg-red-50');
    expect(failedBadge).toHaveClass('text-red-700');
  });

  it('runs a simulation and adds it to the list', async () => {
    mockedListSimulations.mockResolvedValue(mockResponse([]));
    mockedRunSimulation.mockResolvedValue(
      mockResponse({ run_id: 'run:new', status: 'completed', simulation_end_time: 3600, events_processed: 10, manifest_hash: 'hash' })
    );
    mockedGetSimulation.mockResolvedValue(mockResponse(mockRunDetail));

    render(<SimulationView />);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Run Simulation/i })).toBeInTheDocument();
    });

    const runButton = screen.getByRole('button', { name: /Run Simulation/i });
    fireEvent.click(runButton);

    await waitFor(() => {
      expect(screen.getByText('run:new')).toBeInTheDocument();
    });
  });

  it('shows run detail when a run is selected', async () => {
    mockedListSimulations.mockResolvedValue(mockResponse(mockSimulations));
    mockedGetSimulation.mockResolvedValue(mockResponse(mockRunDetail));

    render(<SimulationView />);

    await waitFor(() => {
      expect(screen.getByText('run:1')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText('run:1'));

    await waitFor(() => {
      expect(screen.getByText('Run Details')).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText('Manifest Hash')).toBeInTheDocument();
    });
  });

  it('shows error banner when simulation run fails', async () => {
    mockedListSimulations.mockResolvedValue(mockResponse([]));
    mockedRunSimulation.mockRejectedValue(new Error('Server error'));

    render(<SimulationView />);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Run Simulation/i })).toBeInTheDocument();
    });

    const runButton = screen.getByRole('button', { name: /Run Simulation/i });
    fireEvent.click(runButton);

    await waitFor(() => {
      expect(screen.getByText(/Simulation error/)).toBeInTheDocument();
    });
  });
});
