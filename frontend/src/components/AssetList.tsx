import { useEffect, useState } from 'react';
import { Search, Plus } from 'lucide-react';
import { listAssets, createAsset, listDomains } from '../services/api';
import type { Asset } from '../types';

export function AssetList() {
  const [assets, setAssets] = useState<Asset[]>([]);
  const [domains, setDomains] = useState<string[]>([]);
  const [filterDomain, setFilterDomain] = useState<string>('');
  const [search, setSearch] = useState<string>('');
  const [loading, setLoading] = useState(true);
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

  useEffect(() => {
    loadAssets();
    listDomains().then((r) => setDomains(r.data));
  }, []);

  const loadAssets = () => {
    listAssets(filterDomain || undefined).then((r) => {
      const filtered = search
        ? r.data.filter(
            (a) =>
              a.label.toLowerCase().includes(search.toLowerCase()) ||
              a.asset_id.toLowerCase().includes(search.toLowerCase())
          )
        : r.data;
      setAssets(filtered);
      setLoading(false);
    });
  };

  const handleCreateAsset = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const properties = newAsset.properties
        ? JSON.parse(newAsset.properties)
        : {};
      await createAsset({ ...newAsset, properties });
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
      loadAssets();
    } catch (err) {
      alert('Failed to create asset');
    }
  };

  const filteredAssets = assets.filter(
    (a) =>
      (!filterDomain || a.domain === filterDomain) &&
      (!search ||
        a.label.toLowerCase().includes(search.toLowerCase()) ||
        a.asset_id.toLowerCase().includes(search.toLowerCase()))
  );

  return (
    <div className="p-8">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 mb-6">
        <div>
          <h1 className="text-2xl font-bold">Assets</h1>
          <p className="text-slate-600">
            Infrastructure assets across power, water, and transport domains.
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => setOpen(true)}
            className="flex items-center gap-2 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700"
          >
            <Plus className="w-4 h-4" /> Add Asset
          </button>
        </div>
      </div>

      <div className="flex gap-4 mb-6">
        <div className="relative flex-1 max-w-md">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
          <input
            type="text"
            placeholder="Search assets..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full pl-9 pr-3 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent"
          />
        </div>
        <select
          value={filterDomain}
          onChange={(e) => setFilterDomain(e.target.value)}
          className="px-3 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent"
        >
          <option value="">All Domains</option>
          {domains.map((d) => (
            <option key={d} value={d}>
              {d.charAt(0).toUpperCase() + d.slice(1)}
            </option>
          ))}
        </select>
      </div>

      <div className="bg-white rounded-lg shadow border border-slate-200 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left">
            <thead>
              <tr className="border-b border-slate-200">
                <th className="px-4 py-3 text-sm font-semibold text-slate-600">ID</th>
                <th className="px-4 py-3 text-sm font-semibold text-slate-600">Label</th>
                <th className="px-4 py-3 text-sm font-semibold text-slate-600">Domain</th>
                <th className="px-4 py-3 text-sm font-semibold text-slate-600">Type</th>
                <th className="px-4 py-3 text-sm font-semibold text-slate-600">Status</th>
                <th className="px-4 py-3 text-sm font-semibold text-slate-600">Provenance</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                    Loading assets...
                  </td>
                </tr>
              ) : filteredAssets.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                    No assets found
                  </td>
                </tr>
              ) : (
                filteredAssets.map((a) => (
                  <tr key={a.asset_id} className="border-b border-slate-100 hover:bg-slate-50">
                    <td className="px-4 py-3 font-mono text-sm">{a.asset_id}</td>
                    <td className="px-4 py-3">{a.label}</td>
                    <td className="px-4 py-3">{a.domain}</td>
                    <td className="px-4 py-3">{a.asset_type}</td>
                    <td className="px-4 py-3">
                      <span
                        className={`px-2 py-1 rounded-full text-xs ${
                          a.status === 'active'
                            ? 'bg-green-100 text-green-700'
                            : a.status === 'inactive'
                            ? 'bg-slate-100 text-slate-700'
                            : 'bg-orange-100 text-orange-700'
                        }`}
                      >
                        {a.status}
                      </span>
                    </td>
                    <td className="px-4 py-3">{a.provenance}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Create Asset Modal */}
      {open && (
        <div className="fixed inset-0 bg-black bg-opacity-50 z-50 flex items-center justify-center">
          <div className="bg-white rounded-lg shadow-xl w-full max-w-md p-6">
            <h2 className="text-lg font-bold mb-4">Create Asset</h2>
            <form onSubmit={handleCreateAsset} className="space-y-4">
              <div>
                <label className="block text-sm font-medium mb-1">Asset ID</label>
                <input
                  type="text"
                  value={newAsset.asset_id}
                  onChange={(e) =>
                    setNewAsset({ ...newAsset, asset_id: e.target.value })
                  }
                  className="w-full border border-slate-300 p-2 rounded-lg focus:ring-2 focus:ring-blue-500"
                  placeholder="e.g. asset:bus_1"
                />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">Label</label>
                <input
                  type="text"
                  value={newAsset.label}
                  onChange={(e) =>
                    setNewAsset({ ...newAsset, label: e.target.value })
                  }
                  className="w-full border border-slate-300 p-2 rounded-lg focus:ring-2 focus:ring-blue-500"
                />
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium mb-1">Domain</label>
                  <select
                    value={newAsset.domain}
                    onChange={(e) =>
                      setNewAsset({ ...newAsset, domain: e.target.value as any })
                    }
                    className="w-full border border-slate-300 p-2 rounded-lg"
                  >
                    {domains.map((d) => (
                      <option key={d} value={d}>
                        {d.charAt(0).toUpperCase() + d.slice(1)}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-medium mb-1">Status</label>
                  <select
                    value={newAsset.status}
                    onChange={(e) =>
                      setNewAsset({ ...newAsset, status: e.target.value as any })
                    }
                    className="w-full border border-slate-300 p-2 rounded-lg"
                  >
                    <option value="active">Active</option>
                    <option value="inactive">Inactive</option>
                    <option value="out_of_service">Out of Service</option>
                  </select>
                </div>
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">Provenance</label>
                <select
                  value={newAsset.provenance}
                  onChange={(e) =>
                    setNewAsset({
                      ...newAsset,
                      provenance: e.target.value as any,
                    })
                  }
                  className="w-full border border-slate-300 p-2 rounded-lg"
                >
                  <option value="synthetic">Synthetic</option>
                  <option value="assumed">Assumed</option>
                  <option value="benchmark">Benchmark</option>
                  <option value="simulated">Simulated</option>
                  <option value="observed">Observed</option>
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">Properties (JSON)</label>
                <textarea
                  value={newAsset.properties}
                  onChange={(e) =>
                    setNewAsset({ ...newAsset, properties: e.target.value })
                  }
                  className="w-full border border-slate-300 p-2 rounded-lg font-mono text-sm focus:ring-2 focus:ring-blue-500"
                  rows={3}
                  placeholder='{"key": "value"}'
                />
              </div>
              <div className="flex justify-end gap-3 pt-4">
                <button
                  type="button"
                  onClick={() => setOpen(false)}
                  className="px-4 py-2 text-slate-600 hover:bg-slate-100 rounded-lg"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700"
                >
                  Create
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
