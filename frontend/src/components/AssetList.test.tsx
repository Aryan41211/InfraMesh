import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AssetList } from './AssetList';
import type { Asset } from '../types';

vi.mock('../services/api', () => ({
  listAssets: vi.fn(),
  listDomains: vi.fn(),
  createAsset: vi.fn(),
}));

import { listAssets, listDomains, createAsset } from '../services/api';

const mockedListAssets = vi.mocked(listAssets);
const mockedListDomains = vi.mocked(listDomains);
const mockedCreateAsset = vi.mocked(createAsset);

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
    properties: {},
  },
  {
    asset_id: 'asset:water:pump_1',
    domain: 'water',
    asset_type: 'pump',
    label: 'Pump 1',
    status: 'active',
    provenance: 'benchmark',
    properties: {},
  },
  {
    asset_id: 'asset:transport:node_1',
    domain: 'transport',
    asset_type: 'road_node',
    label: 'Node 1',
    status: 'inactive',
    provenance: 'synthetic',
    properties: {},
  },
];

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 0,
    },
  },
});

function renderAssetList() {
  return render(
    <QueryClientProvider client={queryClient}>
      <AssetList />
    </QueryClientProvider>
  );
}

describe('AssetList', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    queryClient.clear();
  });

  it('renders without crashing', async () => {
    mockedListAssets.mockResolvedValue(mockResponse([]));
    mockedListDomains.mockResolvedValue(mockResponse([]));

    renderAssetList();

    await waitFor(() => {
      expect(screen.getByText('Infrastructure Assets')).toBeInTheDocument();
    });
  });

  it('displays assets table', async () => {
    mockedListAssets.mockResolvedValue(mockResponse(mockAssets));
    mockedListDomains.mockResolvedValue(mockResponse(['power', 'water', 'transport']));

    renderAssetList();

    await waitFor(() => {
      expect(screen.getByText('Bus 1')).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText('Pump 1')).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.getByText('Node 1')).toBeInTheDocument();
    });
  });

  it('displays heading', async () => {
    mockedListAssets.mockResolvedValue(mockResponse([]));
    mockedListDomains.mockResolvedValue(mockResponse([]));

    renderAssetList();

    await waitFor(() => {
      expect(screen.getByText('Infrastructure Assets')).toBeInTheDocument();
    });
  });

  it('filters assets by search', async () => {
    mockedListAssets.mockResolvedValue(mockResponse(mockAssets));
    mockedListDomains.mockResolvedValue(mockResponse(['power', 'water', 'transport']));

    renderAssetList();

    await waitFor(() => {
      expect(screen.getByText('Bus 1')).toBeInTheDocument();
      expect(screen.getByText('Pump 1')).toBeInTheDocument();
    });

    const searchInput = screen.getByPlaceholderText(/Search assets/);
    fireEvent.change(searchInput, { target: { value: 'Pump' } });

    await waitFor(() => {
      expect(screen.getByText('Pump 1')).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.queryByText('Bus 1')).not.toBeInTheDocument();
    });
  });

  it('shows no assets when empty', async () => {
    mockedListAssets.mockResolvedValue(mockResponse([]));
    mockedListDomains.mockResolvedValue(mockResponse([]));

    renderAssetList();

    await waitFor(() => {
      expect(screen.getByText('No assets have been registered yet.')).toBeInTheDocument();
    });
  });

  it('filters assets by domain', async () => {
    mockedListAssets.mockResolvedValue(mockResponse(mockAssets));
    mockedListDomains.mockResolvedValue(mockResponse(['power', 'water', 'transport']));

    renderAssetList();

    await waitFor(() => {
      expect(screen.getByText('Bus 1')).toBeInTheDocument();
      expect(screen.getByText('Pump 1')).toBeInTheDocument();
    });

    const domainSelect = screen.getAllByRole('combobox')[0];
    fireEvent.change(domainSelect, { target: { value: 'power' } });

    await waitFor(() => {
      expect(screen.getByText('Bus 1')).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.queryByText('Pump 1')).not.toBeInTheDocument();
    });
  });

  it('creates an asset and submits the correct payload', async () => {
    mockedListAssets.mockResolvedValue(mockResponse(mockAssets));
    mockedListDomains.mockResolvedValue(mockResponse(['power', 'water', 'transport']));
    mockedCreateAsset.mockResolvedValue(
      mockResponse({
        asset_id: 'asset:power:new_bus',
        domain: 'power',
        asset_type: 'bus',
        label: 'New Bus',
        status: 'active',
        provenance: 'synthetic',
        properties: {},
      })
    );

    renderAssetList();

    await waitFor(() => {
      expect(screen.getByText('Bus 1')).toBeInTheDocument();
    });

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Create new asset/i })).toBeInTheDocument();
    });
    const addButton = screen.getByRole('button', { name: /Create new asset/i });
    fireEvent.click(addButton);

    await waitFor(() => {
      expect(screen.getByRole('dialog')).toBeInTheDocument();
    });

    const dialog = screen.getByRole('dialog');
    const textInputs = dialog.querySelectorAll('input[type="text"]');
    fireEvent.change(textInputs[0], { target: { value: 'asset:power:new_bus' } });
    fireEvent.change(textInputs[1], { target: { value: 'New Bus' } });

    const createButton = screen.getByRole('button', { name: /Create Asset/i });
    fireEvent.click(createButton);

    await waitFor(() => {
      expect(mockedCreateAsset).toHaveBeenCalled();
    });

    const callArgs = mockedCreateAsset.mock.calls[0][0];
    expect(callArgs.label).toBe('New Bus');
    expect(callArgs.domain).toBe('power');
  });
});
