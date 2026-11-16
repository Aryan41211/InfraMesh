import { useEffect, useState } from 'react';
import { Play, List, RefreshCw } from 'lucide-react';
import {
  createScenario,
  addScenarioEvent,
  runScenario,
  listScenarios,
} from '../services/api';
import type { Scenario, ScenarioEvent } from '../types';

export function ScenarioBuilder() {
  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [newScenario, setNewScenario] = useState({
    scenario_id: '',
    title: '',
    description: '',
    horizon_seconds: 3600,
    macro_step_seconds: 300,
  });
  const [newEvent, setNewEvent] = useState({
    event_id: '',
    simulation_time: 0,
    event_type: 'power_disruption' as const,
    target_asset_id: '',
  });
  const [selectedScenarioId, setSelectedScenarioId] = useState<string>('');
  const [events, setEvents] = useState<ScenarioEvent[]>([]);
  const [runResult, setRunResult] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    listScenarios()
      .then((r) => setScenarios(r.data))
      .catch((err) => {
        setError(
          err.response?.data?.detail ||
            'Failed to load scenarios. Please check your connection and try again.'
        );
      })
      .finally(() => setLoading(false));
  }, []);

  const handleCreateScenario = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await createScenario(newScenario);
      setScenarios((prev) => [...prev, res.data]);
      setSelectedScenarioId(res.data.scenario_id);
      setNewScenario({
        scenario_id: '',
        title: '',
        description: '',
        horizon_seconds: 3600,
        macro_step_seconds: 300,
      });
    } catch (err: any) {
      setError(
        err.response?.data?.detail || 'Failed to create scenario. Please try again.'
      );
    } finally {
      setLoading(false);
    }
  };

  const handleAddEvent = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!selectedScenarioId) return;
    setLoading(true);
    try {
      const res = await addScenarioEvent(selectedScenarioId, newEvent);
      setEvents((prev) => [...prev, res.data]);
      setNewEvent({
        event_id: '',
        simulation_time: 0,
        event_type: 'power_disruption',
        target_asset_id: '',
      });
    } catch (err: any) {
      setError(
        err.response?.data?.detail || 'Failed to add event. Please try again.'
      );
    } finally {
      setLoading(false);
    }
  };

  const handleRunScenario = async () => {
    if (!selectedScenarioId) return;
    setError(null);
    setLoading(true);
    try {
      const res = await runScenario(selectedScenarioId);
      setRunResult(res.data);
    } catch (err: any) {
      setError(
        err.response?.data?.detail || 'Failed to run scenario. Please try again.'
      );
    } finally {
      setLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="page p-6 md:p-8">
        <div className="page-header">
          <div className="page-header-content">
            <h1 className="page-title">Scenario Builder</h1>
            <p className="page-subtitle">
              Configure disruption and failure scenarios for infrastructure
              resilience analysis.
            </p>
          </div>
        </div>
        <div className="flex items-center justify-center h-[400px]">
          <div className="flex items-center gap-2 text-slate-500">
            <RefreshCw className="w-5 h-5 animate-spin" />
            Loading scenarios…
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="page p-6 md:p-8">
      <div className="page-header">
        <div className="page-header-content">
          <h1 className="page-title">Scenario Builder</h1>
          <p className="page-subtitle">
            Configure disruption and failure scenarios for infrastructure
            resilience analysis. Define the scenario identity, timing, and
            events before execution.
          </p>
        </div>
        {error && (
          <div className="alert alert-error mt-4">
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
              <p className="alert-title">Scenario error</p>
              <p className="alert-desc">{error}</p>
            </div>
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Create Scenario */}
        <div className="lg:col-span-2">
          <div className="card">
            <div className="card-header">
              <h2 className="card-title">Create Scenario</h2>
            </div>
            <div className="card-body">
              <form onSubmit={handleCreateScenario} className="space-y-4">
                <div className="form-field">
                  <label className="form-label">Scenario ID</label>
                  <input
                    type="text"
                    value={newScenario.scenario_id}
                    onChange={(e) =>
                      setNewScenario({
                        ...newScenario,
                        scenario_id: e.target.value,
                      })
                    }
                    className="form-input"
                    placeholder="e.g. scenario:power_disruption_1"
                  />
                </div>
                <div className="form-field">
                  <label className="form-label">Title</label>
                  <input
                    type="text"
                    value={newScenario.title}
                    onChange={(e) =>
                      setNewScenario({ ...newScenario, title: e.target.value })
                    }
                    className="form-input"
                  />
                </div>
                <div className="form-field">
                  <label className="form-label">Description</label>
                  <textarea
                    value={newScenario.description}
                    onChange={(e) =>
                      setNewScenario({
                        ...newScenario,
                        description: e.target.value,
                      })
                    }
                    className="form-textarea"
                    rows={2}
                  />
                </div>
                <div className="form-field">
                  <label className="form-label">Scenario timing assumptions</label>
                  <p className="form-hint text-slate-500">
                    Horizon is the total simulated time. Macro step is the
                    reporting resolution used by the coordinator.
                  </p>
                  <div className="grid grid-cols-2 gap-4 mt-2">
                    <div className="form-field">
                      <label className="form-label">Horizon (seconds)</label>
                      <input
                        type="number"
                        value={newScenario.horizon_seconds}
                        onChange={(e) =>
                          setNewScenario({
                            ...newScenario,
                            horizon_seconds:
                              parseInt(e.target.value) || 3600,
                          })
                        }
                        className="form-input"
                      />
                    </div>
                    <div className="form-field">
                      <label className="form-label">Macro Step (seconds)</label>
                      <input
                        type="number"
                        value={newScenario.macro_step_seconds}
                        onChange={(e) =>
                          setNewScenario({
                            ...newScenario,
                            macro_step_seconds:
                              parseInt(e.target.value) || 300,
                          })
                        }
                        className="form-input"
                      />
                    </div>
                  </div>
                </div>
                <button
                  type="submit"
                  disabled={loading}
                  className="btn btn-primary"
                >
                  {loading ? 'Creating…' : 'Create Scenario'}
                </button>
              </form>
            </div>
          </div>

          {/* Events */}
          <div className="mt-6 card">
            <div className="card-header">
              <h2 className="card-title">Add Event</h2>
            </div>
            <div className="card-body">
              <form onSubmit={handleAddEvent} className="space-y-4">
                <div className="grid grid-cols-2 gap-4">
                  <div className="form-field">
                    <label className="form-label">Event ID</label>
                    <input
                      type="text"
                      value={newEvent.event_id}
                      onChange={(e) =>
                        setNewEvent({ ...newEvent, event_id: e.target.value })
                      }
                      className="form-input"
                      placeholder="e.g. evt:disruption_1"
                    />
                  </div>
                  <div className="form-field">
                    <label className="form-label">Time (seconds)</label>
                    <input
                      type="number"
                      value={newEvent.simulation_time}
                      onChange={(e) =>
                        setNewEvent({
                          ...newEvent,
                          simulation_time:
                            parseFloat(e.target.value) || 0,
                        })
                      }
                      className="form-input"
                    />
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-4">
                  <div className="form-field">
                    <label className="form-label">Event Type</label>
                    <select
                      value={newEvent.event_type}
                      onChange={(e) =>
                        setNewEvent({
                          ...newEvent,
                          event_type: e.target.value as any,
                        })
                      }
                      className="form-select"
                    >
                      <option value="power_disruption">
                        Power Disruption
                      </option>
                      <option value="water_disruption">
                        Water Disruption
                      </option>
                      <option value="road_closure">Road Closure</option>
                      <option value="repair_complete">
                        Repair Complete
                      </option>
                    </select>
                  </div>
                  <div className="form-field">
                    <label className="form-label">Target Asset</label>
                    <input
                      type="text"
                      value={newEvent.target_asset_id}
                      onChange={(e) =>
                        setNewEvent({
                          ...newEvent,
                          target_asset_id: e.target.value,
                        })
                      }
                      className="form-input"
                      placeholder="e.g. asset:pump_ab"
                    />
                  </div>
                </div>
                <div className="form-hint text-slate-500">
                  Events are applied to the scenario in simulation-time order.
                  Select the target asset that experiences the disruption.
                </div>
                <button
                  type="submit"
                  disabled={loading || !selectedScenarioId}
                  className="btn btn-primary"
                >
                  {loading ? 'Adding…' : 'Add Event to Scenario'}
                </button>
              </form>
            </div>
          </div>
        </div>

        {/* Scenario List & Run */}
        <div className="lg:col-span-1">
          <div className="card">
            <div className="card-header flex items-center justify-between">
              <h2 className="card-title">Scenarios</h2>
              <button
                onClick={() => {
                  listScenarios().then((r) => setScenarios(r.data));
                }}
                className="text-xs text-primary-600 hover:text-primary-700 flex items-center gap-1"
              >
                <RefreshCw className="w-3 h-3" /> Refresh
              </button>
            </div>
            <div className="card-body">
              <div className="space-y-2">
                {scenarios.map((s) => (
                  <div
                    key={s.scenario_id}
                    className={`p-3 rounded-lg border cursor-pointer transition-colors ${
                      selectedScenarioId === s.scenario_id
                        ? 'bg-blue-50 border-blue-200'
                        : 'bg-slate-50 border-slate-200 hover:bg-slate-100'
                    }`}
                    onClick={() => setSelectedScenarioId(s.scenario_id)}
                  >
                    <div className="flex justify-between items-start">
                      <div>
                        <div className="font-medium text-slate-900">
                          {s.title}
                        </div>
                        <div className="text-xs text-slate-500 mt-0.5">
                          {s.scenario_id} • {s.event_count} events
                        </div>
                      </div>
                      <div className="text-xs text-slate-400">
                        v{s.version}
                      </div>
                    </div>
                  </div>
                ))}
                {scenarios.length === 0 && (
                  <div className="empty-state py-6">
                    <List className="empty-state-icon" />
                    <p className="empty-state-title">No scenarios yet</p>
                    <p className="empty-state-desc">
                      Create a scenario above to get started.
                    </p>
                  </div>
                )}
              </div>
            </div>
          </div>

          {selectedScenarioId && (
            <div className="mt-6 card">
              <div className="card-header">
                <h2 className="card-title">Selected Scenario</h2>
              </div>
              <div className="card-body">
                <p className="text-sm text-slate-900 font-mono mb-3">
                  {selectedScenarioId}
                </p>
                <div className="mb-3">
                  <label className="form-label">Events ({events.length})</label>
                  <div className="space-y-1 max-h-48 overflow-y-auto">
                    {events.map((e: ScenarioEvent) => (
                      <div
                        key={e.event_id}
                        className="text-xs bg-white p-2 rounded border border-slate-200"
                      >
                        {e.simulation_time}s — {e.event_type} →{' '}
                        {e.target_asset_id}
                      </div>
                    ))}
                    {events.length === 0 && (
                      <div className="text-xs text-slate-400">
                        No events added yet
                      </div>
                    )}
                  </div>
                </div>
                <button
                  onClick={handleRunScenario}
                  disabled={loading}
                  className="btn btn-primary w-full"
                >
                  {loading ? (
                    <>
                      <Play className="w-4 h-4" /> Running…
                    </>
                  ) : (
                    <>
                      <Play className="w-4 h-4" /> Run Scenario
                    </>
                  )}
                </button>
              </div>
            </div>
          )}

          {runResult && (
            <div className="mt-6 card">
              <div className="card-header">
                <h2 className="card-title">Run Complete</h2>
              </div>
              <div className="card-body">
                <div className="space-y-1 text-sm">
                  <div className="flex justify-between">
                    <span className="text-slate-500">Mode</span>
                    <span className="font-mono">{runResult.run_mode}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500">End Time</span>
                    <span className="font-mono">
                      {runResult.simulation_end_time}s
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500">Events Processed</span>
                    <span className="font-mono">
                      {runResult.events_processed}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-500">Run Hash</span>
                    <span className="font-mono text-xs">
                      {runResult.run_hash?.slice(0, 16)}…
                    </span>
                  </div>
                </div>
                {runResult.service_deficits && Object.entries(
                  runResult.service_deficits
                ).length > 0 && (
                  <div className="mt-4">
                    <h3 className="text-xs font-semibold text-slate-600 uppercase tracking-wider mb-2">
                      Service Deficits
                    </h3>
                    <div className="space-y-1">
                      {Object.entries(
                        runResult.service_deficits
                      ).map(([port, deficit]) => (
                        <div
                          key={port}
                          className="text-xs bg-white p-2 rounded border border-slate-200 flex justify-between"
                        >
                          <span>{port}</span>
                          <span className="font-mono">
                            {Number(deficit).toFixed(3)}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
