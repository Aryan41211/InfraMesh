import { useState } from 'react';
import { Search, Plus, Filter, List, RefreshCw } from 'lucide-react';
import {
  useAssets,
  useCreateAsset,
  useDomains,
} from '../services/query';

export function AssetList() {
  const {
    data: assets = [],
    isLoading: assetsLoading,
    error: assetsError,
    refetch: refetchAssets,
  } = useAssets();
  const {
    data: domains = [],
    isLoading: domainsLoading,
    error: domainsError,
  } = useDomains();
  const createAssetMutation = useCreateAsset();

  const [filterDomain, setFilterDomain] = useState<string>('');
  const [search, setSearch] = useState<string>('');
  const [open, setOpen] = useState(false);
  const [newAsset, setNewAsset] = useState({
    asset_id: '',
    domain: 'power',
    asset_type: 'bus',
    label: '',
    status: 'active' as const,
    provenance: 'synthetic' as const,
    properties: '' as string,
  });
  const [creating, setCreating] = useState(false);
  const [manualError, setManualError] = useState<string | null>(null);

  const loading = assetsLoading || domainsLoading;
  const getErrorMessage = (err: Error | null): string | null => {
    if (!err) return null;
    const axiosErr = err as Error & {
      response?: { data?: { detail?: string } };
    };
    return axiosErr.response?.data?.detail || axiosErr.message || null;
  };
  const queryError = getErrorMessage(assetsError) || getErrorMessage(domainsError);
  const error = manualError || queryError;

  const filteredAssets = assets.filter(
    (a) =>
      (!filterDomain || a.domain === filterDomain) &&
      (!search ||
        a.label.toLowerCase().includes(search.toLowerCase()) ||
        a.asset_id.toLowerCase().includes(search.toLowerCase()))
  );

  const handleCreateAsset = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    try {
      const properties = newAsset.properties
        ? JSON.parse(newAsset.properties)
        : {};
      await createAssetMutation.mutateAsync({
        ...newAsset,
        properties,
      });
      setOpen(false);
      setNewAsset({
        asset_id: '',
        domain: 'power',
        asset_type: 'bus',
        label: '',
        status: 'active',
        provenance: 'synthetic',
        properties: '',
      });
    } catch (err: any) {
      setManualError(
        err.response?.data?.detail || 'Failed to create asset. Please try again.'
      );
    } finally {
      setCreating(false);
    }
  };

  if (loading && assets.length === 0 && domains.length === 0) {
    return (
      <div className="page p-6 md:p-8">
        <div className="page-header">
          <div className="page-header-content">
            <h1 className="page-title">Infrastructure Assets</h1>
            <p className="page-subtitle">
              Browse and manage power, water, and transport infrastructure
              assets across all domains.
            </p>
          </div>
        </div>
        <div className="flex items-center justify-center h-[400px]">
          <div className="flex items-center gap-2 text-slate-500">
            <RefreshCw aria-hidden="true" className="w-5 h-5 animate-spin" />
            Loading assets…
          </div>
        </div>
      </div>
    );
  }

  if (error && assets.length === 0 && domains.length === 0) {
    return (
      <div className="page p-6 md:p-8">
        <div className="page-header">
          <div className="page-header-content">
            <h1 className="page-title">Infrastructure Assets</h1>
            <p className="page-subtitle">
              Browse and manage power, water, and transport infrastructure
              assets across all domains.
            </p>
          </div>
        </div>
        <div className="alert alert-error">
          <svg
            xmlns="http://www.w3.org/2000/svg"
            className="alert-icon text-red-600"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            strokeWidth={2}
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3"
            />
          </svg>
          <div className="alert-content">
            <p className="alert-title">Unable to load assets</p>
            <p className="alert-desc">{error}</p>
            <button
              onClick={() => {
                refetchAssets();
                window.location.reload();
              }}
              className="btn btn-primary btn-sm mt-3"
            >
              <RefreshCw aria-hidden="true" className="w-4 h-4" /> Retry
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="page p-6 md:p-8">
      <div className="page-header">
        <div className="page-header-content">
          <h1 className="page-title">Infrastructure Assets</h1>
          <p className="page-subtitle">
            Browse and manage power, water, and transport infrastructure
            assets across all domains.
          </p>
        </div>
        <div className="page-actions">
          <button
            onClick={() => setOpen(true)}
            className="btn btn-primary"
            aria-label="Create new asset"
          >
            <Plus aria-hidden="true" className="w-4 h-4" /> Add Asset
          </button>
        </div>
      </div>

      {error && (
        <div className="mb-4">
          <div className="alert alert-error">
            <svg
              xmlns="http://www.w3.org/2000/svg"
              className="alert-icon text-red-600"
              fill="none"
              viewBox="0 0 24 24"
              stroke="currentColor"
              strokeWidth={2}
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3"
              />
            </svg>
            <div className="alert-content">
              <p className="alert-title">Asset load error</p>
              <p className="alert-desc">{error}</p>
            </div>
          </div>
        </div>
      )}

      {/* Search and filters */}
      <div className="bg-white border border-slate-200 rounded-xl shadow-card p-6 mb-6">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div className="relative">
            <Search aria-hidden="true" className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
            <input
              type="text"
              placeholder="Search assets by label or ID…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full pl-9 pr-3 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent text-sm"
            />
          </div>
          <div>
            <label className="form-label">Domain</label>
            <select
              value={filterDomain}
              onChange={(e) => setFilterDomain(e.target.value)}
              className="form-select"
            >
              <option value="">All Domains</option>
              {domains.map((d) => (
                <option key={d} value={d}>
                  {d.charAt(0).toUpperCase() + d.slice(1)}
                </option>
              ))}
            </select>
          </div>
          <div className="flex items-end">
            <button
              onClick={() => {
                setSearch('');
                setFilterDomain('');
              }}
              className="btn btn-ghost btn-sm"
            >
              <Filter aria-hidden="true" className="w-4 h-4 mr-1" /> Clear filters
            </button>
          </div>
        </div>
        <div className="mt-4">
          <p className="text-sm text-slate-500">
            {filteredAssets.length} of {assets.length} assets
          </p>
        </div>
      </div>

      {/* Asset table */}
      <div className="card">
        <div className="table-wrapper">
          <table className="data-table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Label</th>
                <th>Domain</th>
                <th>Type</th>
                <th>Status</th>
                <th>Provenance</th>
              </tr>
            </thead>
            <tbody>
              {filteredAssets.length === 0 && assets.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                    <List aria-hidden="true" className="w-6 h-6 mx-auto mb-2 text-slate-400" />
                    <p className="text-sm">No assets have been registered yet.</p>
                  </td>
                </tr>
              ) : (
                filteredAssets.map((a) => (
                  <tr key={a.asset_id} className="border-b border-slate-100 hover:bg-slate-50 cursor-pointer">
                    <td className="px-4 py-3 font-mono text-sm text-slate-600">
                      {a.asset_id}
                    </td>
                    <td className="px-4 py-3">{a.label}</td>
                    <td className="px-4 py-3">
                      <span
                        className={`badge ${getDomainBadgeClass(a.domain)}`}
                      >
                        {a.domain.charAt(0).toUpperCase() + a.domain.slice(1)}
                      </span>
                    </td>
                    <td className="px-4 py-3">{a.asset_type}</td>
                    <td className="px-4 py-3">
                      <span
                        className={`status-badge ${
                          a.status === 'active'
                            ? 'bg-green-50 text-green-700 border-green-200'
                            : a.status === 'inactive'
                              ? 'bg-slate-50 text-slate-700 border-slate-200'
                              : 'bg-amber-50 text-amber-700 border-amber-200'
                        }`}
                      >
                        {a.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-slate-500">{a.provenance}</td>
                  </tr>
                ))
              )}
              {filteredAssets.length === 0 && assets.length > 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                    <List aria-hidden="true" className="w-6 h-6 mx-auto mb-2 text-slate-400" />
                    <p className="text-sm">No assets match the current filters.</p>
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Create Asset Modal */}
      {open && (
        <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-labelledby="create-asset-title">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-md p-6">
            <div className="flex justify-between items-center mb-4">
              <h2 id="create-asset-title" className="text-lg font-semibold text-slate-900">Create Asset</h2>
              <button
                onClick={() => setOpen(false)}
                className="text-slate-400 hover:text-slate-600 transition-colors"
                aria-label="Close dialog"
              >
                <svg
                  xmlns="http://www.w3.org/2000/svg"
                  className="w-5 h-5"
                  fill="none"
                  viewBox="0 0 24 24"
                  stroke="currentColor"
                  strokeWidth={2}
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    d="M6 18L18 6M6 6l12 12"
                  />
                </svg>
              </button>
            </div>
            <form onSubmit={handleCreateAsset} className="space-y-4">
              <div className="form-field">
                <label className="form-label">Asset ID</label>
                <input
                  type="text"
                  value={newAsset.asset_id}
                  onChange={(e) =>
                    setNewAsset({ ...newAsset, asset_id: e.target.value })
                  }
                  className="form-input"
                  placeholder="e.g. asset:bus_1"
                />
              </div>
              <div className="form-field">
                <label className="form-label">Label</label>
                <input
                  type="text"
                  value={newAsset.label}
                  onChange={(e) =>
                    setNewAsset({ ...newAsset, label: e.target.value })
                  }
                  className="form-input"
                />
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div className="form-field">
                  <label className="form-label">Domain</label>
                  <select
                    value={newAsset.domain}
                    onChange={(e) =>
                      setNewAsset({ ...newAsset, domain: e.target.value as any })
                    }
                    className="form-select"
                  >
                    {domains.map((d) => (
                      <option key={d} value={d}>
                        {d.charAt(0).toUpperCase() + d.slice(1)}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="form-field">
                  <label className="form-label">Status</label>
                  <select
                    value={newAsset.status}
                    onChange={(e) =>
                      setNewAsset({ ...newAsset, status: e.target.value as any })
                    }
                    className="form-select"
                  >
                    <option value="active">Active</option>
                    <option value="inactive">Inactive</option>
                    <option value="out_of_service">Out of Service</option>
                  </select>
                </div>
              </div>
              <div className="form-field">
                <label className="form-label">Provenance</label>
                <select
                  value={newAsset.provenance}
                  onChange={(e) =>
                    setNewAsset({
                      ...newAsset,
                      provenance: e.target.value as any,
                    })
                  }
                  className="form-select"
                >
                  <option value="synthetic">Synthetic</option>
                  <option value="assumed">Assumed</option>
                  <option value="benchmark">Benchmark</option>
                  <option value="simulated">Simulated</option>
                  <option value="observed">Observed</option>
                </select>
              </div>
              <div className="form-field">
                <label className="form-label">Properties (JSON)</label>
                <textarea
                  value={newAsset.properties}
                  onChange={(e) =>
                    setNewAsset({ ...newAsset, properties: e.target.value })
                  }
                  className="form-textarea font-mono text-sm"
                  rows={3}
                  placeholder='{"key": "value"}'
                />
              </div>
              <div className="form-hint text-slate-500">
                Asset properties are stored as free-form JSON metadata.
              </div>
              <div className="flex justify-end gap-3 pt-4">
                <button
                  type="button"
                  onClick={() => setOpen(false)}
                  className="btn btn-secondary"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={creating || createAssetMutation.isPending}
                  className="btn btn-primary"
                >
                  {creating || createAssetMutation.isPending ? 'Creating…' : 'Create Asset'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

function getDomainBadgeClass(domain: string): string {
  switch (domain) {
    case 'power':
      return 'badge-power';
    case 'water':
      return 'badge-water';
    case 'transport':
      return 'badge-transport';
    case 'facility':
      return 'badge-facility';
    default:
      return 'badge-unavailable';
  }
}


