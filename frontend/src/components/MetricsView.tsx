import { useMemo, useState } from 'react';
import { Play, Activity, RefreshCw } from 'lucide-react';
import ReactECharts from 'echarts-for-react';
import 'echarts/lib/chart/line';
import 'echarts/lib/chart/bar';
import 'echarts/lib/component/tooltip';
import 'echarts/lib/component/title';
import 'echarts/lib/component/legend';
import {
  useSimulations,
  useSimulationDetail,
  useComputeResilience,
  useComputeDeficit,
  useComputeT90,
} from '../services/query';
import type { ServiceCurveData } from '../types';
import { PageHeader } from './ui/PageHeader';
import { SectionHeader } from './ui/SectionHeader';
import { EmptyState } from './ui/EmptyState';
import { ErrorState } from './ui/ErrorState';

interface ComputedMetric {
  service_id: string;
  domain: string;
  metric_type: string;
  resilience_score?: number;
  t90_seconds?: number;
  cumulative_deficit?: number;
  recovered?: boolean;
}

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

// Domain colors consistent with the design system (FRONTEND_DOCS.md).
// Used for chart marks (lines, bars, areas). Text labels use DOMAIN_TEXT_COLORS
// for sufficient contrast against white backgrounds.
const DOMAIN_COLORS: Record<string, string> = {
  power: '#d97706',
  water: '#0ea5e9',
  transport: '#0891b2',
  facility: '#b45309',
};

// Darker, contrast-safe variants for domain name text (WCAG AA >= 4.5:1 on white).
const DOMAIN_TEXT_COLORS: Record<string, string> = {
  power: '#b45309',
  water: '#0369a1',
  transport: '#0e7490',
  facility: '#92400e',
};

