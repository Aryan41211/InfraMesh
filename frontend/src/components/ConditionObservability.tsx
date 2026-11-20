import { useState } from 'react';
import { useParams } from 'react-router-dom';
import {
  List,
  AlertTriangle,
  ChevronRight,
  Search,
  Filter,
  Info,
  X,
  CheckCircle,
  CircleOff,
  RefreshCw,
} from 'lucide-react';
import { useConditions, useSimulations } from '../services/query';
import type {
  ConditionResult,
  ConditionSummary,
} from '../types';
import { PageHeader } from './ui/PageHeader';
import { SectionHeader } from './ui/SectionHeader';
import { StatusBadge } from './ui/StatusBadge';
import { Button } from './ui/Button';
import { EmptyState } from './ui/EmptyState';
import { ErrorState } from './ui/ErrorState';
import { LoadingSkeleton } from './ui/LoadingSkeleton';

type VerificationBadgeVariant =
  | 'verified'
  | 'partial'
  | 'applied'
  | 'failed'
  | 'unavailable';

function verificationVariant(
  result: ConditionResult,
): VerificationBadgeVariant {
  if (
    result.lifecycle_state === 'rejected' ||
    result.lifecycle_state === 'verification_failed' ||
    result.lifecycle_state === 'solver_failed'
  ) {
    return 'failed';
  }
  if (result.lifecycle_state === 'result_unavailable') {
    return 'unavailable';
  }
  if (result.verification_level >= 4) {
    return 'verified';
  }
  if (result.verification_level === 3) {
    return 'partial';
  }
  if (result.verification_level === 2) {
    return 'applied';
  }
  return 'unavailable';
}

function verificationLabel(result: ConditionResult): string {
  if (result.lifecycle_state === 'rejected') return 'Rejected';
  if (result.lifecycle_state === 'verification_failed')
    return 'Verification failed';
  if (result.lifecycle_state === 'solver_failed') return 'Solver failed';
  if (result.lifecycle_state === 'result_unavailable')
    return 'Result unavailable';
  if (result.lifecycle_state === 'unresolved') return 'Unresolved';
  if (result.verification_level >= 4) return 'Solver-verified';
  if (result.verification_level === 3) return 'Configuration-verified';
  if (result.verification_level === 2) return 'Applied';
  if (result.verification_level === 1) return 'Validated';
  return 'Received';
}

function verificationIcon(variant: VerificationBadgeVariant) {
  switch (variant) {
    case 'verified':
      return <CheckCircle aria-hidden="true" className="w-4 h-4" />;
    case 'partial':
      return <AlertTriangle aria-hidden="true" className="w-4 h-4" />;
    case 'applied':
      return <List aria-hidden="true" className="w-4 h-4" />;
    case 'failed':
      return <CircleOff aria-hidden="true" className="w-4 h-4" />;
    default:
      return <Info aria-hidden="true" className="w-4 h-4" />;
  }
}

function badgeClass(variant: VerificationBadgeVariant) {
  switch (variant) {
    case 'verified':
      return 'bg-green-100 text-green-700 border border-green-200';
    case 'partial':
      return 'bg-amber-100 text-amber-700 border border-amber-200';
    case 'applied':
      return 'bg-blue-100 text-blue-700 border border-blue-200';
    case 'failed':
      return 'bg-red-100 text-red-700 border border-red-200';
    default:
      return 'bg-slate-100 text-slate-700 border border-slate-200';
  }
}

