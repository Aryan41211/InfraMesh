import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { act, render, screen, fireEvent, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import maplibregl from 'maplibre-gl';
import { MapView } from './MapView';
import { queryKeys } from '../services/query';
import type { MapAsset } from '../types';

vi.mock('../services/api', () => ({
  listMapAssets: vi.fn(),
}));

// Self-contained MapLibre mock. The load handler is retained so tests can
// move the component from "map loading" to "map ready" deterministically.
vi.mock('maplibre-gl', () => {
  const listeners: Record<string, Array<(...args: unknown[]) => void>> = {};
  const mockMap = {
    on: vi.fn((event: string, ...args: unknown[]) => {
      const handler =
        typeof args[0] === 'function' ? args[0] : (args[1] as () => void);
      (listeners[event] ||= []).push(handler as (...args: unknown[]) => void);
      return mockMap;
    }),
    off: vi.fn(),
    addSource: vi.fn(),
    addLayer: vi.fn(),
    removeLayer: vi.fn(),
    removeSource: vi.fn(),
    easeTo: vi.fn(),
    getZoom: vi.fn(() => 11),
    fitBounds: vi.fn(),
    flyTo: vi.fn(),
    resize: vi.fn(),
    remove: vi.fn(),
    getLayer: vi.fn(() => undefined),
    getSource: vi.fn(() => undefined),
  };
  const MapMock = vi.fn(() => mockMap);
  (MapMock as any).Map = MapMock;
  (MapMock as any).__mockMap = mockMap;
  (MapMock as any).__listeners = listeners;
  return {
    default: MapMock,
    Map: MapMock,
  };
});

import { listMapAssets } from '../services/api';

const mockedListMapAssets = vi.mocked(listMapAssets);

interface MockMapAccess {
  __mockMap: {
    addSource: ReturnType<typeof vi.fn>;
    addLayer: ReturnType<typeof vi.fn>;
  };
  __listeners: Record<string, Array<(...args: unknown[]) => void>>;
}

const mapMockAccess = maplibregl as unknown as MockMapAccess;
const mockMap = mapMockAccess.__mockMap;
const listeners = mapMockAccess.__listeners;

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 0,
    },
  },
});

function renderMapView() {
  return render(
    <QueryClientProvider client={queryClient}>
      <MapView />
    </QueryClientProvider>
  );
}

function mockResponse<T>(data: T) {
  return {
    data,
    status: 200,
    statusText: 'OK',
    headers: {},
    config: {},
  } as any;
}

function makeAsset(overrides: Partial<MapAsset> = {}): MapAsset {
  return {
    asset_id: 'asset:transport:node_1',
    domain: 'transport',
    asset_type: 'road_node',
    label: 'Node 1',
    status: 'active',
    provenance: 'synthetic',
    latitude: 18.52,
    longitude: 73.85,
    crs: 'EPSG:4326',
    ...overrides,
  };
}

const mockAssets: MapAsset[] = [
  makeAsset({
    asset_id: 'asset:transport:east',
    label: 'East node',
    latitude: 18.52,
    longitude: 73.85,
  }),
  makeAsset({
    asset_id: 'asset:transport:west',
    label: 'West node',
    latitude: 18.54,
    longitude: 73.87,
  }),
  makeAsset({
    asset_id: 'asset:power:bus_1',
    domain: 'power',
    asset_type: 'bus',
    label: 'Bus without coordinates',
    latitude: null,
    longitude: null,
    crs: null,
  }),
  makeAsset({
    asset_id: 'asset:transport:invalid',
    label: 'Invalid coordinates',
    latitude: 999,
    longitude: 73.86,
  }),
  makeAsset({
    asset_id: 'asset:water:missing',
    domain: 'water',
    asset_type: 'junction',
    label: 'Missing coordinates',
    latitude: null,
    longitude: null,
    crs: 'EPSG:4326',
  }),
];

async function finishMapLoad() {
  await act(async () => {
    for (const handler of listeners.load ?? []) {
      handler();
    }
  });
}

function latestAssetFeatures() {
  const calls = mockMap.addSource.mock.calls.filter(
    (call: unknown[]) => call[0] === 'assets'
  );
  if (calls.length === 0) return [];
  return (calls[calls.length - 1][1] as { data: { features: unknown[] } }).data
    .features;
}