export function MetricsView() {
  const [selectedRunId, setSelectedRunId] = useState<string>('');
  const [baselineAvailability, setBaselineAvailability] = useState<number>(1);
  const [computedMetrics, setComputedMetrics] = useState<ComputedMetric[]>([]);
  const [computeError, setComputeError] = useState<string | null>(null);

  const {
    data: simulations = [],
    isLoading: simulationsLoading,
    error: simulationsError,
    refetch: refetchSimulations,
  } = useSimulations();

  const {
    data: simulationDetail,
    isLoading: detailLoading,
    error: detailError,
    refetch: refetchDetail,
  } = useSimulationDetail(selectedRunId);

  const computeResilienceMutation = useComputeResilience();
  const computeDeficitMutation = useComputeDeficit();
  const computeT90Mutation = useComputeT90();

  const loading = simulationsLoading || detailLoading;
  const simulationsErrorText = getErrorMessage(simulationsError);
  const detailErrorText = getErrorMessage(detailError);

  // Extract service curve data per domain from the run manifest's
  // service_history. Each entry is { simulation_time, services: {adapter: availability} }.
  // This is direct simulation output — never fabricated sample data.
  const serviceCurves = useMemo((): ServiceCurveData[] => {
    if (!simulationDetail?.service_history?.length) return [];

    const horizon =
      simulationDetail.simulation_end_time ||
      simulationDetail.service_history[
        simulationDetail.service_history.length - 1
      ].simulation_time;

    const pointsByDomain: Record<string, { time: number; availability: number }[]> =
      {};

    for (const entry of simulationDetail.service_history) {
      for (const [domain, availability] of Object.entries(entry.services)) {
        if (!pointsByDomain[domain]) pointsByDomain[domain] = [];
        pointsByDomain[domain].push({
          time: entry.simulation_time,
          availability: availability as number,
        });
      }
    }

    return Object.entries(pointsByDomain).map(([domain, points]) => ({
      service_id: `service:${domain}`,
      domain,
      points,
      horizon_seconds: horizon,
      baseline_availability: baselineAvailability,
    }));
  }, [simulationDetail, baselineAvailability]);

  const handleComputeAll = async () => {
    setComputeError(null);
    const results: ComputedMetric[] = [];

    for (const curve of serviceCurves) {
      try {
        const [resilience, deficit, t90] = await Promise.all([
          computeResilienceMutation.mutateAsync(curve),
          computeDeficitMutation.mutateAsync(curve),
          computeT90Mutation.mutateAsync({
            data: curve,
            threshold_fraction: 0.9,
            dwell_seconds: 0,
          }),
        ]);

        results.push({
          service_id: curve.service_id,
          domain: curve.domain,
          metric_type: 'resilience',
          resilience_score: resilience.resilience_score as number,
        });
        results.push({
          service_id: curve.service_id,
          domain: curve.domain,
          metric_type: 'deficit',
          cumulative_deficit: (deficit as any).cumulative_deficit as number,
        });
        results.push({
          service_id: curve.service_id,
          domain: curve.domain,
          metric_type: 't90',
          t90_seconds:
            (t90 as any).t90_seconds !== null
              ? ((t90 as any).t90_seconds as number)
              : undefined,
          recovered: (t90 as any).recovered as boolean,
        });
      } catch (err: any) {
        setComputeError(
          err.response?.data?.detail ||
            `Failed to compute metrics for ${curve.domain}.`
        );
        return;
      }
    }

    setComputedMetrics(results);
  };

  const isComputing =
    computeResilienceMutation.isPending ||
    computeDeficitMutation.isPending ||
    computeT90Mutation.isPending;

  // Build ECharts options for the service trajectory chart (one line per domain).
  const serviceTrajectoryOption = useMemo(() => {
    if (!serviceCurves.length) return {};

    const domainOrder = ['power', 'water', 'transport', 'facility'];
    const sortedDomains = [...serviceCurves]
      .map((c) => c.domain)
      .filter((d, i, arr) => arr.indexOf(d) === i)
      .sort((a, b) => domainOrder.indexOf(a) - domainOrder.indexOf(b));

    return {
      title: {
        text: 'Domain Service Trajectories',
        subtext: 'Service availability over simulation time (real run data)',
        left: 'center',
        textStyle: { fontSize: 14, fontWeight: 600 },
      },
      tooltip: { trigger: 'axis' },
      legend: {
        data: sortedDomains,
        top: 30,
      },
      xAxis: {
        type: 'value',
        name: 'Time (seconds)',
        axisLabel: { fontSize: 12 },
        min: 0,
      },
      yAxis: {
        type: 'value',
        name: 'Availability (fraction)',
        min: 0,
        max: 1,
        axisLabel: { fontSize: 12 },
      },
      grid: {
        left: '8%',
        right: '8%',
        bottom: '15%',
        top: 70,
      },
      series: sortedDomains.map((domain) => {
        const curve = serviceCurves.find((c) => c.domain === domain);
        return {
          name: domain,
          type: 'line',
          data: curve
            ? curve.points.map((p) => [p.time, p.availability])
            : [],
          lineStyle: { color: DOMAIN_COLORS[domain] || '#64748b', width: 2 },
          itemStyle: { color: DOMAIN_COLORS[domain] || '#64748b' },
          areaStyle: {
            color: `${DOMAIN_COLORS[domain] || '#64748b'}22`,
          },
          smooth: false,
        };
      }),
    };
  }, [serviceCurves]);

  const resilienceChartOption = useMemo(() => buildResilienceChartOption(computedMetrics), [computedMetrics]);
  const deficitChartOption = useMemo(() => buildDeficitChartOption(computedMetrics), [computedMetrics]);

  if (loading && simulations.length === 0 && !selectedRunId) {
    return (
      <div className="page p-6 md:p-8">
        <PageHeader
          title="Metrics & Resilience"
          subtitle="Compute and analyze resilience metrics from real simulation run data."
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

  // A failed request is not the same as an empty run list.
  if (simulationsErrorText && simulations.length === 0) {
    return (
      <div className="page p-6 md:p-8">
        <PageHeader
          title="Metrics & Resilience"
          subtitle="Simulation runs could not be loaded."
        />
        <ErrorState
          title="Unable to load simulation runs"
          description={simulationsErrorText}
          onRetry={() => refetchSimulations()}
        />
      </div>
    );
  }

  // No runs exist yet — direct the user to run a simulation first.
  if (simulations.length === 0 && !selectedRunId) {
    return (
      <div className="page p-6 md:p-8 max-w-2xl mx-auto">
        <PageHeader
          title="Metrics & Resilience"
          subtitle="Resilience metrics are computed from real simulation run data. No runs are available yet."
        />
        <EmptyState
          icon={<Play className="w-8 h-8 text-slate-400" />}
          title="No simulation runs"
          description={
            'Run a co-simulation first. Metrics (resilience score, service deficit, ' +
            'T90 verified service restoration timing) are computed from the service ' +
            'history recorded during each run.'
          }
          action={
            <button
              onClick={() => refetchSimulations()}
              className="btn btn-primary"
            >
              <Play aria-hidden="true" className="w-4 h-4 mr-2" />
              Run Simulation
            </button>
          }
        />
      </div>
    );
  }

  if (selectedRunId && detailErrorText) {
    return (
      <div className="page p-6 md:p-8">
        <PageHeader
          title="Metrics & Resilience"
          subtitle={`Run ${selectedRunId} details could not be loaded.`}
        />
        <ErrorState
          title="Unable to load run details"
          description={detailErrorText}
          onRetry={() => refetchDetail()}
        />
      </div>
    );
  }

  if (selectedRunId && detailLoading && !simulationDetail) {
    return (
      <div className="page p-6 md:p-8">
        <PageHeader
          title="Metrics & Resilience"
          subtitle={`Loading details for run ${selectedRunId}…`}
        />
        <div className="flex items-center justify-center h-[400px]">
          <div className="flex items-center gap-2 text-slate-500">
            <RefreshCw aria-hidden="true" className="w-5 h-5 animate-spin" />
            Loading run details…
          </div>
        </div>
      </div>
    );
  }

  // A run is selected but has no service history data.
  if (selectedRunId && !simulationDetail?.service_history?.length) {
    return (
      <div className="page p-6 md:p-8">
        <PageHeader
          title="Metrics & Resilience"
          subtitle={`Run ${selectedRunId} — no service availability data was recorded.`}
        />
        <EmptyState
          icon={<Activity className="w-8 h-8 text-slate-400" />}
          title="No service data recorded"
          description={
            `Simulation run ${selectedRunId} completed without recording domain service availability. ` +
            'Metrics cannot be computed without real service curve data.'
          }
        />
      </div>
    );
  }

  return (
    <div className="page p-6 md:p-8">
      <PageHeader
        title="Metrics & Resilience"
        subtitle={
          selectedRunId
            ? `Run ${selectedRunId} — resilience metrics computed from recorded service availability.`
            : 'Select a simulation run to compute resilience metrics from its recorded service history.'
        }
        onRefresh={() => refetchSimulations()}
      />

      {/* Run selector + compute controls */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-1">
          <div className="card">
            <div className="card-header">
              <h2 className="card-title">Simulation Run</h2>
            </div>
            <div className="card-body space-y-4">
              <label htmlFor="metrics-run-select" className="form-label">
                Select run
              </label>
              <select
                id="metrics-run-select"
                value={selectedRunId}
                onChange={(e) => {
                  setSelectedRunId(e.target.value);
                  setComputedMetrics([]);
                }}
                className="form-select w-full"
                disabled={loading}
              >
                <option value="">— Select a run —</option>
                {simulations.map((s) => (
                  <option key={s.run_id} value={s.run_id}>
                    {s.run_id} ({s.status})
                  </option>
                ))}
              </select>

              {selectedRunId && simulationDetail && (
                <div className="space-y-2">
                  <p className="text-xs font-semibold text-slate-500 uppercase">
                    Run info
                  </p>
                  <div className="text-sm text-slate-600 space-y-1">
                    <div className="flex justify-between">
                      <span>Status:</span>
                      <span className="font-mono">{simulationDetail.status}</span>
                    </div>
                    <div className="flex justify-between">
                      <span>End time:</span>
                      <span className="font-mono">
                        {simulationDetail.simulation_end_time.toFixed(0)}s
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span>Service points:</span>
                      <span className="font-mono">
                        {simulationDetail.service_history.length}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span>Domains:</span>
                      <span className="font-mono">
                        {[
                          ...new Set(
                            simulationDetail.service_history.flatMap((e) =>
                              Object.keys(e.services)
                            )
                          ),
                        ].length}
                      </span>
                    </div>
                  </div>
                </div>
              )}

              <div className="form-field">
                <label htmlFor="metrics-baseline-availability" className="form-label">
                  Baseline availability
                </label>
                <input
                  id="metrics-baseline-availability"
                  type="number"
                  value={baselineAvailability}
                  onChange={(e) =>
                    setBaselineAvailability(parseFloat(e.target.value))
                  }
                  min="0"
                  max="1"
                  step="0.1"
                  className="form-input"
                  disabled={!selectedRunId}
                />
              </div>

              <button
                onClick={handleComputeAll}
                disabled={
                  isComputing ||
                  !selectedRunId ||
                  !serviceCurves.length ||
                  computeResilienceMutation.isPending ||
                  computeDeficitMutation.isPending ||
                  computeT90Mutation.isPending
                }
                className="btn btn-primary w-full"
              >
                {isComputing ? (
                  <>
                    <RefreshCw aria-hidden="true" className="w-4 h-4 animate-spin" />
                    Computing…
                  </>
                ) : (
                  <>
                    <Play aria-hidden="true" className="w-4 h-4" />
                    Compute Metrics
                  </>
                )}
              </button>

              {computeError && (
                <div className="mt-2 p-3 bg-red-50 border border-red-200 rounded-lg text-sm text-red-800">
                  {computeError}
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Results panel */}
        <div className="lg:col-span-2">
          <SectionHeader
            title="Computed Metrics"
            subtitle="Resilience, deficit, and T90 verified service restoration timing computed from real service curves."
            action={
              <button
                onClick={() => setComputedMetrics([])}
                className="text-xs text-slate-500 hover:text-slate-900"
              >
                Clear Results
              </button>
            }
          />

          {computedMetrics.length === 0 && selectedRunId && !isComputing ? (
            <div className="bg-white p-6 rounded-lg shadow border border-slate-200 text-center">
              <p className="text-slate-500 text-sm">
                Click &ldquo;Compute Metrics&rdquo; to calculate resilience,
                deficit, and T90 verified service restoration timing from this
                run&rsquo;s service curves.
              </p>
            </div>
          ) : (
            <div className="bg-white rounded-lg shadow border border-slate-200 overflow-hidden">
              <table className="w-full text-left">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50">
                    <th className="px-4 py-3 text-sm font-semibold text-slate-600" scope="col">
                      Service
                    </th>
                    <th className="px-4 py-3 text-sm font-semibold text-slate-600" scope="col">
                      Domain
                    </th>
                    <th className="px-4 py-3 text-sm font-semibold text-slate-600" scope="col">
                      Type
                    </th>
                    <th className="px-4 py-3 text-sm font-semibold text-slate-600" scope="col">
                      Result
                    </th>
                    <th className="px-4 py-3 text-sm font-semibold text-slate-600 text-right" scope="col">
                      Status
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {computedMetrics.map((m) => {
                    const isResilience = m.metric_type === 'resilience';
                    const isDeficit = m.metric_type === 'deficit';
                    const isT90 = m.metric_type === 't90';
                    return (
                      <tr
                        key={`${m.service_id}-${m.metric_type}`}
                        className="border-b border-slate-100"
                      >
                        <td className="px-4 py-3 font-mono text-sm">
                          {m.service_id}
                        </td>
                        <td className="px-4 py-3 text-sm text-slate-600">
                          <span
                            className="font-medium capitalize"
                            style={{ color: DOMAIN_TEXT_COLORS[m.domain] || '#475569' }}
                          >
                            {m.domain}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-sm text-slate-600">
                          {isResilience
                            ? 'Resilience Score'
                            : isDeficit
                              ? 'Cumulative Deficit'
                              : 'T90 Verified Service Restoration'}
                        </td>
                        <td className="px-4 py-3 text-sm font-mono">
                          {isResilience
                            ? (m.resilience_score ?? 0).toFixed(3)
                            : isDeficit
                            ? (m.cumulative_deficit ?? 0).toFixed(2) +
                              ' service-seconds'
                            : m.t90_seconds !== undefined
                            ? m.t90_seconds.toFixed(1) + ' s'
                            : 'not recovered'}
                        </td>
                        <td className="px-4 py-3 text-sm text-right">
                          {isT90 && m.recovered === false ? (
                            <span className="text-amber-600 font-medium">
                              Not recovered
                            </span>
                          ) : (
                            <span className="text-green-600 font-medium">OK</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {/* Key metric cards */}
          <div className="mt-6 grid grid-cols-1 md:grid-cols-3 gap-4">
            {['power', 'water', 'transport'].map((domain) => {
              const domainMetrics = computedMetrics.filter(
                (m) => m.domain === domain
              );
              const resilience = domainMetrics.find(
                (m) => m.metric_type === 'resilience'
              );
              const t90 = domainMetrics.find((m) => m.metric_type === 't90');
              const deficit = domainMetrics.find(
                (m) => m.metric_type === 'deficit'
              );
              const hasData = domainMetrics.length > 0;
              return (
                <div
                  key={domain}
                  className="bg-white p-6 rounded-lg shadow border border-slate-200"
                >
                  <div className="flex items-center gap-3">
                    <div className={`p-2 rounded-lg flex-shrink-0`}>
                      {hasData ? (
                        <span className="text-slate-500">{domain.charAt(0).toUpperCase() + domain.slice(1)}</span>
                      ) : (
                        <Activity className="w-5 h-5 text-slate-400" />
                      )}
                    </div>
                    <div>
                      <p className="text-xs text-slate-500 uppercase">
                        {domain.charAt(0).toUpperCase() + domain.slice(1)}
                      </p>
                      <p className="text-2xl font-bold font-mono">
                        {hasData
                          ? resilience?.resilience_score !== undefined
                            ? (resilience.resilience_score * 100).toFixed(1) + '%'
                            : '—'
                          : '—'}
                      </p>
                      <p className="text-xs text-slate-400">
                        resilience score
                      </p>
                    </div>
                  </div>
                  <div className="mt-4 grid grid-cols-2 gap-2">
                    {hasData ? (
                      <>
                        <div className="p-3 bg-slate-50 rounded-lg border border-slate-100">
                          <p className="text-xs text-slate-500">
                            T90 Verified Restoration
                          </p>
                          <p className="text-sm font-mono text-slate-600">
                            {t90?.t90_seconds !== undefined
                              ? t90.t90_seconds.toFixed(0) + ' s'
                              : 'n/a'}
                          </p>
                        </div>
                        <div className="p-3 bg-slate-50 rounded-lg border border-slate-100">
                          <p className="text-xs text-slate-500">Deficit</p>
                          <p className="text-sm font-mono text-slate-600">
                            {deficit?.cumulative_deficit !== undefined
                              ? deficit.cumulative_deficit.toFixed(0) +
                                ' s·unit'
                              : 'n/a'}
                          </p>
                        </div>
                      </>
                    ) : (
                      <>
                        <div className="p-3 bg-slate-50 rounded-lg border border-slate-100 text-center">
                          <p className="text-xs text-slate-400">No data</p>
                        </div>
                        <div className="p-3 bg-slate-50 rounded-lg border border-slate-100 text-center">
                          <p className="text-xs text-slate-400">No data</p>
                        </div>
                      </>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Service trajectory chart */}
      <SectionHeader
        title="Service Trajectories"
        subtitle="Domain service availability over simulation time (real run data)"
      />
      <div className="card h-[420px]">
        {serviceCurves.length === 0 ? (
          <div className="h-full flex items-center justify-center text-slate-400 text-sm">
            Select a simulation run with recorded service data to view trajectories.
          </div>
        ) : (
          <ReactECharts
            option={serviceTrajectoryOption}
            style={{ height: '100%', width: '100%' }}
          />
        )}
      </div>

      {/* Resilience and deficit charts */}
      {computedMetrics.length > 0 && (
        <>
          <SectionHeader
            title="Resilience & Deficit by Domain"
            subtitle="Computed metrics from real service curves (resilience score, cumulative deficit)"
          />
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="card h-[320px]">
              <ReactECharts
                option={resilienceChartOption}
                style={{ height: '100%', width: '100%' }}
              />
            </div>
            <div className="card h-[320px]">
              <ReactECharts
                option={deficitChartOption}
                style={{ height: '100%', width: '100%' }}
              />
            </div>
          </div>
        </>
      )}
    </div>
  );
}

function buildResilienceChartOption(metrics: ComputedMetric[]): any {
  const domainMetrics = metrics.filter((m) => m.metric_type === 'resilience');
  return {
    title: {
      text: 'Resilience Score by Domain',
      left: 'center',
      textStyle: { fontSize: 14, fontWeight: 600 },
    },
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      formatter: '{b}: {c}',
    },
    xAxis: {
      type: 'category',
      data: domainMetrics.map((m) => m.domain.charAt(0).toUpperCase() + m.domain.slice(1)),
      axisLabel: { fontSize: 12 },
    },
    yAxis: {
      type: 'value',
      name: 'Resilience Score (0–1)',
      min: 0,
      max: 1,
      axisLabel: { fontSize: 12, formatter: '{value}' },
    },
    grid: { left: '8%', right: '8%', bottom: '15%', top: 50 },
    series: [
      {
        name: 'Resilience Score',
        type: 'bar',
        data: domainMetrics.map((m) => m.resilience_score ?? 0),
        itemStyle: {
          color: (params: any) => {
            const domain = domainMetrics[params.dataIndex]?.domain;
            return DOMAIN_COLORS[domain] || '#64748b';
          },
        },
        barWidth: '40%',
        label: { show: true, position: 'top', fontSize: 12, formatter: '{c}' },
      },
    ],
  };
}

function buildDeficitChartOption(metrics: ComputedMetric[]): any {
  const domainMetrics = metrics.filter((m) => m.metric_type === 'deficit');
  return {
    title: {
      text: 'Cumulative Service Deficit by Domain',
      left: 'center',
      textStyle: { fontSize: 14, fontWeight: 600 },
    },
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      formatter: '{b}: {c} service-seconds',
    },
    xAxis: {
      type: 'category',
      data: domainMetrics.map((m) => m.domain.charAt(0).toUpperCase() + m.domain.slice(1)),
      axisLabel: { fontSize: 12 },
    },
    yAxis: {
      type: 'value',
      name: 'Cumulative Deficit (service-seconds)',
      axisLabel: { fontSize: 12 },
    },
    grid: { left: '8%', right: '8%', bottom: '15%', top: 50 },
    series: [
      {
        name: 'Cumulative Deficit',
        type: 'bar',
        data: domainMetrics.map((m) => m.cumulative_deficit ?? 0),
        itemStyle: {
          color: (params: any) => {
            const domain = domainMetrics[params.dataIndex]?.domain;
            return DOMAIN_COLORS[domain] || '#64748b';
          },
        },
        barWidth: '40%',
        label: { show: true, position: 'top', fontSize: 12, formatter: '{c}' },
      },
    ],
  };
}

export default MetricsView;
