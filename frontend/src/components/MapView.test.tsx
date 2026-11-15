import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { MapView } from './MapView';
import type { Asset } from '../types';

vi.mock('../services/api', () => ({
  listAssets: vi.fn(),
}));

// Completely self-contained maplibre-gl mock (no external variable references
// to avoid vi.mock hoisting issues)
vi.mock('maplibre-gl', () => {
  const mockMap = {
    on: vi.fn(),
    off: vi.fn(),
    addSource: vi.fn(),
    addLayer: vi.fn(),
    removeLayer: vi.fn(),
    removeSource: vi.fn(),
    easeTo: vi.fn(),
    remove: vi.fn(),
    getLayer: vi.fn(() => undefined),
    getSource: vi.fn(() => undefined),
  };
  const MapMock = vi.fn(() => mockMap);
  (MapMock as any).Map = MapMock;
  return {
    default: MapMock,
    Map: MapMock,
  };
});

import { listAssets } from '../services/api';

const mockedListAssets = vi.mocked(listAssets);

function mockResponse<T>(data: T) {
  return {
    data,
    status: 200,
    statusText: 'OK',
    headers: {},
    config: {},
  } as any;
}

const mockAssets: Asset[] = [
  {
    asset_id: 'asset:power:bus_1',
    domain: 'power',
    asset_type: 'bus',
    label: 'Bus 1',
    status: 'active',
    provenance: 'benchmark',
    properties: { latitude: 18.52, longitude: 73.85 },
  },
  {
    asset_id: 'asset:water:pump_1',
    domain: 'water',
    asset_type: 'pump',
    label: 'Pump 1',
    status: 'active',
    provenance: 'benchmark',
    properties: { latitude: 18.53, longitude: 73.86 },
  },
  {
    asset_id: 'asset:transport:node_1',
    domain: 'transport',
    asset_type: 'road_node',
    label: 'Node 1',
    status: 'inactive',
    provenance: 'synthetic',
    properties: {}, // No lat/lng - should be filtered out
  },
];

describe('MapView', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('renders the map container', async () => {
    mockedListAssets.mockResolvedValue(mockResponse(mockAssets));

    render(<MapView />);

    expect(document.getElementById('maplibre-map')).toBeInTheDocument();
  });

  it('shows loading state while map is loading', async () => {
    mockedListAssets.mockResolvedValue(mockResponse(mockAssets));

    render(<MapView />);

    expect(screen.getByText(/Loading map/)).toBeInTheDocument();
  });

  it('shows loading state while assets are loading', async () => {
    mockedListAssets.mockImplementation(() => new Promise(() => {}));

    render(<MapView />);

    expect(screen.getByText(/Loading map/)).toBeInTheDocument();
  });

  it('handles asset list error gracefully', async () => {
    mockedListAssets.mockRejectedValue(new Error('Server error'));

    render(<MapView />);

    // Component should not crash; map container should still render
    expect(document.getElementById('maplibre-map')).toBeInTheDocument();
  });

  it('renders Reset View button', async () => {
    mockedListAssets.mockResolvedValue(mockResponse(mockAssets));

    render(<MapView />);

    expect(screen.getByText('Reset View')).toBeInTheDocument();
  });

  it('calls Reset View button click without throwing', async () => {
    mockedListAssets.mockResolvedValue(mockResponse(mockAssets));

    render(<MapView />);

    const resetButton = screen.getByText('Reset View');
    expect(() => fireEvent.click(resetButton)).not.toThrow();
  });
});
