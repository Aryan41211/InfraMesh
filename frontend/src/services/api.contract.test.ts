import { describe, it, expect, vi, beforeEach } from 'vitest';
import api, { getSimulation, listSimulations, runSimulation } from './api';

function mockResponse<T>(data: T) {
  return {
    data,
    status: 200,
    statusText: 'OK',
    headers: {},
    config: {},
  } as any;
}

describe('simulation API contract', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('sends simulation configuration as query parameters', async () => {
    const post = vi
      .spyOn(api, 'post')
      .mockResolvedValue(mockResponse({ run_id: 'run:1' }));

    await runSimulation({
      horizon_seconds: 3600,
      macro_step_seconds: 300,
      seed: 42,
    });

    expect(post).toHaveBeenCalledWith('/simulations/run', undefined, {
      params: { horizon_seconds: 3600, macro_step_seconds: 300, seed: 42 },
    });
  });

  it('omits query parameters when no configuration is supplied', async () => {
    const post = vi
      .spyOn(api, 'post')
      .mockResolvedValue(mockResponse({ run_id: 'run:1' }));

    await runSimulation();

    expect(post).toHaveBeenCalledWith('/simulations/run', undefined);
  });

  it('requests simulation detail and list through the versioned routes', async () => {
    const get = vi
      .spyOn(api, 'get')
      .mockResolvedValueOnce(mockResponse({ run_id: 'run:1' }))
      .mockResolvedValueOnce(mockResponse([]));

    await getSimulation('run:1');
    await listSimulations();

    expect(get).toHaveBeenNthCalledWith(1, '/simulations/run:1');
    expect(get).toHaveBeenNthCalledWith(2, '/simulations/');
  });
});
