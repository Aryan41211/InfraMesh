import { Activity, TrendingUp, Target } from 'lucide-react';

export function MetricsView() {
  const results: any[] = [];

  return (
    <div className="p-8">
      <h1 className="text-2xl font-bold mb-6">Metrics & Resilience</h1>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Metric Computation */}
        <div className="lg:col-span-1">
          <div className="card">
            <div className="card-header">
              <h2 className="card-title">Compute Metric</h2>
            </div>
            <div className="card-body">
              <p className="text-sm text-slate-600 mb-4">
                Service curve data is not available from the backend API.
                Metric computation requires service curve time-series data
                (time, availability pairs), which is not currently exposed
                by the InfraMesh API.
              </p>
              <div className="bg-slate-50 p-4 rounded-lg border border-slate-200">
                <p className="text-xs font-semibold text-slate-600 uppercase mb-2">
                  Available metrics (when service curve data is available):
                </p>
                <ul className="text-sm text-slate-600 space-y-1 list-disc list-inside">
                  <li>Resilience score</li>
                  <li>Service deficit</li>
                  <li>T90 recovery time</li>
                </ul>
              </div>
            </div>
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
    </div>
  );
}
