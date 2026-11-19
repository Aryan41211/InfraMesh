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
import { PageHeader } from './ui/PageHeader';
import { MetricCard } from './ui/MetricCard';
import { ServiceCard } from './ui/ServiceCard';
import { StatusBadge } from './ui/StatusBadge';
import { DomainBadge } from './ui/DomainBadge';
import { EmptyState } from './ui/EmptyState';
import { ServiceCard as DomainServiceCard } from './ui/DomainServiceCard';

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

  const domainStats = [
    { domain: 'power', count: powerAssets, label: 'Power Assets' },
    { domain: 'water', count: waterAssets, label: 'Water Assets' },
    { domain: 'transport', count: transportAssets, label: 'Transport Assets' },
  ];

  const recentAssets = assets.slice(0, 5);
  const recentSimulations = simulations.slice(0, 5);

  if (loading && assets.length === 0 && scenarios.length === 0 && simulations.length === 0) {
    return (
      <div className="page p-6 md:p-8">
        <PageHeader
          title="Infrastructure Overview"
          subtitle="Summary of assets, scenarios, and simulation runs across power, water, and transport domains."
          onRefresh={() => {
            refetchAssets();
            window.dispatchEvent(new Event('tanstack-query-refetch'));
          }}
        />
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
        <PageHeader
          title="Infrastructure Overview"
          subtitle="Summary of assets, scenarios, and simulation runs across power, water, and transport domains."
          onRefresh={() => window.location.reload()}
        />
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
      <PageHeader
        title="Infrastructure Overview"
        subtitle="Summary of assets, scenarios, and simulation runs across power, water, and transport domains."
        onRefresh={() => {
          refetchAssets();
          window.dispatchEvent(new Event('tanstack-query-refetch'));
        }}
      />

      {/* KPI Section */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        <MetricCard
          title="Total Assets"
          value={assets.length}
          variant="blue"
        />
        <MetricCard
          title="Scenarios"
          value={scenarios.length}
          variant="indigo"
        />
        <MetricCard
          title="Simulation Runs"
          value={simulations.length}
          variant="green"
        />
        {failedSimulations > 0 && (
          <MetricCard
            title="Failed Simulations"
            value={failedSimulations}
            variant="red"
          />
        )}
        {completedSimulations > 0 && (
          <MetricCard
            title="Completed Runs"
            value={completedSimulations}
            variant="green"
          />
        )}
      </div>

      {/* Domain Distribution */}
      <SectionHeader title="Domain Distribution" subtitle="Assets registered by infrastructure domain" />
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 mb-8">
        {domainStats.map((d) => (
          <DomainServiceCard key={d.domain} domain={d.domain} count={d.count} label={d.label} />
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
        {/* Recent Assets */}
        <div className="card">
          <SectionHeader title="Recent Assets" subtitle="Latest infrastructure assets across all domains." action={
            <Link to="/assets" className="text-sm font-medium text-primary-600 hover:text-primary-700">
              View all &rarr;
            </Link>
          } />
          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th className="data-table th">Label</th>
                  <th className="data-table th">Domain</th>
                  <th className="data-table th">Type</th>
                  <th className="data-table th">Status</th>
                </tr>
              </thead>
              <tbody>
                {recentAssets.length === 0 ? (
                  <tr>
                    <td colSpan={4} className="px-4 py-8 text-center text-slate-500">
                      No assets found
                    </td>
                  </tr>
                ) : (
                  recentAssets.map((a) => (
                    <tr key={a.asset_id} className="border-b border-slate-100 hover:bg-slate-50">
                      <td className="px-4 py-3 font-mono text-sm">{a.label}</td>
                      <td className="px-4 py-3">
                        <DomainBadge domain={a.domain} />
                      </td>
                      <td className="px-4 py-3">{a.asset_type}</td>
                      <td className="px-4 py-3">
                        <StatusBadge status={a.status} />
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
          <SectionHeader title="Recent Simulations" subtitle="Latest co-simulation execution runs." action={
            <Link to="/simulations" className="text-sm font-medium text-primary-600 hover:text-primary-700">
              View all &rarr;
            </Link>
          } />
          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th className="data-table th">Run ID</th>
                  <th className="data-table th">Status</th>
                  <th className="data-table th">Events</th>
                </tr>
              </thead>
              <tbody>
                {recentSimulations.length === 0 ? (
                  <tr>
                    <td colSpan={3} className="px-4 py-8 text-center text-slate-500">
                      No simulation runs yet
                    </td>
                  </tr>
                ) : (
                  recentSimulations.map((run) => (
                    <tr key={run.run_id} className="border-b border-slate-100 hover:bg-slate-50">
                      <td className="px-4 py-3 font-mono text-sm">{run.run_id}</td>
                      <td className="px-4 py-3">
                        <StatusBadge status={run.status} />
                      </td>
                      <td className="px-4 py-3">{run.events_processed}</td>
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
        <SectionHeader title="Quick Actions" subtitle="Common starting points for infrastructure analysis." />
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

function DomainServiceCard({ domain, count, label }: { domain: string; count: number; label: string }) {
  const domainColors: Record<string, string> = {
    power: 'bg-amber-50 text-amber-600',
    water: 'bg-sky-50 text-sky-600',
    transport: 'bg-cyan-50 text-cyan-600',
    facility: 'bg-amber-100 text-amber-800',
  };

  return (
    <div className="bg-white border border-slate-200 rounded-xl shadow-card p-6 flex items-center gap-3">
      <div className={`p-2.5 rounded-lg flex-shrink-0 ${domainColors[domain] || 'bg-slate-50 text-slate-600'}`}>
        <DomainIcon domain={domain} />
      </div>
      <div>
        <p className="metric-label text-xs font-medium text-slate-500 uppercase tracking-wider">
          {label}
        </p>
        <p className="metric-value text-2xl font-semibold text-slate-900 tabular-nums">
          {count}
        </p>
      </div>
    </div>
  );
}

function DomainIcon({ domain }: { domain: string }) {
  const icons: Record<string, React.ReactNode> = {
    power: <PanelLeft className="w-5 h-5" />,
    water: <Map className="w-5 h-5" />,
    transport: <Settings className="w-5 h-5" />,
    facility: <List className="w-5 h-5" />,
  };
  return icons[domain] || <List className="w-5 h-5" />;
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