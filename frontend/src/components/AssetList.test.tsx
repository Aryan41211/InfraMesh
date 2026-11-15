import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { AssetList } from './AssetList';
import type { Asset } from '../types';

vi.mock('../services/api', () => ({
  listAssets: vi.fn(),
  listDomains: vi.fn(),
}));

import { listAssets, listDomains } from '../services/api';

const mockedListAssets = vi.mocked(listAssets);
const mockedListDomains = vi.mocked(listDomains);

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

describe('AssetList', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('shows loading state initially', async () => {
    mockedListAssets.mockImplementation(() => new Promise(() => {}));
    mockedListDomains.mockResolvedValue(mockResponse([]));

    render(<AssetList />);

    expect(screen.getByText(/Loading assets\.\.\./)).toBeInTheDocument();
  });

  it('displays assets table', async () => {
    mockedListAssets.mockResolvedValue(mockResponse(mockAssets));
    mockedListDomains.mockResolvedValue(mockResponse(['power', 'water', 'transport']));

    render(<AssetList />);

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

    render(<AssetList />);

    await waitFor(() => {
      expect(screen.getByText('Assets')).toBeInTheDocument();
    });
  });

  it('filters assets by search', async () => {
    mockedListAssets.mockResolvedValue(mockResponse(mockAssets));
    mockedListDomains.mockResolvedValue(mockResponse(['power', 'water', 'transport']));

    render(<AssetList />);

    await waitFor(() => {
      expect(screen.getByText('Bus 1')).toBeInTheDocument();
      expect(screen.getByText('Pump 1')).toBeInTheDocument();
    });

    const searchInput = screen.getByPlaceholderText('Search assets...');
    fireEvent.change(searchInput, { target: { value: 'Pump' } });

    await waitFor(() => {
      expect(screen.getByText('Pump 1')).toBeInTheDocument();
    });
    // Bus 1 should no longer be visible
    await waitFor(() => {
      expect(screen.queryByText('Bus 1')).not.toBeInTheDocument();
    });
  });

  it('shows no assets found when empty', async () => {
    mockedListAssets.mockResolvedValue(mockResponse([]));
    mockedListDomains.mockResolvedValue(mockResponse([]));

    render(<AssetList />);

    await waitFor(() => {
      expect(screen.getByText('No assets found')).toBeInTheDocument();
    });
  });

  it('filters assets by domain', async () => {
    mockedListAssets.mockResolvedValue(mockResponse(mockAssets));
    mockedListDomains.mockResolvedValue(mockResponse(['power', 'water', 'transport']));

    render(<AssetList />);

    await waitFor(() => {
      expect(screen.getByText('Bus 1')).toBeInTheDocument();
      expect(screen.getByText('Pump 1')).toBeInTheDocument();
    });

    const domainSelect = screen.getByRole('combobox');
    fireEvent.change(domainSelect, { target: { value: 'power' } });

    await waitFor(() => {
      expect(screen.getByText('Bus 1')).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(screen.queryByText('Pump 1')).not.toBeInTheDocument();
    });
  });
});
