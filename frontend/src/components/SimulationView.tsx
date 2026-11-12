import { useEffect, useState } from 'react';
import { Play, RefreshCw } from 'lucide-react';
import { runSimulation, getSimulation, listSimulations } from '../services/api';
import type { SimulationRun } from '../types';

export function SimulationView() {
  const [simulations, setSimulations] = useState<SimulationRun[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<string>('');
  const [runDetail, setRunDetail] = useState<any>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    listSimulations().then((r) => setSimulations(r.data));
  }, []);

  const handleRunSimulation = async () => {
    setLoading(true);
    try {
      const res = await runSimulation({
        horizon_seconds: 3600,
        macro_step_seconds: 300,
        seed: 42,
      });
      const runId = res.data.run_id;
      setSelectedRunId(runId);
      setSimulations((prev) => [...prev, res.data]);
      const detail = await getSimulation(runId);
      setRunDetail(detail.data);
    } catch (err) {
      alert('Failed to run simulation');
    } finally {
      setLoading(false);
    }
  };

  const handleSelectRun = (runId: string) => {
    setSelectedRunId(runId);
    getSimulation(runId).then((r) => setRunDetail(r.data));
  };

  return (
    <div className="p-8">
      <h1 className="text-2xl font-bold mb-6">Simulation Control</h1>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Run Control */}
        <div className="lg:col-span-1">
          <div className="bg-white p-6 rounded-lg shadow border border-slate-200">
            <h2 className="text-lg font-bold mb-4">Run Simulation</h2>
            <p className="text-sm text-slate-600 mb-4">
              Start a co-simulation run with the coordinator. The coordinator
              acts as the single time authority (ADR-004).
            </p>
            <button
              onClick={handleRunSimulation}
              disabled={loading}
              className="w-full px-4 py-3 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50 flex items-center justify-center gap-2"
            >
              {loading ? (
                <>
                  <RefreshCw className="w-4 h-4 animate-spin" />
                  Running...
                </>
              ) : (
                <>
                  <Play className="w-4 h-4" />
                  Run Simulation
                </>
              )}
            </button>
            <div className="mt-4 p-3 bg-slate-50 rounded-lg border border-slate-200">
              <p className="text-xs text-slate-600 mb-2">Configuration</p>
              <div className="space-y-1">
                <div className="flex justify-between text-xs">
                  <span>Horizon:</span> <span className="font-mono">3600s</span>
                </div>
                <div className="flex justify-between text-xs">
                  <span>Macro Step:</span> <span className="font-mono">300s</span>
                </div>
                <div className="flex justify-between text-xs">
                  <span>Seed:</span> <span className="font-mono">42</span>
                </div>
                <div className="flex justify-between text-xs">
                  <span>Clock:</span> <span className="font-mono">Single Authority</span>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Runs List */}
        <div className="lg:col-span-2">
          <div className="bg-white p-6 rounded-lg shadow border border-slate-200">
            <div className="flex justify-between items-center mb-4">
              <h2 className="text-lg font-bold">Simulation Runs</h2>
              <button
                onClick={() => {
                  listSimulations().then((r) => setSimulations(r.data));
                }}
                className="text-xs text-blue-600 hover:text-blue-800"
              >
                <RefreshCw className="w-3 h-3 mr-1" /> Refresh
              </button>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left">
                <thead>
                  <tr className="border-b border-slate-200">
                    <th className="px-4 py-3 text-sm font-semibold text-slate-600">Run ID</th>
                    <th className="px-4 py-3 text-sm font-semibold text-slate-600">Status</th>
                    <th className="px-4 py-3 text-sm font-semibold text-slate-600">End Time</th>
                    <th className="px-4 py-3 text-sm font-semibold text-slate-600">Events</th>
                    <th className="px-4 py-3 text-sm font-semibold text-slate-600">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {simulations.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                        No simulation runs yet
                      </td>
                    </tr>
                  ) : (
                    simulations.map((run) => (
                      <tr
                        key={run.run_id}
                        className={`border-b border-slate-100 hover:bg-slate-50 cursor-pointer ${
                          selectedRunId === run.run_id
                            ? 'bg-blue-50'
                            : ''
                        }`}
                        onClick={() => handleSelectRun(run.run_id)}
                      >
                        <td className="px-4 py-3 font-mono text-sm">{run.run_id}</td>
                        <td className="px-4 py-3">
                          <span
                            className={`px-2 py-1 rounded-full text-xs ${
                              run.status === 'completed'
                                ? 'bg-green-100 text-green-700'
                                : run.status === 'failed'
                                ? 'bg-red-100 text-red-700'
                                : 'bg-blue-100 text-blue-700'
                            }`}
                          >
                            {run.status}
                          </span>
                        </td>
                        <td className="px-4 py-3">
                          {run.simulation_end_time?.toFixed(0)}s
                        </td>
                        <td className="px-4 py-3">{run.events_processed}</td>
                        <td className="px-4 py-3">
                          {selectedRunId === run.run_id ? (
                            <span className="text-xs text-blue-600">Selected</span>
                          ) : (
                            <span className="text-xs text-slate-400">View</span>
                          )}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>

      {/* Run Detail */}
      {selectedRunId && runDetail && (
        <div className="mt-8 bg-white p-6 rounded-lg shadow border border-slate-200">
          <div className="flex justify-between items-center mb-4">
            <h2 className="text-lg font-bold">Run Details</h2>
            <button
              onClick={() => {
                setSelectedRunId('');
                setRunDetail(null);
              }}
              className="text-xs text-slate-500 hover:text-slate-900"
            >
              Close
            </button>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="space-y-3">
              <h3 className="text-sm font-semibold text-slate-600 uppercase tracking-wider">Run Information</h3>
              <div className="space-y-2 text-sm">
                <div className="flex justify-between">
                  <span className="text-slate-500">Run ID</span>
                  <span className="font-mono">{runDetail.run_id || selectedRunId}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Status</span>
                  <span
                    className={`font-medium ${
                      runDetail.status === 'completed'
                        ? 'text-green-600'
                        : runDetail.status === 'failed'
                        ? 'text-red-600'
                        : 'text-blue-600'
                    }`}
                  >
                    {runDetail.status}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Events Processed</span>
                  <span className="font-mono">{runDetail.events_processed}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Simulation End Time</span>
                  <span className="font-mono">{runDetail.simulation_end_time}s</span>
                </div>
              </div>
            </div>
            <div className="space-y-3">
              <h3 className="text-sm font-semibold text-slate-600 uppercase tracking-wider">Manifest Hash</h3>
              <div className="bg-slate-100 p-3 rounded-lg font-mono text-xs break-all">
                {runDetail.manifest_hash}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
