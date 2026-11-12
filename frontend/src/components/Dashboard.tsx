import { useEffect, useState } from 'react';
import { List, AlertTriangle, TrendingUp, Clock } from 'lucide-react';
import { listAssets, listScenarios, listSimulations } from '../services/api';
import type { Asset, Scenario, SimulationRun } from '../types';

export function Dashboard() {
  const [assets, setAssets] = useState<Asset[]>([]);
  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [simulations, setSimulations] = useState<SimulationRun[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      listAssets().then((r) => setAssets(r.data)),
      listScenarios().then((r) => setScenarios(r.data)),
      listSimulations().then((r) => setSimulations(r.data)),
    ]).finally(() => setLoading(false));
  }, []);

  const powerAssets = assets.filter((a) => a.domain === 'power').length;
  const waterAssets = assets.filter((a) => a.domain === 'water').length;
  const transportAssets = assets.filter((a) => a.domain === 'transport').length;

  if (loading) {
    return (
      <div className="p-8">
        <div className="flex items-center gap-2 text-slate-500">
          <Clock className="w-5 h-5 animate-spin" />
          Loading...
        </div>
      </div>
    );
  }

  return (
    <div className="p-8">
      <h1 className="text-2xl font-bold mb-6">Dashboard</h1>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        <div className="bg-white p-6 rounded-lg shadow border border-slate-200">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-blue-100 text-blue-600 rounded-lg">
              <List className="w-5 h-5" />
            </div>
            <div>
              <p className="text-sm text-slate-500">Total Assets</p>
              <p className="text-2xl font-bold">{assets.length}</p>
            </div>
          </div>
        </div>
        <div className="bg-white p-6 rounded-lg shadow border border-slate-200">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-indigo-100 text-indigo-600 rounded-lg">
              <AlertTriangle className="w-5 h-5" />
            </div>
            <div>
              <p className="text-sm text-slate-500">Scenarios</p>
              <p className="text-2xl font-bold">{scenarios.length}</p>
            </div>
          </div>
        </div>
        <div className="bg-white p-6 rounded-lg shadow border border-slate-200">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-green-100 text-green-600 rounded-lg">
              <TrendingUp className="w-5 h-5" />
            </div>
            <div>
              <p className="text-sm text-slate-500">Simulations</p>
              <p className="text-2xl font-bold">{simulations.length}</p>
            </div>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-8">
        <div className="bg-white p-6 rounded-lg shadow border border-slate-200">
          <p className="text-sm text-slate-500 mb-2">Power Assets</p>
          <p className="text-2xl font-bold text-blue-600">{powerAssets}</p>
        </div>
        <div className="bg-white p-6 rounded-lg shadow border border-slate-200">
          <p className="text-sm text-slate-500 mb-2">Water Assets</p>
          <p className="text-2xl font-bold text-indigo-600">{waterAssets}</p>
        </div>
        <div className="bg-white p-6 rounded-lg shadow border border-slate-200">
          <p className="text-sm text-slate-500 mb-2">Transport Assets</p>
          <p className="text-2xl font-bold text-green-600">{transportAssets}</p>
        </div>
      </div>

      <div className="bg-white p-6 rounded-lg shadow border border-slate-200">
        <h2 className="text-lg font-bold mb-4">Recent Assets</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left">
            <thead>
              <tr className="border-b border-slate-200">
                <th className="pb-2 text-sm font-semibold text-slate-600">Label</th>
                <th className="pb-2 text-sm font-semibold text-slate-600">Domain</th>
                <th className="pb-2 text-sm font-semibold text-slate-600">Type</th>
                <th className="pb-2 text-sm font-semibold text-slate-600">Status</th>
                <th className="pb-2 text-sm font-semibold text-slate-600">Provenance</th>
              </tr>
            </thead>
            <tbody>
              {assets.slice(0, 10).map((a) => (
                <tr key={a.asset_id} className="border-b border-slate-100 hover:bg-slate-50">
                  <td className="py-2">{a.label}</td>
                  <td className="py-2">{a.domain}</td>
                  <td className="py-2">{a.asset_type}</td>
                  <td className="py-2">
                    <span
                      className={`px-2 py-1 rounded-full text-xs ${
                        a.status === 'active'
                          ? 'bg-green-100 text-green-700'
                          : 'bg-slate-100 text-slate-700'
                      }`}
                    >
                      {a.status}
                    </span>
                  </td>
                  <td className="py-2">{a.provenance}</td>
                </tr>
              ))}
              {assets.length === 0 && (
                <tr>
                  <td colSpan={5} className="py-4 text-center text-slate-500">
                    No assets found
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