export function ConditionObservability() {
  const { runId } = useParams<{ runId: string }>();
  const [selectedRunId, setSelectedRunId] = useState<string>(runId || '');
  const [detail, setDetail] = useState<ConditionResult | null>(null);

  // Filters
  const [search, setSearch] = useState('');
  const [filterLevel, setFilterLevel] = useState<string>('');
  const [filterLifecycle, setFilterLifecycle] = useState<string>('');

  const {
    data: conditionsData,
    isLoading: conditionsLoading,
    error: conditionsError,
    refetch: refetchConditions,
  } = useConditions(selectedRunId || '');

  const {
    data: simulations = [],
    isLoading: simulationsLoading,
  } = useSimulations();

  const conditionsLoadingOrSimulationsLoading =
    conditionsLoading || simulationsLoading;

  const conditions: ConditionResult[] = conditionsData?.conditions || [];
  const summary: ConditionSummary =
    conditionsData?.summary || {
      total: 0,
      received: 0,
      applied: 0,
      configuration_verified: 0,
      solver_verified: 0,
      effect_assessed: 0,
      rejected: 0,
      unresolved: 0,
      verification_failed: 0,
      solver_failed: 0,
      result_unavailable: 0,
      not_consumed: 0,
    };

  const error = conditionsError
    ? (conditionsError as Error & {
        response?: { data?: { detail?: string } };
      }).response?.data?.detail ||
      (conditionsError as Error).message ||
      null
    : null;

  const filtered = conditions.filter((c) => {
    const text = search.toLowerCase();
    const matchesSearch =
      !search ||
      String(c.condition_key || '').toLowerCase().includes(text) ||
      String(c.target_asset_id || '').toLowerCase().includes(text) ||
      String(c.condition_type || '').toLowerCase().includes(text) ||
      String(c.failure_reason || '').toLowerCase().includes(text) ||
      String(c.adapter || '').toLowerCase().includes(text);
    const matchesLevel =
      !filterLevel || String(c.verification_level) === filterLevel;
    const matchesLifecycle =
      !filterLifecycle || c.lifecycle_state === filterLifecycle;
    return matchesSearch && matchesLevel && matchesLifecycle;
  });

  const sorted = [...filtered].sort(
    (a, b) => (a.simulation_time || 0) - (b.simulation_time || 0)
  );

  const handleSelectRun = (id: string) => {
    setSelectedRunId(id);
    setDetail(null);
  };

  const handleSelectCondition = (c: ConditionResult) => {
    setDetail(c);
  };

  const handleCloseDetail = () => setDetail(null);

  return (
    <div className="page p-6 md:p-8">
      {!selectedRunId ? (
        <div className="max-w-xl mx-auto">
          <PageHeader
            title="Condition Observability"
            subtitle="Select a simulation run to inspect whether its cross-domain operating conditions were applied and verified against solver results."
          />
          <div className="bg-white p-6 rounded-lg shadow border border-slate-200">
            <h2 className="text-lg font-bold mb-4">Select a simulation run</h2>
            <p className="text-sm text-slate-600 mb-4">
              Choose a run to inspect whether its cross-domain operating
              conditions were applied and verified against solver results.
            </p>
            {simulations.length === 0 ? (
              <div className="text-slate-500 text-sm">
                No simulation runs found. Run a simulation first.
              </div>
            ) : (
              <ul className="divide-y divide-slate-100">
                {simulations.map((s) => (
                  <li
                    key={s.run_id}
                    role="button"
                    tabIndex={0}
                    onClick={() => handleSelectRun(s.run_id)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        handleSelectRun(s.run_id);
                      }
                    }}
                    className={`px-4 py-3 cursor-pointer hover:bg-slate-50 border-b border-slate-100`}
                  >
                    <div className="flex justify-between items-center">
                      <div>
                        <p className="font-mono text-sm">{s.run_id}</p>
                        <p className="text-xs text-slate-500">
                          Status: {s.status}
                        </p>
                      </div>
                      <ChevronRight aria-hidden="true" className="w-4 h-4 text-slate-400" />
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      ) : (
        <>
          <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-6 mb-6">
            <div>
              <PageHeader
                title="Condition Observability"
                subtitle={`Run ${selectedRunId} — whether cross-domain operating conditions were applied and verified against solver results.`}
              />
            </div>
            <div className="flex gap-2">
              <button
                onClick={() => refetchConditions()}
                disabled={conditionsLoadingOrSimulationsLoading}
                className="px-3 py-2 bg-slate-100 text-slate-700 rounded-lg hover:bg-slate-200 disabled:opacity-60 flex items-center gap-2"
              >
                <RefreshCw aria-hidden="true" className="w-4 h-4" /> <span>Refresh</span>
              </button>
              <button
                onClick={() => setSelectedRunId('')}
                className="px-3 py-2 bg-white text-slate-600 border border-slate-200 rounded-lg hover:bg-slate-50 flex items-center gap-2"
              >
                <X aria-hidden="true" className="w-4 h-4" /> <span>Pick another run</span>
              </button>
            </div>
          </div>

          {conditionsLoadingOrSimulationsLoading && (
            <div className="flex items-center gap-2 text-slate-500 mb-4">
              <RefreshCw aria-hidden="true" className="w-4 h-4 animate-spin" />
              Loading condition results…
            </div>
          )}
          {error && !conditionsLoadingOrSimulationsLoading && (
            <div className="bg-red-50 border border-red-200 p-4 rounded-lg text-sm text-red-800 mb-4">
              {error}
            </div>
          )}

          {/* Overview */}
          <SectionHeader title="Overview" subtitle="Condition distribution across verification levels" />
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-6">
            <div className="bg-white p-5 rounded-lg shadow border border-slate-200">
              <div className="flex items-center gap-3">
                <div className="p-2 rounded-lg bg-blue-100 text-blue-600">
                  <List aria-hidden="true" className="w-5 h-5" />
                </div>
                <div>
                  <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Total conditions
                  </p>
                  <p className="text-2xl font-bold">{summary.total}</p>
                </div>
              </div>
            </div>
            <div className="bg-white p-5 rounded-lg shadow border border-slate-200">
              <div className="flex items-center gap-3">
                <div className="p-2 rounded-lg bg-indigo-100 text-indigo-600">
                  <List aria-hidden="true" className="w-5 h-5" />
                </div>
                <div>
                  <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Received
                  </p>
                  <p className="text-2xl font-bold">{summary.received}</p>
                </div>
              </div>
            </div>
            <div className="bg-white p-5 rounded-lg shadow border border-slate-200">
              <div className="flex items-center gap-3">
                <div className="p-2 rounded-lg bg-blue-100 text-blue-600">
                  <List aria-hidden="true" className="w-5 h-5" />
                </div>
                <div>
                  <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Applied
                  </p>
                  <p className="text-2xl font-bold">{summary.applied}</p>
                </div>
              </div>
            </div>
            <div className="bg-white p-5 rounded-lg shadow border border-slate-200">
              <div className="flex items-center gap-3">
                <div className="p-2 rounded-lg bg-green-100 text-green-600">
                  <CheckCircle aria-hidden="true" className="w-5 h-5" />
                </div>
                <div>
                  <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Solver-verified
                  </p>
                  <p className="text-2xl font-bold">{summary.solver_verified}</p>
                </div>
              </div>
            </div>
            <div className="bg-white p-5 rounded-lg shadow border border-slate-200">
              <div className="flex items-center gap-3">
                <div className="p-2 rounded-lg bg-purple-100 text-purple-600">
                  <Activity aria-hidden="true" className="w-5 h-5" />
                </div>
                <div>
                  <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                    Effect assessed
                  </p>
                  <p className="text-2xl font-bold">{summary.effect_assessed}</p>
                </div>
              </div>
            </div>
          </div>

          {/* Filters & search */}
          <SectionHeader title="Filters & Search" subtitle="Filter conditions by threshold level and lifecycle state" />
          <div className="bg-white p-5 rounded-lg shadow border border-slate-200 mb-6">
            <div className="flex flex-wrap gap-4 items-end">
              <div className="flex-1 min-w-[200px]">
                <label className="block text-xs font-medium text-slate-600 mb-1">
                  Search
                </label>
                <div className="relative">
                  <Search aria-hidden="true" className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="condition, asset, type, reason…"
                    className="w-full pl-9 pr-3 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-500 text-sm"
                  />
                </div>
              </div>
              <div className="min-w-[160px]">
                <label className="block text-xs font-medium text-slate-600 mb-1" htmlFor="verification-level-select">
                  Verification level
                </label>
                <select
                  id="verification-level-select"
                  value={filterLevel}
                  onChange={(e) => setFilterLevel(e.target.value)}
                  className="w-full border border-slate-300 p-2 rounded-lg focus:ring-2 focus:ring-blue-500 text-sm"
                >
                  <option value="">All levels</option>
                  <option value="4">4 — Solver-verified</option>
                  <option value="3">3 — Configuration-verified</option>
                  <option value="2">2 — Applied</option>
                  <option value="1">1 — Validated</option>
                  <option value="0">0 — Received</option>
                </select>
              </div>
              <div className="min-w-[160px]">
                <label className="block text-xs font-medium text-slate-600 mb-1" htmlFor="lifecycle-state-select">
                  Lifecycle state
                </label>
                <select
                  id="lifecycle-state-select"
                  value={filterLifecycle}
                  onChange={(e) => setFilterLifecycle(e.target.value)}
                  className="w-full border border-slate-300 p-2 rounded-lg focus:ring-2 focus:ring-blue-500 text-sm"
                >
                  <option value="">All states</option>
                  <option value="applied">Applied</option>
                  <option value="verified">Verified</option>
                  <option value="rejected">Rejected</option>
                  <option value="unresolved">Unresolved</option>
                  <option value="verification_failed">Verification failed</option>
                  <option value="solver_failed">Solver failed</option>
                  <option value="result_unavailable">Result unavailable</option>
                </select>
              </div>
              <button
                onClick={() => {
                  setSearch('');
                  setFilterLevel('');
                  setFilterLifecycle('');
                }}
                className="px-4 py-2 bg-slate-100 text-slate-700 rounded-lg hover:bg-slate-200"
              >
                <Filter aria-hidden="true" className="w-4 h-4 mr-1" /> Clear filters
              </button>
            </div>
          </div>

          {/* Results table */}
          <SectionHeader title="Condition Results" subtitle={`${sorted.length} of ${summary.total} conditions`} />
          <div className="bg-white rounded-lg shadow border border-slate-200 overflow-hidden">
            <div className="flex justify-between items-center border-b border-slate-200 px-4 py-3">
              <h2 className="text-sm font-semibold text-slate-600 uppercase tracking-wider">
                Condition results ({sorted.length} of {summary.total})
              </h2>
              {summary.not_consumed > 0 && (
                <span className="text-xs font-medium bg-amber-100 text-amber-700 px-2 py-0.5 rounded">
                  {summary.not_consumed} coupling condition(s) not consumed
                </span>
              )}
            </div>
            {sorted.length === 0 ? (
              <div className="px-4 py-8 text-center">
                {error ? (
                  <p className="text-sm text-red-600">{error}</p>
                ) : (
                  <>
                    <AlertTriangle aria-hidden="true" className="w-6 h-6 text-slate-400 mx-auto mb-2" />
                    <p className="text-sm text-slate-500">
                      No conditions match the current filters.
                    </p>
                  </>
                )}
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left">
                  <thead>
                    <tr className="border-b border-slate-200 bg-slate-50">
                      <th className="px-4 py-3 text-sm font-semibold text-slate-600">
                        Condition
                      </th>
                      <th className="px-4 py-3 text-sm font-semibold text-slate-600">
                        Target asset
                      </th>
                      <th className="px-4 py-3 text-sm font-semibold text-slate-600">
                        Expected
                      </th>
                      <th className="px-4 py-3 text-sm font-semibold text-slate-600">
                        Configured
                      </th>
                      <th className="px-4 py-3 text-sm font-semibold text-slate-600">
                        Solver state
                      </th>
                      <th className="px-4 py-3 text-sm font-semibold text-slate-600">
                        Verification
                      </th>
                      <th className="px-4 py-3 text-sm font-semibold text-slate-600">
                        Sim time (s)
                      </th>
                      <th className="px-4 py-3 text-sm font-semibold text-slate-600 text-right">
                        Detail
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {sorted.map((c) => {
                      const variant = verificationVariant(c);
                      return (
                        <tr
                          key={`${c.condition_key}-${c.simulation_time}-${c.timestep}`}
                          onClick={() => handleSelectCondition(c)}
                          className={`border-b border-slate-100 hover:bg-slate-50 cursor-pointer transition-colors ${
                            variant === 'failed' ? 'bg-red-50' : ''
                          }`}
                        >
                          <td className="px-4 py-3 font-mono text-sm text-slate-700">
                            {c.condition_key}
                          </td>
                          <td className="px-4 py-3 text-sm text-slate-600">
                            {c.target_asset_id || '—'}
                          </td>
                          <td className="px-4 py-3 text-sm text-slate-600">
                            {String(c.expected_state)}
                          </td>
                          <td className="px-4 py-3 text-sm text-slate-600">
                            {c.configuration_state !== null &&
                            c.configuration_state !== undefined
                              ? String(c.configuration_state)
                              : '—'}
                          </td>
                          <td className="px-4 py-3 text-sm text-slate-600">
                            {c.solver_state !== null &&
                            c.solver_state !== undefined
                              ? String(c.solver_state)
                              : '—'}
                          </td>
                          <td className="px-4 py-3">
                            <span
                              className={`px-2.5 py-0.5 rounded-full text-xs font-semibold border ${badgeClass(
                                variant
                              )} flex items-center gap-1.5`}
                            >
                              {verificationIcon(variant)} {verificationLabel(c)}
                            </span>
                          </td>
                          <td className="px-4 py-3 text-sm text-slate-600">
                            {(c.simulation_time || 0).toFixed(0)}
                          </td>
                          <td className="px-4 py-3 text-right">
                            <span className="text-xs text-slate-400">
                              Inspect
                            </span>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {/* Detail panel */}
          {detail && (
            <div className="mt-6 bg-white p-6 rounded-lg shadow border border-slate-200">
              <div className="flex justify-between items-center mb-4">
                <h2 className="text-lg font-bold">Condition Detail</h2>
                <button onClick={handleCloseDetail} className="text-xs text-slate-500 hover:text-slate-900">
                  Close
                </button>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="space-y-2">
                  <p className="text-xs font-semibold text-slate-500 uppercase">
                    Condition key
                  </p>
                  <p className="font-mono text-sm">{detail.condition_key}</p>
                  <p className="text-xs font-semibold text-slate-500 uppercase mt-3">
                    Type
                  </p>
                  <p className="text-sm">{detail.condition_type}</p>
                  <p className="text-xs font-semibold text-slate-500 uppercase mt-3">
                    Source asset
                  </p>
                  <p className="text-sm">{detail.source_asset_id || '—'}</p>
                  <p className="text-xs font-semibold text-slate-500 uppercase mt-3">
                    Target asset
                  </p>
                  <p className="text-sm">{detail.target_asset_id || '—'}</p>
                  <p className="text-xs font-semibold text-slate-500 uppercase mt-3">
                    Adapter
                  </p>
                  <p className="text-sm">{detail.adapter || '—'}</p>
                </div>
                <div className="space-y-2">
                  <p className="text-xs font-semibold text-slate-500 uppercase">
                    Expected state
                  </p>
                  <p className="text-sm">{String(detail.expected_state)}</p>
                  <p className="text-xs font-semibold text-slate-500 uppercase mt-3">
                    Configured state
                  </p>
                  <p className="text-sm">
                    {detail.configuration_state !== null &&
                    detail.configuration_state !== undefined
                      ? String(detail.configuration_state)
                      : '—'}
                  </p>
                  <p className="text-xs font-semibold text-slate-500 uppercase mt-3">
                    Solver-reported state
                  </p>
                  <p className="text-sm">
                    {detail.solver_state !== null &&
                    detail.solver_state !== undefined
                      ? String(detail.solver_state)
                      : '—'}
                  </p>
                  <p className="text-xs font-semibold text-slate-500 uppercase mt-3">
                    Verification level
                  </p>
                  <p className="text-sm">
                    {detail.verification_level} —
                    <span className={badgeClass(verificationVariant(detail))}>
                      {verificationLabel(detail)}
                    </span>
                  </p>
                  <p className="text-xs font-semibold text-slate-500 uppercase mt-3">
                    Simulation time
                  </p>
                  <p className="text-sm">
                    {(detail.simulation_time || 0).toFixed(0)} s (step{" "}
                    {detail.timestep})
                  </p>
                </div>
              </div>

              {detail.failure_reason || detail.effect_measure || detail.solver_error_code !== null || detail.solver_executed !== undefined ? (
                <div className="mt-6 border-t border-slate-200 pt-4">
                  <h3 className="text-sm font-semibold text-slate-600 mb-3">
                    Verification Evidence
                  </h3>
                  <div className="space-y-2 text-sm">
                    {detail.solver_executed !== undefined && (
                      <div className="flex justify-between bg-slate-50 p-3 rounded-lg">
                        <span className="text-slate-500">Solver executed</span>
                        <span
                          className={`font-mono ${detail.solver_executed ? 'text-green-600' : 'text-red-600'}`}
                        >
                          {String(detail.solver_executed)}
                        </span>
                      </div>
                    )}
                    {detail.solver_error_code !== null && (
                      <div className="flex justify-between bg-slate-50 p-3 rounded-lg">
                        <span className="text-slate-500">Solver error code</span>
                        <span className="font-mono text-sm">
                          {String(detail.solver_error_code)}
                        </span>
                      </div>
                    )}
                    {detail.effect_verified !== undefined && (
                      <div className="flex justify-between bg-slate-50 p-3 rounded-lg">
                        <span className="text-slate-500">Physical effect assessed</span>
                        <span
                          className={`font-mono ${detail.effect_verified ? 'text-green-600' : 'text-slate-600'}`}
                        >
                          {String(detail.effect_verified)}
                        </span>
                      </div>
                    )}
                    {detail.effect_measure && (
                      <div className="bg-slate-50 p-3 rounded-lg">
                        <p className="text-xs font-semibold text-slate-500 uppercase mb-1">
                          Hydraulic effect measures
                        </p>
                        <ul className="text-sm text-slate-600 list-disc list-inside space-y-0.5">
                          {Object.entries(detail.effect_measure).map(
                            ([k, v]) => (
                              <li key={k}>
                                {k}: {String(v)}
                              </li>
                            )
                          )}
                        </ul>
                      </div>
                    )}
                    {detail.failure_reason && (
                      <div className="bg-red-50 border border-red-200 p-3 rounded-lg">
                        <p className="text-xs font-semibold text-red-700 mb-1">
                          Failure reason
                        </p>
                        <p className="text-sm text-red-800">
                          {detail.failure_reason}
                        </p>
                      </div>
                    )}
                  </div>
                </div>
              ) : null}

              <div className="mt-4 text-xs text-slate-500">
                Levels: 0 = received, 1 = validated, 2 = applied to simulator
                configuration, 3 = configuration verified, 4 = solver result
                verified, 5 = physical effect assessed. A run is trustworthy
                only when conditions reach level 4 (solver-verified).
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}

function RefreshCw({ className }: { className?: string }) {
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

export default ConditionObservability;