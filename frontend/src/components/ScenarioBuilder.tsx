import { useEffect, useState } from 'react';
import { Plus, Play, Clock } from 'lucide-react';
import {
  createScenario,
  addScenarioEvent,
  runScenario,
  listScenarios,
} from '../services/api';
import type { Scenario, ScenarioEvent } from '../types';

export function ScenarioBuilder() {
  const [scenarios, setScenarios] = useState<any[]>([]);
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

  useEffect(() => {
    listScenarios().then((r) => setScenarios(r.data));
  }, []);

  const handleCreateScenario = async (e: React.FormEvent) => {
    e.preventDefault();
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
    } catch (err) {
      alert('Failed to create scenario');
    } finally {
      setLoading(false);
    }
  };

  const handleAddEvent = async (e: React.FormEvent) => {
    e.preventDefault();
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
    } catch (err) {
      alert('Failed to add event');
    } finally {
      setLoading(false);
    }
  };

  const handleRunScenario = async () => {
    if (!selectedScenarioId) return;
    setLoading(true);
    try {
      const res = await runScenario(selectedScenarioId);
      setRunResult(res.data);
    } catch (err) {
      alert('Failed to run scenario');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="p-8">
      <h1 className="text-2xl font-bold mb-6">Scenario Builder</h1>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Create Scenario */}
        <div className="lg:col-span-2">
          <div className="bg-white p-6 rounded-lg shadow border border-slate-200">
            <h2 className="text-lg font-bold mb-4">Create Scenario</h2>
            <form onSubmit={handleCreateScenario} className="space-y-4">
              <div>
                <label className="block text-sm font-medium mb-1">Scenario ID</label>
                <input
                  type="text"
                  value={newScenario.scenario_id}
                  onChange={(e) =>
                    setNewScenario({
                      ...newScenario,
                      scenario_id: e.target.value,
                    })
                  }
                  className="w-full border border-slate-300 p-2 rounded-lg focus:ring-2 focus:ring-blue-500"
                  placeholder="e.g. scenario:power_disruption_1"
                />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">Title</label>
                <input
                  type="text"
                  value={newScenario.title}
                  onChange={(e) =>
                    setNewScenario({ ...newScenario, title: e.target.value })
                  }
                  className="w-full border border-slate-300 p-2 rounded-lg focus:ring-2 focus:ring-blue-500"
                />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1">Description</label>
                <textarea
                  value={newScenario.description}
                  onChange={(e) =>
                    setNewScenario({
                      ...newScenario,
                      description: e.target.value,
                    })
                  }
                  className="w-full border border-slate-300 p-2 rounded-lg focus:ring-2 focus:ring-blue-500"
                  rows={2}
                />
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium mb-1">
                    Horizon (seconds)
                  </label>
                  <input
                    type="number"
                    value={newScenario.horizon_seconds}
                    onChange={(e) =>
                      setNewScenario({
                        ...newScenario,
                        horizon_seconds: parseInt(e.target.value) || 3600,
                      })
                    }
                    className="w-full border border-slate-300 p-2 rounded-lg focus:ring-2 focus:ring-blue-500"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium mb-1">
                    Macro Step (seconds)
                  </label>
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
                    className="w-full border border-slate-300 p-2 rounded-lg focus:ring-2 focus:ring-blue-500"
                  />
                </div>
              </div>
              <button
                type="submit"
                disabled={loading}
                className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50"
              >
                {loading ? 'Creating...' : 'Create Scenario'}
              </button>
            </form>
          </div>

          {/* Events */}
          <div className="mt-6 bg-white p-6 rounded-lg shadow border border-slate-200">
            <h2 className="text-lg font-bold mb-4">Add Event</h2>
            <form onSubmit={handleAddEvent} className="space-y-4">
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium mb-1">Event ID</label>
                  <input
                    type="text"
                    value={newEvent.event_id}
                    onChange={(e) =>
                      setNewEvent({ ...newEvent, event_id: e.target.value })
                    }
                    className="w-full border border-slate-300 p-2 rounded-lg focus:ring-2 focus:ring-blue-500"
                    placeholder="e.g. evt:disruption_1"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium mb-1">
                    Time (seconds)
                  </label>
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
                    className="w-full border border-slate-300 p-2 rounded-lg focus:ring-2 focus:ring-blue-500"
                  />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium mb-1">
                    Event Type
                  </label>
                  <select
                    value={newEvent.event_type}
                    onChange={(e) =>
                      setNewEvent({
                        ...newEvent,
                        event_type: e.target.value as any,
                      })
                    }
                    className="w-full border border-slate-300 p-2 rounded-lg focus:ring-2 focus:ring-blue-500"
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
                <div>
                  <label className="block text-sm font-medium mb-1">
                    Target Asset
                  </label>
                  <input
                    type="text"
                    value={newEvent.target_asset_id}
                    onChange={(e) =>
                      setNewEvent({
                        ...newEvent,
                        target_asset_id: e.target.value,
                      })
                    }
                    className="w-full border border-slate-300 p-2 rounded-lg focus:ring-2 focus:ring-blue-500"
                    placeholder="e.g. asset:pump_ab"
                  />
                </div>
              </div>
              <button
                type="submit"
                disabled={loading || !selectedScenarioId}
                className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50"
              >
                {loading ? 'Adding...' : 'Add Event to Scenario'}
              </button>
            </form>
          </div>
        </div>

        {/* Scenario List & Run */}
        <div className="lg:col-span-1">
          <div className="bg-white p-6 rounded-lg shadow border border-slate-200">
            <h2 className="text-lg font-bold mb-4">Scenarios</h2>
            <div className="space-y-2">
              {scenarios.map((s: any) => (
                <div
                  key={s.scenario_id}
                  className={`p-3 rounded-lg border cursor-pointer ${
                    selectedScenarioId === s.scenario_id
                      ? 'bg-blue-50 border-blue-200'
                      : 'bg-slate-50 border-slate-200 hover:bg-slate-100'
                  }`}
                  onClick={() => setSelectedScenarioId(s.scenario_id)}
                >
                  <div className="flex justify-between items-start">
                    <div>
                      <div className="font-medium">{s.title}</div>
                      <div className="text-xs text-slate-500">
                        {s.scenario_id} • {s.event_count} events
                      </div>
                    </div>
                    <div className="text-xs text-slate-400">{s.version}</div>
                  </div>
                </div>
              ))}
              {scenarios.length === 0 && (
                <div className="text-center text-slate-500 py-4 text-sm">
                  No scenarios yet. Create one above.
                </div>
              )}
            </div>
          </div>

          {selectedScenarioId && (
            <div className="mt-6 bg-blue-50 p-4 rounded-lg border border-blue-200">
              <h3 className="font-medium text-blue-900 mb-3">
                Selected: {selectedScenarioId}
              </h3>
              <div className="mb-3">
                <label className="block text-xs font-medium text-blue-700 mb-1">
                  Events ({events.length})
                </label>
                <div className="space-y-1">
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
                className="w-full px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50 flex items-center justify-center gap-2"
              >
                {loading ? (
                  <>
                    <Play className="w-4 h-4" /> Running...
                  </>
                ) : (
                  <>
                    <Play className="w-4 h-4" /> Run Scenario
                  </>
                )}
              </button>
            </div>
          )}

          {runResult && (
            <div className="mt-6 bg-green-50 p-4 rounded-lg border border-green-200">
              <h3 className="font-medium text-green-900 mb-3">
                Run Complete
              </h3>
              <div className="space-y-1 text-sm">
                <div>
                  <span className="font-medium">Mode:</span>{' '}
                  {runResult.run_mode}
                </div>
                <div>
                  <span className="font-medium">End Time:</span>{' '}
                  {runResult.simulation_end_time}s
                </div>
                <div>
                  <span className="font-medium">Events Processed:</span>{' '}
                  {runResult.events_processed}
                </div>
                <div>
                  <span className="font-medium">Run Hash:</span>{' '}
                  {runResult.run_hash?.slice(0, 16)}...
                </div>
              </div>
              <div className="mt-3">
                <h4 className="text-xs font-medium text-green-700 mb-2">
                  Service Deficits
                </h4>
                <div className="space-y-1">
                  {Object.entries(
                    runResult.service_deficits || {}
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
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
