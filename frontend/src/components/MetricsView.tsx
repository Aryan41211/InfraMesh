import { useState } from 'react';
import {
  Activity,
  TrendingUp,
  Target,
  RefreshCw,
  Play,
  AlertTriangle,
} from 'lucide-react';
import ReactECharts from 'echarts-for-react';
import 'echarts/lib/chart/line';
import 'echarts/lib/chart/bar';
import 'echarts/lib/component/tooltip';
import 'echarts/lib/component/title';
import 'echarts/lib/component/legend';
import {
  computeResilience,
  computeDeficit,
  computeT90,
} from '../services/api';
import { PageHeader } from './ui/PageHeader';
import { SectionHeader } from './ui/SectionHeader';
import { Button } from './ui/Button';
import { EmptyState } from './ui/EmptyState';
import { ErrorState } from './ui/ErrorState';
import { LoadingSkeleton } from './ui/LoadingSkeleton';

interface MetricResult {
  service_id: string;
  metric_type: string;
  resilience_score?: number;
  t90_seconds?: number;
  cumulative_deficit?: number;
  recovered?: boolean;
}

interface ServicePoint {
  time: number;
  availability: number;
}

export function MetricsView() {
  const [computeMode, setComputeMode] = useState<'resilience' | 'deficit' | 't90'>(
    'resilience'
  );
  const [servicePoints, setServicePoints] = useState<ServicePoint[]>([
    { time: 0, availability: 1 },
    { time: 3600, availability: 1 },
    { time: 7200, availability: 0.5 },
    { time: 10800, availability: 0.5 },
    { time: 14400, availability: 1 },
    { time: 18000, availability: 1 },
  ]);
  const [horizonSeconds, setHorizonSeconds] = useState<number>(18000);
  const [baselineAvailability, setBaselineAvailability] = useState<number>(1);
  const [results, setResults] = useState<MetricResult[]>([]);
  const [isComputing, setIsComputing] = useState(false);
  const [computeError, setComputeError] = useState<string | null>(null);
  const [computedResults, setComputedResults] = useState<MetricResult[]>([]);

  const handleAddPoint = () => {
    const lastPoint = servicePoints[servicePoints.length - 1];
    setServicePoints([
      ...servicePoints,
      { time: lastPoint.time + 3600, availability: lastPoint.availability },
    ]);
  };

  const handleRemovePoint = () => {
    if (servicePoints.length > 1) {
      setServicePoints(servicePoints.slice(0, -1));
    }
  };

  const handleUpdatePoint = (index: number, field: 'time' | 'availability', value: number) => {
    const newPoints = [...servicePoints];
    newPoints[index] = { ...newPoints[index], [field]: value };
    setServicePoints(newPoints.sort((a, b) => a.time - b.time));
  };

  const handleComputeMetric = async () => {
    setIsComputing(true);
    setComputeError(null);
    try {
      let result;
      if (computeMode === 'resilience') {
        result = await computeResilience({
          service_id: 'service:1',
          baseline_availability: baselineAvailability,
          points: servicePoints,
          horizon_seconds: horizonSeconds,
        });
      } else if (computeMode === 'deficit') {
        result = await computeDeficit({
          service_id: 'service:1',
          baseline_availability: baselineAvailability,
          points: servicePoints,
          horizon_seconds: horizonSeconds,
        });
      } else if (computeMode === 't90') {
        result = await computeT90({
          service_id: 'service:1',
          baseline_availability: baselineAvailability,
          points: servicePoints,
          threshold_fraction: 0.9,
          dwell_seconds: 0,
          horizon_seconds: horizonSeconds,
        });
      }
      setComputedResults([...computedResults, result.data]);
      setResults([...computedResults, result.data]);
    } catch (err: any) {
      setComputeError(
        err.response?.data?.detail || 'Failed to compute metric. Please try again.'
      );
    } finally {
      setIsComputing(false);
    }
  };

  const serviceCurveOption = {
    title: {
      text: 'Service Curve',
      left: 'center',
      textStyle: { fontSize: 14, fontWeight: 600 },
    },
    tooltip: { trigger: 'axis' },
    xAxis: {
      type: 'value',
      name: 'Time (seconds)',
      axisLabel: { fontSize: 12 },
    },
    yAxis: {
      type: 'value',
      name: 'Availability',
      min: 0,
      max: 1,
      axisLabel: { fontSize: 12 },
    },
    series: [
      {
        name: 'Service Availability',
        type: 'line',
        data: servicePoints.map((p) => [p.time, p.availability]),
        lineStyle: { color: '#1d4ed8', width: 2 },
        itemStyle: { color: '#1d4ed8' },
        areaStyle: { color: 'rgba(29, 78, 216, 0.1)' },
      },
    ],
    grid: {
      left: '10%',
      right: '10%',
      bottom: '15%',
      top: '20%',
    },
  };

  return (
    <div className="page p-6 md:p-8">
      <PageHeader
        title="Metrics & Resilience"
        subtitle="Compute and analyze resilience metrics from service curve data."
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left Panel: Compute Configuration */}
        <div className="lg:col-span-1">
          <div className="card">
            <div className="card-header">
              <h2 className="card-title">Compute Metric</h2>
            </div>
            <div className="card-body">
              <div className="space-y-4">
                <div>
                  <label className="form-label">Metric Type</label>
                  <select
                    value={computeMode}
                    onChange={(e) => setComputeMode(e.target.value as 'resilience' | 'deficit' | 't90')}
                    className="form-select w-full"
                  >
                    <option value="resilience">Resilience Score</option>
                    <option value="deficit">Service Deficit</option>
                    <option value="t90">T90 Recovery Time</option>
                  </select>
                </div>
                <div className="form-field">
                  <label className="form-label">Baseline Availability</label>
                  <input
                    type="number"
                    value={baselineAvailability}
                    onChange={(e) => setBaselineAvailability(parseFloat(e.target.value))}
                    min="0"
                    max="1"
                    step="0.1"
                    className="form-input"
                  />
                </div>
                <div className="form-field">
                  <label className="form-label">Horizon (seconds)</label>
                  <input
                    type="number"
                    value={horizonSeconds}
                    onChange={(e) => setHorizonSeconds(parseInt(e.target.value))}
                    min="1"
                    className="form-input"
                  />
                </div>
                <button
                  onClick={handleComputeMetric}
                  disabled={isComputing}
                  className="btn btn-primary w-full"
                >
                  {isComputing ? (
                    <>
                      <RefreshCwIcon className="w-4 h-4 animate-spin" /> Computing…
                    </>
                    ) : (
                      <>
                        <Play aria-hidden="true" className="w-4 h-4" /> Compute Metric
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
        </div>

        {/* Right Panel: Results */}
        <div className="lg:col-span-2">
          <SectionHeader title="Metric Results" action={
            <button
              onClick={() => setComputedResults([])}
              className="text-xs text-slate-500 hover:text-slate-900"
            >
              Clear Results
            </button>
          } />
          <div className="bg-white rounded-lg shadow border border-slate-200">
            <div className="flex justify-between items-center mb-4">
              <h2 className="text-lg font-bold">Computed Metrics</h2>
              <span className="text-xs text-slate-400">{computedResults.length} computations</span>
            </div>
            {computedResults.length === 0 ? (
              <div className="h-64 flex items-center justify-center text-slate-400">
                Compute a metric to see results
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left">
                  <thead>
                    <tr className="border-b border-slate-200">
                      <th className="px-4 py-3 text-sm font-semibold text-slate-600">Service</th>
                      <th className="px-4 py-3 text-sm font-semibold text-slate-600">Type</th>
                      <th className="px-4 py-3 text-sm font-semibold text-slate-600">Result</th>
                      <th className="px-4 py-3 text-sm font-semibold text-slate-600">Recovered</th>
                    </tr>
                  </thead>
                  <tbody>
                    {computedResults.map((r, i) => (
                      <tr key={i} className="border-b border-slate-100">
                        <td className="px-4 py-3 font-mono text-sm">{r.service_id}</td>
                        <td className="px-4 py-3 text-sm">{r.metric_type}</td>
                        <td className="px-4 py-3 text-sm">
                          {r.resilience_score !== undefined
                            ? r.resilience_score.toFixed(3)
                            : r.t90_seconds !== undefined
                            ? r.t90_seconds.toFixed(2) + ' s'
                            : r.cumulative_deficit?.toFixed(3) + ' service-seconds'}
                        </td>
                        <td className="px-4 py-3 text-sm">
                          {r.recovered !== undefined
                            ? r.recovered
                              ? <span className="text-green-600">Yes</span>
                              : <span className="text-red-600">No</span>
                            : '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {/* Metric Cards */}
          <div className="mt-8 grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="bg-white p-6 rounded-lg shadow border border-slate-200">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-blue-100 text-blue-600 rounded-lg">
                  <TrendingUp className="w-5 h-5" />
                </div>
                <div>
                  <p className="text-sm text-slate-500">Resilience Score</p>
                  <p className="text-2xl font-bold">
                    {results.find((r) => r.metric_type === 'resilience')?.resilience_score?.toFixed(3) || '—'}
                  </p>
                </div>
              </div>
            </div>
            <div className="bg-white p-6 rounded-lg shadow border border-slate-200">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-green-100 text-green-600 rounded-lg">
                  <Target className="w-5 h-5" />
                </div>
                <div>
                  <p className="text-sm text-slate-500">T90 Recovery Time</p>
                  <p className="text-2xl font-bold">
                    {results.find((r) => r.metric_type === 't90')?.t90_seconds !== undefined
                      ? results.find((r) => r.metric_type === 't90')?.t90_seconds.toFixed(1) + ' s'
                      : '—'}
                  </p>
                </div>
              </div>
            </div>
            <div className="bg-white p-6 rounded-lg shadow border border-slate-200">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-orange-100 text-orange-600 rounded-lg">
                  <Activity className="w-5 h-5" />
                </div>
                <div>
                  <p className="text-sm text-slate-500">Cumulative Deficit</p>
                  <p className="text-2xl font-bold">
                    {results.find((r) => r.metric_type === 'deficit')?.cumulative_deficit?.toFixed(2) || '—'} service-seconds
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Service Curve Chart */}
      <SectionHeader title="Service Curve" subtitle="Service availability over time" />
      <div className="card h-[400px]">
        <ReactECharts
          option={serviceCurveOption}
          style={{ height: '100%', width: '100%' }}
        />
      </div>
    </div>
  );
}

function RefreshCwIcon({ className }: { className?: string }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      fill="none"
      viewBox="0 0 24 24"
      stroke="currentColor"
      strokeWidth={2}
    >
      <path
        strokeLinecap="round"
        strokeLinejoin="round"
        d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15"
      />
    </svg>
  );
}

export default MetricsView;