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
import type { SimulationDetail } from '../types';
import { PageHeader } from './ui/PageHeader';
import { ErrorState } from './ui/ErrorState';
import { LoadingSkeleton } from './ui/LoadingSkeleton';

function getErrorMessage(error: unknown): string | null {
  if (!error) return null;
  const candidate = error as {
    response?: { data?: { detail?: string } };
    message?: string;
  };
  return (
    candidate.response?.data?.detail ??
    candidate.message ??
    (typeof error === 'string' ? error : null)
  );
}

export function SimulationView() {
  const {
    data: simulations = [],
    isLoading: simulationsLoading,
    error: simulationsError,
    refetch: refetchSimulations,
  } = useSimulations();
  const [selectedRunId, setSelectedRunId] = useState<string>('');
  const {
    data: runDetail,
    isLoading: detailLoading,
    error: detailError,
    refetch: refetchDetail,
  } = useSimulation(selectedRunId);
  const runSimulationMutation = useRunSimulation();

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const simulationsErrorText = getErrorMessage(simulationsError);
  const detailErrorText = getErrorMessage(detailError);

  const handleRunSimulation = async () => {
    setError(null);
    setLoading(true);
    try {
      const res = await runSimulationMutation.mutateAsync({
        horizon_seconds: 3600,
        macro_step_seconds: 300,
        seed: 42,
      });
      setSelectedRunId(res.run_id);
    } catch (err) {
      setError(
        getErrorMessage(err) ?? 'Failed to run simulation. Please try again.'
      );
    } finally {
      setLoading(false);
    }
  };

  const handleSelectRun = (runId: string) => {
    setSelectedRunId(runId);
  };

  if (simulationsLoading && simulations.length === 0 && !selectedRunId) {
    return (
      <div className="page p-6 md:p-8">
        <PageHeader
          title="Simulation Control"
          subtitle="Execute co-simulation runs and inspect results. The coordinator acts as the single time authority for all coupled domains."
        />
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
      <PageHeader
        title="Simulation Control"
        subtitle="Execute co-simulation runs and inspect results. The coordinator acts as the single time authority for all coupled domains."
        onRefresh={() => refetchSimulations()}
      />

      {error && (
        <div className="mb-4">
          <ErrorState title="Simulation error" description={error} />
        </div>
      )}

      {simulationsErrorText && (
        <div className="mb-4">
          <ErrorState
            title="Unable to load simulation runs"
            description={simulationsErrorText}
            onRetry={() => refetchSimulations()}
          />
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
                Execute a co-simulation run with the coordinator. The coordinator acts as the single time authority for all coupled domains.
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
                      <th>Manifest Hash</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {simulations.length === 0 ? (
                      <tr>
                        <td colSpan={4} className="px-4 py-8 text-center text-slate-500">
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
                          <td className="px-4 py-3 font-mono text-xs">
                            {run.manifest_hash}
                          </td>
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
      {selectedRunId && (
        <div className="mt-8 card">
          <div className="card-header flex justify-between items-center mb-4">
            <h2 className="card-title">Run Details</h2>
            <button
              onClick={() => setSelectedRunId('')}
              className="text-xs text-slate-500 hover:text-slate-900"
            >
              Close
            </button>
          </div>
          <div className="card-body">
            {detailLoading ? (
              <div className="space-y-3" role="status" aria-label="Loading run details">
                <LoadingSkeleton width="40%" />
                <LoadingSkeleton width="70%" />
                <LoadingSkeleton height="160px" />
              </div>
            ) : detailErrorText ? (
              <ErrorState
                title="Unable to load run details"
                description={detailErrorText}
                onRetry={() => refetchDetail()}
              />
            ) : runDetail ? (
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
                      <span className="text-slate-500">
                        Dependency Evaluations
                      </span>
                      <span className="font-mono">
                        {runDetail.dependency_evaluations}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-500">
                        Reduced-availability Ports
                      </span>
                      <span className="font-mono">
                        {Object.keys(runDetail.port_availability).length}
                      </span>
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
                <div className="space-y-3">
                  <h3 className="text-sm font-semibold text-slate-600 uppercase tracking-wider">
                    Experiment Provenance
                  </h3>
                  <div className="bg-slate-100 p-3 rounded-lg font-mono text-xs break-all max-h-64 overflow-y-auto">
                    {JSON.stringify(runDetail.manifest, null, 2) || 'No manifest data available'}
                  </div>
                </div>
              </div>
            ) : null}
          </div>
        </div>
      )}
    </div>
  );
}

function runMetricsOption(runDetail: SimulationDetail): any {
  return {
    title: {
      text: 'Simulation Run Metrics',
      left: 'center',
      textStyle: { fontSize: 14, fontWeight: 600 },
    },
    tooltip: { trigger: 'axis' },
    xAxis: {
      type: 'category',
      data: ['Dependency Evaluations', 'Simulation End Time (s)'],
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
            value: runDetail.dependency_evaluations,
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

export default SimulationView;
