import { useState } from 'react';
import { Play, RefreshCw } from 'lucide-react';
import ReactECharts from 'echarts-for-react';
import 'echarts/lib/chart/bar';
import 'echarts/lib/component/tooltip';
import 'echarts/lib/component/title';
import {
  useRunSimulation,
  useSimulation,
  useSimulations,
} from '../services/query';

export function SimulationView() {
  const {
    data: simulations = [],
    refetch: refetchSimulations,
  } = useSimulations();
  const [selectedRunId, setSelectedRunId] = useState<string>('');
  const { data: runDetail } = useSimulation(selectedRunId);
  const runSimulationMutation = useRunSimulation();

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleRunSimulation = async () => {
    setError(null);
    setLoading(true);
    try {
      const res = await runSimulationMutation.mutateAsync({
        horizon_seconds: 3600,
        macro_step_seconds: 300,
        seed: 42,
      });
      const runId = res.run_id;
      setSelectedRunId(runId);
    } catch (err: any) {
      setError(
        err.response?.data?.detail || 'Failed to run simulation. Please try again.'
      );
    } finally {
      setLoading(false);
    }
  };

  const handleSelectRun = (runId: string) => {
    setSelectedRunId(runId);
  };

  if (loading && simulations.length === 0 && !selectedRunId) {
    return (
      <div className="page p-6 md:p-8">
        <div className="page-header">
          <div className="page-header-content">
            <h1 className="page-title">Simulation Control</h1>
            <p className="page-subtitle">
              Execute co-simulation runs and inspect results. The coordinator
              acts as the single time authority for all coupled domains
              (ADR-004).
            </p>
          </div>
        </div>
        <div className="flex items-center justify-center h-[400px]">
          <div className="flex items-center gap-2 text-slate-500">
            <RefreshCw aria-hidden="true" className="w-5 h-5 animate-spin" />
            Loading simulations…
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="page p-6 md:p-8">
      <div className="page-header">
        <div className="page-header-content">
          <h1 className="page-title">Simulation Control</h1>
          <p className="page-subtitle">
            Execute co-simulation runs and inspect results. The coordinator
            acts as the single time authority for all coupled domains
            (ADR-004).
          </p>
        </div>
        <div className="page-actions">
          <button
            onClick={() => refetchSimulations()}
            className="btn btn-ghost btn-sm"
            aria-label="Refresh simulations"
          >
            <RefreshCw aria-hidden="true" className="w-4 h-4" /> Refresh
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
              <p className="alert-title">Simulation error</p>
              <p className="alert-desc">{error}</p>
            </div>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Run Control */}
        <div className="lg:col-span-1">
          <div className="card">
            <div className="card-header">
              <h2 className="card-title">Run Simulation</h2>
            </div>
            <div className="card-body">
              <p className="text-sm text-slate-600 mb-4">
                Start a co-simulation run with the coordinator. The coordinator
                acts as the single time authority (ADR-004).
              </p>
              <button
                onClick={handleRunSimulation}
                disabled={loading || runSimulationMutation.isPending}
                className="w-full px-4 py-3 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50 flex items-center justify-center gap-2"
              >
                {loading || runSimulationMutation.isPending ? (
                  <>
                    <RefreshCw aria-hidden="true" className="w-4 h-4 animate-spin" />
                    Running…
                  </>
                ) : (
                  <>
                    <Play aria-hidden="true" className="w-4 h-4" />
                    Run Simulation
                  </>
                )}
              </button>
              <div className="mt-4 p-3 bg-slate-50 rounded-lg border border-slate-200">
                <p className="text-xs font-semibold text-slate-600 mb-2">
                  Configuration
                </p>
                <div className="space-y-1">
                  <div className="flex justify-between text-xs">
                    <span>Horizon:</span>
                    <span className="font-mono">3600s</span>
                  </div>
                  <div className="flex justify-between text-xs">
                    <span>Macro Step:</span>
                    <span className="font-mono">300s</span>
                  </div>
                  <div className="flex justify-between text-xs">
                    <span>Seed:</span>
                    <span className="font-mono">42</span>
                  </div>
                  <div className="flex justify-between text-xs">
                    <span>Clock:</span>
                    <span className="font-mono">Single Authority</span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Runs List */}
        <div className="lg:col-span-2">
          <div className="card">
            <div className="card-header flex items-center justify-between">
              <h2 className="card-title">Simulation Runs</h2>
              <button
                onClick={() => refetchSimulations()}
                className="text-xs text-primary-600 hover:text-primary-700 flex items-center gap-1"
              >
                <RefreshCw aria-hidden="true" className="w-3 h-3" /> Refresh
              </button>
            </div>
            <div className="card-body">
              <div className="table-wrapper">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Run ID</th>
                      <th>Status</th>
                      <th>End Time</th>
                      <th>Events</th>
                      <th>Actions</th>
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
                            selectedRunId === run.run_id ? 'bg-blue-50' : ''
                          }`}
                          onClick={() => handleSelectRun(run.run_id)}
                        >
                          <td className="px-4 py-3 font-mono text-sm">
                            {run.run_id}
                          </td>
                          <td className="px-4 py-3">
                            <span
                              className={`px-2 py-1 rounded-full text-xs ${
                                run.status === 'completed'
                                  ? 'bg-green-50 text-green-700 border-green-200'
                                  : run.status === 'failed'
                                    ? 'bg-red-50 text-red-700 border-red-200'
                                    : 'bg-blue-50 text-blue-700 border-blue-200'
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
                              <span className="text-xs text-blue-600">
                                Selected
                              </span>
                            ) : (
                              <span className="text-xs text-slate-400">
                                View
                              </span>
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
      </div>

      {/* Run Detail */}
      {selectedRunId && runDetail && (
        <div className="mt-8 card">
          <div className="card-header flex justify-between items-center mb-4">
            <h2 className="card-title">Run Details</h2>
            <button
              onClick={() => {
                setSelectedRunId('');
              }}
              className="text-xs text-slate-500 hover:text-slate-900"
            >
              Close
            </button>
          </div>
          <div className="card-body">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              <div className="space-y-3">
                <h3 className="text-sm font-semibold text-slate-600 uppercase tracking-wider">
                  Run Information
                </h3>
                <div className="space-y-2 text-sm">
                  <div className="flex justify-between">
                    <span className="text-slate-500">Run ID</span>
                    <span className="font-mono">
                      {runDetail.run_id || selectedRunId}
                    </span>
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
                    <span className="font-mono">
                      {runDetail.simulation_end_time}s
                    </span>
                  </div>
                </div>
              </div>
              <div className="space-y-3">
                <h3 className="text-sm font-semibold text-slate-600 uppercase tracking-wider">
                  Manifest Hash
                </h3>
                <div className="bg-slate-100 p-3 rounded-lg font-mono text-xs break-all">
                  {runDetail.manifest_hash}
                </div>
              </div>
              <div className="space-y-3">
                <h3 className="text-sm font-semibold text-slate-600 uppercase tracking-wider">
                  Run Metrics
                </h3>
                <div className="h-64 w-full">
                  <ReactECharts
                    option={runMetricsOption(runDetail)}
                    style={{ height: '200px', width: '100%' }}
                  />
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function runMetricsOption(runDetail: any): any {
  return {
    title: {
      text: 'Simulation Run Metrics',
      left: 'center',
      textStyle: { fontSize: 14, fontWeight: 600 },
    },
    tooltip: { trigger: 'axis' },
    xAxis: {
      type: 'category',
      data: ['Events Processed', 'Simulation End Time (s)'],
      axisLabel: { fontSize: 12 },
    },
    yAxis: {
      type: 'value',
      axisLabel: { fontSize: 12 },
    },
    series: [
      {
        name: 'Value',
        type: 'bar',
        data: [
          {
            value: runDetail.events_processed,
            itemStyle: { color: '#2563eb' },
          },
          {
            value: runDetail.simulation_end_time,
            itemStyle: { color: '#1d4ed8' },
          },
        ],
        barWidth: '40%',
        label: {
          show: true,
          position: 'top',
          fontSize: 12,
        },
      },
    ],
    grid: {
      left: '10%',
      right: '10%',
      bottom: '15%',
      top: '20%',
    },
  };
}


