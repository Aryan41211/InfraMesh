import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { ScenarioBuilder } from './ScenarioBuilder';
import type { Scenario } from '../types';

vi.mock('../services/api', () => ({
  createScenario: vi.fn(),
  addScenarioEvent: vi.fn(),
  runScenario: vi.fn(),
  listScenarios: vi.fn(),
}));

import { createScenario, addScenarioEvent, runScenario, listScenarios } from '../services/api';

const mockedCreateScenario = vi.mocked(createScenario);
const mockedAddScenarioEvent = vi.mocked(addScenarioEvent);
const mockedRunScenario = vi.mocked(runScenario);
const mockedListScenarios = vi.mocked(listScenarios);

function mockResponse<T>(data: T) {
  return {
    data,
    status: 200,
    statusText: 'OK',
    headers: {},
    config: {},
  } as any;
}

const mockScenarios: Scenario[] = [
  {
    scenario_id: 'scenario:existing',
    version: '1.0',
    title: 'Existing Scenario',
    description: 'An existing scenario',
    event_count: 2,
    horizon_seconds: 3600,
  },
];

describe('ScenarioBuilder', () => {
  beforeEach(() => {
    mockedListScenarios.mockResolvedValue(mockResponse(mockScenarios));
  });

  it('renders the heading and default form state', async () => {
    render(<ScenarioBuilder />);

    await waitFor(() => {
      expect(screen.getByText('Scenario Builder')).toBeInTheDocument();
    });
    expect(screen.getByPlaceholderText('e.g. scenario:power_disruption_1')).toBeInTheDocument();
    expect(screen.getByPlaceholderText('e.g. evt:disruption_1')).toBeInTheDocument();
  });

  it('lists existing scenarios', async () => {
    render(<ScenarioBuilder />);

    await waitFor(() => {
      expect(screen.getByText('Existing Scenario')).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText(/scenario:existing •/)).toBeInTheDocument();
    });
  });

  it('shows no scenarios when list is empty', async () => {
    mockedListScenarios.mockResolvedValue(mockResponse([]));

    render(<ScenarioBuilder />);

    await waitFor(() => {
      expect(screen.getByText('No scenarios yet')).toBeInTheDocument();
    });
  });

  it('creates a scenario and submits the correct payload', async () => {
    mockedCreateScenario.mockResolvedValue(mockResponse({
      scenario_id: 'scenario:new',
      version: '1.0',
      title: 'New Scenario',
      description: 'A new scenario',
      event_count: 0,
      horizon_seconds: 3600,
    }));

    render(<ScenarioBuilder />);

    const createButton = await screen.findByRole('button', {
      name: /Create Scenario/i,
    });

    const textInputs = screen.getAllByRole('textbox');
    fireEvent.change(textInputs[0], { target: { value: 'scenario:new' } });
    fireEvent.change(textInputs[1], { target: { value: 'New Scenario' } });
    fireEvent.change(textInputs[2], { target: { value: 'A new scenario' } });

    fireEvent.click(createButton);

    await waitFor(() => {
      expect(mockedCreateScenario).toHaveBeenCalled();
    });

    const callArgs = mockedCreateScenario.mock.calls[0][0];
    expect(callArgs.scenario_id).toBe('scenario:new');
    expect(callArgs.title).toBe('New Scenario');
    expect(callArgs.description).toBe('A new scenario');
  });

  it('displays loading state while creating scenario', async () => {
    mockedListScenarios.mockResolvedValue(mockResponse(mockScenarios));
    mockedCreateScenario.mockImplementation(() => new Promise(() => {}));

    render(<ScenarioBuilder />);

    await waitFor(() => {
      expect(screen.getByText('Scenario Builder')).toBeInTheDocument();
    });

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Create Scenario/i })).toBeInTheDocument();
    });

    const textInputs = screen.getAllByRole('textbox');
    fireEvent.change(textInputs[0], { target: { value: 'scenario:test' } });
    fireEvent.change(textInputs[1], { target: { value: 'Test' } });

    const createButton = screen.getByRole('button', { name: /Create Scenario/i });
    fireEvent.click(createButton);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Create Scenario/i })).toBeDisabled();
    });
    expect(screen.getByText(/Creating…/)).toBeInTheDocument();
  });

  it('shows error banner when scenario creation fails', async () => {
    mockedCreateScenario.mockRejectedValue(new Error('Server error'));

    render(<ScenarioBuilder />);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Create Scenario/i })).toBeInTheDocument();
    });

    const textInputs = screen.getAllByRole('textbox');
    fireEvent.change(textInputs[0], { target: { value: 'scenario:test' } });
    fireEvent.change(textInputs[1], { target: { value: 'Test' } });

    const createButton = screen.getByRole('button', { name: /Create Scenario/i });
    fireEvent.click(createButton);

    await waitFor(() => {
      expect(screen.getByText(/Scenario error/)).toBeInTheDocument();
    });
  });

  it('adds an event to a selected scenario', async () => {
    mockedAddScenarioEvent.mockResolvedValue(mockResponse({
      event_id: 'evt:new',
      simulation_time: 3600,
      event_type: 'power_disruption',
      target_asset_id: 'asset:pump_1',
    }));

    render(<ScenarioBuilder />);

    await waitFor(() => {
      expect(screen.getByText('Existing Scenario')).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText('Existing Scenario'));

    const allTextInputs = screen.getAllByRole('textbox');
    const eventIdInput = allTextInputs.find(
      (input) => (input as HTMLInputElement).placeholder === 'e.g. evt:disruption_1'
    );
    expect(eventIdInput).toBeDefined();
    fireEvent.change(eventIdInput as HTMLInputElement, { target: { value: 'evt:new' } });

    const numberInputs = screen.getAllByRole('spinbutton');
    const simTimeInput = numberInputs[numberInputs.length - 1];
    fireEvent.change(simTimeInput, { target: { value: '3600' } });

    const addEventButton = screen.getByRole('button', { name: /Add Event to Scenario/i });
    fireEvent.click(addEventButton);

    await waitFor(() => {
      expect(mockedAddScenarioEvent).toHaveBeenCalled();
    });

    const callArgs = mockedAddScenarioEvent.mock.calls[0];
    expect(callArgs[0]).toBe('scenario:existing');
    expect(callArgs[1].event_id).toBe('evt:new');
    expect(callArgs[1].simulation_time).toBe(3600);
  });

  it('disables add event button when no scenario selected', async () => {
    render(<ScenarioBuilder />);

    await waitFor(() => {
      expect(screen.queryByText(/Loading/)).not.toBeInTheDocument();
    });

    const addEventButton = screen.getByRole('button', { name: /Add Event to Scenario/i });
    expect(addEventButton).toBeDisabled();
  });

  it('does not render run scenario button when no scenario selected', async () => {
    render(<ScenarioBuilder />);
    expect(screen.queryByRole('button', { name: /Run Scenario/i })).not.toBeInTheDocument();
  });

  it('runs a selected scenario', async () => {
    mockedRunScenario.mockResolvedValue(mockResponse({
      run_mode: 'isolated',
      simulation_end_time: 3600,
      events_processed: 10,
      run_hash: 'abc123def456',
    }));

    render(<ScenarioBuilder />);

    await waitFor(() => {
      expect(screen.getByText('Existing Scenario')).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText('Existing Scenario'));

    const runButton = screen.getByRole('button', { name: /Run Scenario/i });
    fireEvent.click(runButton);

    await waitFor(() => {
      expect(mockedRunScenario).toHaveBeenCalledWith('scenario:existing');
    });

    await waitFor(() => {
      expect(screen.getByText('Run Complete')).toBeInTheDocument();
    });
  });

  it('shows loading state while running scenario', async () => {
    mockedRunScenario.mockImplementation(() => new Promise(() => {}));

    render(<ScenarioBuilder />);

    await waitFor(() => {
      expect(screen.getByText('Existing Scenario')).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText('Existing Scenario'));

    const runButton = screen.getByRole('button', { name: /Run Scenario/i });
    fireEvent.click(runButton);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Run Scenario/i })).toBeDisabled();
    });
    expect(screen.getByText(/Running…/)).toBeInTheDocument();
  });

  it('shows error banner when scenario run fails', async () => {
    mockedRunScenario.mockRejectedValue(new Error('Server error'));

    render(<ScenarioBuilder />);

    await waitFor(() => {
      expect(screen.getByText('Existing Scenario')).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText('Existing Scenario'));

    const runButton = screen.getByRole('button', { name: /Run Scenario/i });
    fireEvent.click(runButton);

    await waitFor(() => {
      expect(screen.getByText(/Scenario error/)).toBeInTheDocument();
    });
  });
});
