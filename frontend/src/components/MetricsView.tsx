import { useState } from 'react';
import { Activity, TrendingUp, Target } from 'lucide-react';
import {
  computeResilience,
  computeDeficit,
  computeT90,
} from '../services/api';

export function MetricsView() {
  const [results, setResults] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [metricType, setMetricType] = useState<'resilience' | 'deficit' | 't90'>('resilience');

  const sampleCurve = [
    { time: 0.0, availability: 1.0 },
    { time: 100.0, availability: 0.3 },
    { time: 500.0, availability: 0.8 },
    { time: 1000.0, availability: 1.0 },
  ];

  const handleCompute = async () => {
    setLoading(true);
    try {
      let result;
      switch (metricType) {
        case 'resilience':
          result = await computeResilience({
            service_id: 'service:demo',
            baseline_availability: 1.0,
            points: sampleCurve,
            horizon_seconds: 1000.0,
          });
          break;
        case 'deficit':
          result = await computeDeficit({
            service_id: 'service:demo',
            baseline_availability: 1.0,
            points: sampleCurve,
            horizon_seconds: 1000.0,
          });
          break;
        case 't90':
          result = await computeT90({
            service_id: 'service:demo',
            baseline_availability: 1.0,
            points: sampleCurve,
            threshold_fraction: 0.9,
            dwell_seconds: 0.0,
          });
          break;
      }
      setResults((prev) => [...prev, { ...result.data, metric_type: metricType, computed_at: Date.now() }]);
    } catch (err) {
      alert('Failed to compute metric');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="p-8">
      <h1 className="text-2xl font-bold mb-6">Metrics & Resilience</h1>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Metric Computation */}
        <div className="lg:col-span-1">
          <div className="bg-white p-6 rounded-lg shadow border border-slate-200">
            <h2 className="text-lg font-bold mb-4">Compute Metric</h2>
            <div className="space-y-3">
              <label className="text-sm font-medium">Metric Type</label>
              <select
                value={metricType}
                onChange={(e) => setMetricType(e.target.value as any)}
                className="w-full border border-slate-300 p-2 rounded-lg focus:ring-2 focus:ring-blue-500"
              >
                <option value="resilience">Resilience Score</option>
                <option value="deficit">Service Deficit</option>
                <option value="t90">T90 Recovery Time</option>
              </select>
            </div>
            <div className="mt-4 p-3 bg-slate-50 rounded-lg border border-slate-200">
              <p className="text-xs text-slate-600 mb-2">Sample Curve</p>
              <div className="space-y-1 text-xs font-mono">
                <div>{sampleCurve.map((p) => `t=${p.time}s: ${p.availability}`).join(', ')}</div>
              </div>
            </div>
            <button
              onClick={handleCompute}
              disabled={loading}
              className="w-full px-4 py-3 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 disabled:opacity-50"
            >
              {loading ? 'Computing...' : 'Compute Metric'}
            </button>
          </div>
        </div>

        {/* Results */}
        <div className="lg:col-span-2">
          <div className="bg-white p-6 rounded-lg shadow border border-slate-200">
            <div className="flex justify-between items-center mb-4">
              <h2 className="text-lg font-bold">Metric Results</h2>
              <span className="text-xs text-slate-400">{results.length} computations</span>
            </div>
            {results.length === 0 ? (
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
                    {results.map((r, i) => (
                      <tr key={i} className="border-b border-slate-100">
                        <td className="px-4 py-3 font-mono text-sm">{r.service_id}</td>
                        <td className="px-4 py-3 text-sm">{r.metric_type}</td>
                        <td className="px-4 py-3 text-sm">
                          {r.resilience_score !== undefined
                            ? r.resilience_score.toFixed(3)
                            : r.t90_seconds !== undefined
                            ? r.t90_seconds?.toFixed(2) ?? 'N/A'
                            : r.cumulative_deficit?.toFixed(3) ?? 'N/A'}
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
        </div>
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
              <p className="text-2xl font-bold">{results.find((r) => r.metric_type === 'resilience')?.resilience_score?.toFixed(3) || '—'}</p>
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
                  ? results.find((r) => r.metric_type === 't90')?.t90_seconds.toFixed(1) + 's'
                  : '—'}
              </p>
            </div>
          </div>
        </div>
        <div className="bg-white p-6 rounded-lg shadow border border-slate-200">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-orange-100 text-orange-600 rounded-lg">
              <Activity aria-hidden="true" className="w-5 h-5" />
            </div>
            <div>
              <p className="text-sm text-slate-500">Cumulative Deficit</p>
              <p className="text-2xl font-bold">{results.find((r) => r.metric_type === 'deficit')?.cumulative_deficit?.toFixed(2) || '—'} service-seconds</p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}