describe('MapView', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    queryClient.clear();
    Object.keys(listeners).forEach((key) => delete listeners[key]);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('renders the map container', async () => {
    mockedListMapAssets.mockResolvedValue(mockResponse(mockAssets));

    renderMapView();

    expect(document.getElementById('maplibre-map')).toBeInTheDocument();
  });

  it('shows loading state while the map is loading', async () => {
    mockedListMapAssets.mockResolvedValue(mockResponse(mockAssets));

    renderMapView();

    expect(screen.getByText(/Loading map/)).toBeInTheDocument();
  });

  it('shows loading state while map assets are loading', async () => {
    mockedListMapAssets.mockImplementation(() => new Promise(() => {}));

    renderMapView();

    expect(screen.getByText(/Loading map/)).toBeInTheDocument();
  });

  it('handles map asset load errors without crashing', async () => {
    mockedListMapAssets.mockRejectedValue(new Error('Server error'));

    renderMapView();

    expect(document.getElementById('maplibre-map')).toBeInTheDocument();
    expect(await screen.findByText('Server error')).toBeInTheDocument();
  });

  it('reports map asset failures and retries through useMapAssets', async () => {
    mockedListMapAssets
      .mockRejectedValueOnce(new Error('Server error'))
      .mockResolvedValueOnce(mockResponse(mockAssets));

    renderMapView();

    expect(await screen.findByText('Server error')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Retry/i }));

    await waitFor(() => {
      expect(mockedListMapAssets).toHaveBeenCalledTimes(2);
    });
  });

  it('renders Reset View button', async () => {
    mockedListMapAssets.mockResolvedValue(mockResponse(mockAssets));

    renderMapView();

    expect(screen.getByText('Reset View')).toBeInTheDocument();
  });

  it('calls Reset View button click without throwing', async () => {
    mockedListMapAssets.mockResolvedValue(mockResponse(mockAssets));

    renderMapView();

    const resetButton = screen.getByText('Reset View');
    expect(() => fireEvent.click(resetButton)).not.toThrow();
  });

  it('renders markers only for assets with valid API coordinates', async () => {
    mockedListMapAssets.mockResolvedValue(mockResponse(mockAssets));

    renderMapView();
    await finishMapLoad();

    await waitFor(() => {
      expect(latestAssetFeatures()).toHaveLength(2);
    });

    const features = latestAssetFeatures() as Array<{
      id?: string;
      properties: { id: string };
      geometry: { coordinates: [number, number] };
    }>;
    const byId = new Map(features.map((f) => [f.properties.id, f]));
    expect(byId.get('asset:transport:east')?.geometry.coordinates).toEqual([
      73.85, 18.52,
    ]);
    expect(byId.get('asset:transport:west')?.geometry.coordinates).toEqual([
      73.87, 18.54,
    ]);
    expect(byId.has('asset:power:bus_1')).toBe(false);
    expect(byId.has('asset:transport:invalid')).toBe(false);
    expect(mockMap.addLayer).toHaveBeenCalled();
  });

  it('does not create markers for assets without coordinates', async () => {
    mockedListMapAssets.mockResolvedValue(
      mockResponse([mockAssets[2], mockAssets[3]])
    );

    renderMapView();
    await finishMapLoad();

    await waitFor(() => {
      expect(screen.getByText(/0 mappable of 2/)).toBeInTheDocument();
    });
    expect(mockMap.addSource).not.toHaveBeenCalled();
  });

  it('updates rendered markers when the asset query data changes', async () => {
    mockedListMapAssets.mockResolvedValue(mockResponse(mockAssets));

    renderMapView();
    await finishMapLoad();

    await waitFor(() => {
      expect(latestAssetFeatures()).toHaveLength(2);
    });

    act(() => {
      queryClient.setQueryData(queryKeys.mapAssets(), [
        makeAsset({
          asset_id: 'asset:transport:updated',
          label: 'Updated node',
          latitude: 18.6,
          longitude: 73.9,
        }),
      ]);
    });

    await waitFor(() => {
      expect(latestAssetFeatures()).toHaveLength(1);
    });
    expect(
      (latestAssetFeatures() as Array<{ properties: { id: string } }>)[0]
        .properties.id
    ).toBe('asset:transport:updated');
  });

  it('does not derive marker coordinates from asset IDs', async () => {
    mockedListMapAssets.mockResolvedValue(
      mockResponse([
        makeAsset({
          asset_id: 'asset:18.99:73.99',
          label: 'Coordinates only in ID',
          latitude: null,
          longitude: null,
          crs: null,
        }),
      ])
    );

    renderMapView();
    await finishMapLoad();

    await waitFor(() => {
      expect(screen.getByText(/0 mappable of 1/)).toBeInTheDocument();
    });
    expect(mockMap.addSource).not.toHaveBeenCalled();
  });

  it('explains when a domain filter has no mappable assets', async () => {
    mockedListMapAssets.mockResolvedValue(mockResponse(mockAssets));

    renderMapView();
    await finishMapLoad();
    await waitFor(() => {
      expect(screen.getByText(/2 mappable of 5/)).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText('Filter by domain'), {
      target: { value: 'power' },
    });

    expect(
      screen.getByText('No assets match this domain filter.')
    ).toBeInTheDocument();
  });

  it('explains when all layers are hidden', async () => {
    mockedListMapAssets.mockResolvedValue(mockResponse(mockAssets));

    renderMapView();
    await finishMapLoad();

    fireEvent.click(screen.getByLabelText('Hide all'));

    expect(screen.getByText('All asset layers are hidden.')).toBeInTheDocument();
  });

  it('explains why registered assets are not mappable', async () => {
    mockedListMapAssets.mockResolvedValue(mockResponse(mockAssets));

    renderMapView();
    await finishMapLoad();

    await waitFor(() => {
      expect(screen.getByText(/1 missing coordinates/)).toBeInTheDocument();
      expect(screen.getByText(/1 unsupported CRS/)).toBeInTheDocument();
      expect(screen.getByText(/1 out-of-range coordinates/)).toBeInTheDocument();
    });
  });

  it('shows the documented demo basemap source', async () => {
    mockedListMapAssets.mockResolvedValue(mockResponse(mockAssets));

    renderMapView();

    expect(screen.getByText(/public demo tiles/i)).toBeInTheDocument();
  });

  it('labels the color used for hidden-domain markers', async () => {
    mockedListMapAssets.mockResolvedValue(mockResponse(mockAssets));

    renderMapView();

    expect(
      screen.getByLabelText('Hidden domain marker color')
    ).toHaveStyle({ backgroundColor: '#6b7280' });
  });
});
