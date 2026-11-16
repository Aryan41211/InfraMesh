import { Link } from 'react-router-dom';
import {
  List,
  AlertTriangle,
  TrendingUp,
  Clock,
  RefreshCw,
  Map,
  PanelLeft,
  Activity,
  Settings,
} from 'lucide-react';
import {
  useAssets,
  useScenarios,
  useSimulations,
} from '../services/query';

export function Dashboard() {
  const {
    data: assets = [],
    isLoading: assetsLoading,
    error: assetsError,
    refetch: refetchAssets,
  } = useAssets();
  const {
    data: scenarios = [],
    isLoading: scenariosLoading,
  } = useScenarios();
  const {
    data: simulations = [],
    isLoading: simulationsLoading,
    error: simulationsError,
  } = useSimulations();

  const loading = assetsLoading || scenariosLoading || simulationsLoading;
  const getErrorMessage = (err: Error | null): string | null => {
    if (!err) return null;
    const axiosErr = err as Error & {
      response?: { data?: { detail?: string } };
    };
    return axiosErr.response?.data?.detail || axiosErr.message || null;
  };
  const error = getErrorMessage(assetsError) || getErrorMessage(simulationsError);

  const powerAssets = assets.filter((a) => a.domain === 'power').length;
  const waterAssets = assets.filter((a) => a.domain === 'water').length;
  const transportAssets = assets.filter((a) => a.domain === 'transport').length;

  const failedSimulations = simulations.filter((s) => s.status === 'failed').length;
  const completedSimulations = simulations.filter(
    (s) => s.status === 'completed'
  ).length;

  if (loading && assets.length === 0 && scenarios.length === 0 && simulations.length === 0) {
    return (
      <div className="page p-6 md:p-8">
        <div className="page-header">
          <div className="page-header-content">
            <h1 className="page-title">Infrastructure Overview</h1>
            <p className="page-subtitle">
              Summary of assets, scenarios, and simulation runs across power,
              water, and transport domains.
            </p>
          </div>
          <div className="page-actions">
            <button
              className="btn btn-ghost btn-sm"
              onClick={() => {
                refetchAssets();
                window.dispatchEvent(new Event('tanstack-query-refetch'));
              }}
              aria-label="Refresh dashboard"
            >
              <RefreshCw aria-hidden="true" className="w-4 h-4" /> Refresh
            </button>
          </div>
        </div>
        <div className="flex items-center justify-center h-[400px]">
          <div className="flex items-center gap-2 text-slate-500">
            <Clock className="w-5 h-5 animate-spin" />
            Loading dashboard…
          </div>
        </div>
      </div>
    );
  }

  if (error && assets.length === 0 && scenarios.length === 0 && simulations.length === 0) {
    return (
      <div className="page p-6 md:p-8">
        <div className="page-header">
          <div className="page-header-content">
            <h1 className="page-title">Infrastructure Overview</h1>
            <p className="page-subtitle">
              Summary of assets, scenarios, and simulation runs across power,
              water, and transport domains.
            </p>
          </div>
          <div className="page-actions">
            <button
              className="btn btn-ghost btn-sm"
              onClick={() => window.location.reload()}
              aria-label="Refresh dashboard"
            >
              <RefreshCw aria-hidden="true" className="w-4 h-4" /> Refresh
            </button>
          </div>
        </div>
        <div className="alert alert-error">
          <AlertTriangle aria-hidden="true" className="alert-icon text-red-600" />
          <div className="alert-content">
            <p className="alert-title">Unable to load dashboard</p>
            <p className="alert-desc">{error}</p>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="page p-6 md:p-8">
      <div className="page-header">
        <div className="page-header-content">
          <h1 className="page-title">Infrastructure Overview</h1>
          <p className="page-subtitle">
            Summary of assets, scenarios, and simulation runs across power,
            water, and transport domains.
          </p>
        </div>
        <div className="page-actions">
          <button
            className="btn btn-ghost btn-sm"
            onClick={() => {
              refetchAssets();
              window.dispatchEvent(new Event('tanstack-query-refetch'));
            }}
            aria-label="Refresh dashboard"
          >
            <RefreshCw aria-hidden="true" className="w-4 h-4" /> Refresh
          </button>
        </div>
      </div>

      {/* Summary metrics */}
      <div className="grid-1-2-4">
        <div className="metric-card">
          <div className="metric-icon bg-blue-50 text-blue-600">
            <List aria-hidden="true" className="w-5 h-5" />
          </div>
          <div>
            <p className="metric-label">Total Assets</p>
            <p className="metric-value">{assets.length}</p>
          </div>
        </div>
        <div className="metric-card">
          <div className="metric-icon bg-indigo-50 text-indigo-600">
            <Activity aria-hidden="true" className="w-5 h-5" />
          </div>
          <div>
            <p className="metric-label">Scenarios</p>
            <p className="metric-value">{scenarios.length}</p>
          </div>
        </div>
        <div className="metric-card">
          <div className="metric-icon bg-green-50 text-green-600">
            <TrendingUp className="w-5 h-5" />
          </div>
          <div>
            <p className="metric-label">Simulation Runs</p>
            <p className="metric-value">{simulations.length}</p>
          </div>
        </div>
      </div>

      <div className="grid-1-2-4">
        <div className="metric-card">
          <div className="metric-icon bg-amber-50 text-amber-600">
            <PanelLeft aria-hidden="true" className="w-5 h-5" />
          </div>
          <div>
            <p className="metric-label">Power Assets</p>
            <p className="metric-value">{powerAssets}</p>
          </div>
        </div>
        <div className="metric-card">
          <div className="metric-icon bg-sky-50 text-sky-600">
            <Map aria-hidden="true" className="w-5 h-5" />
          </div>
          <div>
            <p className="metric-label">Water Assets</p>
            <p className="metric-value">{waterAssets}</p>
          </div>
        </div>
        <div className="metric-card">
          <div className="metric-icon bg-cyan-50 text-cyan-600">
            <Settings aria-hidden="true" className="w-5 h-5" />
          </div>
          <div>
            <p className="metric-label">Transport Assets</p>
            <p className="metric-value">{transportAssets}</p>
          </div>
        </div>
        {failedSimulations > 0 && (
          <div className="metric-card">
            <div className="metric-icon bg-red-50 text-red-600">
              <AlertTriangle aria-hidden="true" className="w-5 h-5" />
            </div>
            <div>
              <p className="metric-label">Failed Simulations</p>
              <p className="metric-value text-red-700">{failedSimulations}</p>
            </div>
          </div>
        )}
        {completedSimulations > 0 && (
          <div className="metric-card">
            <div className="metric-icon bg-green-50 text-green-600">
              <TrendingUp className="w-5 h-5" />
            </div>
            <div>
              <p className="metric-label">Completed Runs</p>
              <p className="metric-value">{completedSimulations}</p>
            </div>
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-8 mb-8">
        {/* Recent Assets */}
        <div className="card">
          <div className="section-header">
            <div>
              <h2 className="section-title">Recent Assets</h2>
              <p className="section-subtitle">
                Latest infrastructure assets across all domains.
              </p>
            </div>
            <Link to="/assets" className="text-sm text-primary-600 hover:text-primary-700 font-medium">
              View all &rarr;
            </Link>
          </div>
          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Label</th>
                  <th>Domain</th>
                  <th>Type</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {assets.length === 0 ? (
                  <tr>
                    <td colSpan={4} className="px-4 py-8 text-center text-slate-500">
                      No assets found
                    </td>
                  </tr>
                ) : (
                  assets.slice(0, 5).map((a) => (
                    <tr key={a.asset_id} className="border-b border-slate-100 hover:bg-slate-50">
                      <td className="py-2 font-mono text-sm">{a.label}</td>
                      <td className="py-2">
                        <span
                          className={`badge ${getDomainBadgeClass(a.domain)}`}
                        >
                          {a.domain.charAt(0).toUpperCase() + a.domain.slice(1)}
                        </span>
                      </td>
                      <td className="py-2">{a.asset_type}</td>
                      <td className="py-2">
                        <span
                          className={`status-badge ${
                            a.status === 'active'
                              ? 'bg-green-50 text-green-700 border-green-200'
                              : 'bg-slate-50 text-slate-700 border-slate-200'
                          }`}
                        >
                          {a.status}
                        </span>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Recent Simulations */}
        <div className="card">
          <div className="section-header">
            <div>
              <h2 className="section-title">Recent Simulations</h2>
              <p className="section-subtitle">
                Latest co-simulation execution runs.
              </p>
            </div>
            <Link to="/simulations" className="text-sm text-primary-600 hover:text-primary-700 font-medium">
              View all &rarr;
            </Link>
          </div>
          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Run ID</th>
                  <th>Status</th>
                  <th>Events</th>
                </tr>
              </thead>
              <tbody>
                {simulations.length === 0 ? (
                  <tr>
                    <td colSpan={3} className="px-4 py-8 text-center text-slate-500">
                      No simulation runs yet
                    </td>
                  </tr>
                ) : (
                  simulations.slice(0, 5).map((run) => (
                    <tr key={run.run_id} className="border-b border-slate-100 hover:bg-slate-50">
                      <td className="py-2 font-mono text-sm">{run.run_id}</td>
                      <td className="py-2">
                        <span
                          className={`status-badge ${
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
                      <td className="py-2">{run.events_processed}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Quick Actions */}
      <div className="card">
        <div className="section-header">
          <div>
            <h2 className="section-title">Quick Actions</h2>
            <p className="section-subtitle">
              Common starting points for infrastructure analysis.
            </p>
          </div>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <QuickAction to="/assets" label="Explore Assets" icon={<PanelLeft />} />
          <QuickAction to="/map" label="View Map" icon={<Map />} />
          <QuickAction to="/scenarios" label="Configure Scenario" icon={<Activity />} />
          <QuickAction to="/simulations" label="Run Simulation" icon={<List />} />
        </div>
      </div>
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

function QuickAction({
  to,
  label,
  icon,
}: {
  to: string;
  label: string;
  icon: React.ReactElement;
}) {
  return (
    <Link to={to} className="btn btn-secondary">
      <div className="flex items-center gap-2 w-full justify-center">
        {icon}
        <span className="text-sm">{label}</span>
      </div>
    </Link>
  );
}


