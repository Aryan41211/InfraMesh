import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Play, List, RefreshCw, Map } from 'lucide-react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import {
  useScenarios,
  useCreateScenario,
  useAddScenarioEvent,
  useRunScenario,
} from '../services/query';
import { scenarioSchema, scenarioEventSchema } from '../services/validation';
import type { ScenarioFormData, ScenarioEventFormData } from '../services/validation';
import type { ScenarioEvent } from '../types';
import { PageHeader } from './ui/PageHeader';
import { ErrorState } from './ui/ErrorState';
import { EmptyState } from './ui/EmptyState';
import { Button } from './ui/Button';
import { ServiceCard } from './ui/ServiceCard';

enum ScenarioStep {
  BUILD = 'build',
  REVIEW = 'review',
}

export function ScenarioBuilder() {
  const {
    data: scenarios = [],
    isLoading: scenariosLoading,
    error: scenariosError,
    refetch: refetchScenarios,
  } = useScenarios();
  const createScenarioMutation = useCreateScenario();
  const addScenarioEventMutation = useAddScenarioEvent();
  const runScenarioMutation = useRunScenario();

  const scenarioForm = useForm<ScenarioFormData>({
    resolver: zodResolver(scenarioSchema) as any,
    defaultValues: {
      scenario_id: '',
      title: '',
      description: '',
      horizon_seconds: 3600,
      macro_step_seconds: 300,
    },
  });

  const eventForm = useForm<ScenarioEventFormData>({
    resolver: zodResolver(scenarioEventSchema) as any,
    defaultValues: {
      event_id: '',
      simulation_time: 0,
      event_type: 'power_disruption',
      target_asset_id: '',
    },
  });

  const [step, setStep] = useState<ScenarioStep>('build');
  const [selectedScenarioId, setSelectedScenarioId] = useState<string>('');
  const [events, setEvents] = useState<ScenarioEvent[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleCreateScenario = async (data: ScenarioFormData) => {
    setError(null);
    setLoading(true);
    try {
      const res = await createScenarioMutation.mutateAsync(data);
      setSelectedScenarioId(res.scenario_id);
      scenarioForm.reset({
        scenario_id: '',
        title: '',
        description: '',
        horizon_seconds: 3600,
        macro_step_seconds: 300,
      });
    } catch (err: any) {
      setError(
        err.response?.data?.detail ||
          'Failed to create scenario. Please try again.'
      );
    } finally {
      setLoading(false);
    }
  };

  const handleAddEvent = async (data: ScenarioEventFormData) => {
    setError(null);
    if (!selectedScenarioId) return;
    setLoading(true);
    try {
      const res = await addScenarioEventMutation.mutateAsync({
        scenarioId: selectedScenarioId,
        event: data,
      });
      setEvents((prev) => [...prev, res]);
      eventForm.reset({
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
      await runScenarioMutation.mutateAsync(selectedScenarioId);
    } catch (err: any) {
      setError(
        err.response?.data?.detail || 'Failed to run scenario. Please try again.'
      );
    } finally {
      setLoading(false);
    }
  };

  const deleteEvent = (eventId: string) => {
    setEvents((prev) => events.filter((e) => e.event_id !== eventId));
  };

  const goToReview = () => {
    setStep('review');
  };

  const goToBuild = () => {
    setStep('build');
  };

  if (scenariosLoading && scenarios.length === 0) {
    return (
      <div className="page p-6 md:p-8">
        <PageHeader
          title="Scenario Builder"
          subtitle="Configure disruption and failure scenarios for infrastructure resilience analysis."
        />
        <div className="flex items-center justify-center h-[400px]">
          <div className="flex items-center gap-2 text-slate-500">
            <RefreshCw aria-hidden="true" className="w-5 h-5 animate-spin" />
            Loading scenarios…
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="page p-6 md:p-8">
      <PageHeader
        title="Scenario Builder"
        subtitle="Configure disruption and failure scenarios for infrastructure resilience analysis."
        onRefresh={() => refetchScenarios()}
        actions={
          <Link
            to="/map"
            className="btn btn-primary btn-sm"
            aria-label="View Map"
          >
            <Map className="w-4 h-4 mr-1" /> View Map
          </Link>
        }
      />

      {scenariosError && (
        <div className="mb-4">
          <ErrorState
            title="Scenario error"
            description={scenariosError?.message || String(scenariosError)}
          />
        </div>
      )}

      {error && (
        <div className="mb-4">
          <ErrorState title="Scenario error" description={error} />
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Create Scenario */}
        <div className="lg:col-span-2">
          <div className="card">
            <div className="card-header flex items-center justify-between">
              <h2 className="card-title">Create Scenario</h2>
            </div>
            <div className="card-body">
              <form
                onSubmit={scenarioForm.handleSubmit(handleCreateScenario)}
                className="space-y-4"
              >
                <div className="form-field">
                  <label htmlFor="scenario-id" className="form-label">
                    Scenario ID
                  </label>
                  <input
                    id="scenario-id"
                    {...scenarioForm.register('scenario_id')}
                    type="text"
                    className={`form-input ${
                      scenarioForm.formState.errors.scenario_id
                        ? 'border-red-500 focus:ring-red-500'
                        : ''
                    }`}
                    placeholder="e.g. scenario:power_disruption_1"
                  />
                  {scenarioForm.formState.errors.scenario_id && (
                    <p className="form-error">{scenarioForm.formState.errors.scenario_id.message}</p>
                  )}
                </div>
                <div className="form-field">
                  <label htmlFor="scenario-title" className="form-label">
                    Title
                  </label>
                  <input
                    id="scenario-title"
                    {...scenarioForm.register('title')}
                    type="text"
                    className={`form-input ${
                      scenarioForm.formState.errors.title
                        ? 'border-red-500 focus:ring-red-500'
                        : ''
                    }`}
                  />
                  {scenarioForm.formState.errors.title && (
                    <p className="form-error">{scenarioForm.formState.errors.title.message}</p>
                  )}
                </div>
                <div className="form-field">
                  <label htmlFor="scenario-description" className="form-label">
                    Description
                  </label>
                  <textarea
                    id="scenario-description"
                    {...scenarioForm.register('description')}
                    className={`form-textarea ${
                      scenarioForm.formState.errors.description
                        ? 'border-red-500 focus:ring-red-500'
                        : ''
                    }`}
                    rows={2}
                  />
                  {scenarioForm.formState.errors.description && (
                    <p className="form-error">{scenarioForm.formState.errors.description.message}</p>
                  )}
                </div>
                <div className="form-field">
                  <label className="form-label">Scenario timing assumptions</label>
                  <p className="form-hint text-slate-500">
                    Horizon is the total simulated time. Macro step is the
                    reporting resolution used by the coordinator.
                  </p>
                  <div className="grid grid-cols-2 gap-4 mt-2">
                    <div className="form-field">
                      <label htmlFor="scenario-horizon" className="form-label">
                        Horizon (seconds)
                      </label>
                      <input
                        id="scenario-horizon"
                        {...scenarioForm.register('horizon_seconds')}
                        type="number"
                        className={`form-input ${
                          scenarioForm.formState.errors.horizon_seconds
                            ? 'border-red-500 focus:ring-red-500'
                            : ''
                        }`}
                      />
                      {scenarioForm.formState.errors.horizon_seconds && (
                        <p className="form-error">{scenarioForm.formState.errors.horizon_seconds.message}</p>
                      )}
                    </div>
                    <div className="form-field">
                      <label htmlFor="scenario-macro-step" className="form-label">
                        Macro Step (seconds)
                      </label>
                      <input
                        id="scenario-macro-step"
                        {...scenarioForm.register('macro_step_seconds')}
                        type="number"
                        className={`form-input ${
                          scenarioForm.formState.errors.macro_step_seconds
                            ? 'border-red-500 focus:ring-red-500'
                            : ''
                        }`}
                      />
                      {scenarioForm.formState.errors.macro_step_seconds && (
                        <p className="form-error">{scenarioForm.formState.errors.macro_step_seconds.message}</p>
                      )}
                    </div>
                  </div>
                </div>
                <button
                  type="submit"
                  disabled={
                    loading ||
                    createScenarioMutation.isPending ||
                    scenarioForm.formState.isSubmitting
                  }
                  className="btn btn-primary"
                >
                  {loading ||
                  createScenarioMutation.isPending ||
                  scenarioForm.formState.isSubmitting ? (
                    'Creating…'
                  ) : (
                    'Create Scenario'
                  )}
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
              <form
                onSubmit={eventForm.handleSubmit(handleAddEvent)}
                className="space-y-4"
              >
                <div className="grid grid-cols-2 gap-4">
                  <div className="form-field">
                    <label htmlFor="event-id" className="form-label">
                      Event ID
                    </label>
                    <input
                      id="event-id"
                      {...eventForm.register('event_id')}
                      type="text"
                      className={`form-input ${
                        eventForm.formState.errors.event_id
                          ? 'border-red-500 focus:ring-red-500'
                          : ''
                      }`}
                      placeholder="e.g. evt:disruption_1"
                    />
                    {eventForm.formState.errors.event_id && (
                      <p className="form-error">{eventForm.formState.errors.event_id.message}</p>
                    )}
                  </div>
                  <div className="form-field">
                    <label htmlFor="event-time" className="form-label">
                      Time (seconds)
                    </label>
                    <input
                      id="event-time"
                      {...eventForm.register('simulation_time')}
                      type="number"
                      className={`form-input ${
                        eventForm.formState.errors.simulation_time
                          ? 'border-red-500 focus:ring-red-500'
                          : ''
                      }`}
                    />
                    {eventForm.formState.errors.simulation_time && (
                      <p className="form-error">{eventForm.formState.errors.simulation_time.message}</p>
                    )}
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-4">
                  <div className="form-field">
                    <label htmlFor="event-type" className="form-label">
                      Event Type
                    </label>
                    <select
                      id="event-type"
                      {...eventForm.register('event_type')}
                      className={`form-select ${
                        eventForm.formState.errors.event_type
                          ? 'border-red-500 focus:ring-red-500'
                          : ''
                      }`}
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
                    {eventForm.formState.errors.event_type && (
                      <p className="form-error">{eventForm.formState.errors.event_type.message}</p>
                    )}
                  </div>
                  <div className="form-field">
                    <label htmlFor="event-target-asset" className="form-label">
                      Target Asset
                    </label>
                    <input
                      id="event-target-asset"
                      {...eventForm.register('target_asset_id')}
                      type="text"
                      className={`form-input ${
                        eventForm.formState.errors.target_asset_id
                          ? 'border-red-500 focus:ring-red-500'
                          : ''
                      }`}
                      placeholder="e.g. asset:pump_ab"
                    />
                    {eventForm.formState.errors.target_asset_id && (
                      <p className="form-error">{eventForm.formState.errors.target_asset_id.message}</p>
                    )}
                  </div>
                </div>
                <div className="form-hint text-slate-500">
                  Events are applied to the scenario in simulation-time order.
                  Select the target asset that experiences the disruption.
                </div>
                <button
                  type="submit"
                  disabled={
                    loading ||
                    addScenarioEventMutation.isPending ||
                    !selectedScenarioId ||
                    eventForm.formState.isSubmitting
                  }
                  className="btn btn-primary"
                >
                  {loading ||
                  addScenarioEventMutation.isPending ||
                  eventForm.formState.isSubmitting ? (
                    'Adding…'
                  ) : (
                    'Add Event to Scenario'
                  )}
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
                onClick={() => refetchScenarios()}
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
                    role="button"
                    tabIndex={0}
                    className={`p-3 rounded-lg border cursor-pointer transition-colors ${
                      selectedScenarioId === s.scenario_id
                        ? 'bg-blue-50 border-blue-200'
                        : 'bg-slate-50 border-slate-200 hover:bg-slate-100'
                    }`}
                    onClick={() => setSelectedScenarioId(s.scenario_id)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        setSelectedScenarioId(s.scenario_id);
                      }
                    }}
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
                    <List aria-hidden="true" className="empty-state-icon" />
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
                        className="text-xs bg-white p-2 rounded border border-slate-200 flex items-center gap-2"
                      >
                        <span className="font-mono text-slate-600">
                          {e.simulation_time}s
                        </span>
                        <span className="text-slate-500">→</span>
                        <span className="text-sm">{e.event_type}</span>
                        <span className="text-slate-500">→</span>
                        <span className="font-mono text-slate-600">
                          {e.target_asset_id}
                        </span>
                        <button
                          onClick={() => deleteEvent(e.event_id)}
                          className="ml-auto text-slate-400 hover:text-red-600 hover:bg-red-50 rounded px-2"
                          aria-label="Delete event"
                        >
                          ✕
                        </button>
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
                  disabled={
                    loading ||
                    runScenarioMutation.isPending
                  }
                  className="btn btn-primary w-full"
                >
                  {loading ||
                  runScenarioMutation.isPending ? (
                    <>
                      <Play aria-hidden="true" className="w-4 h-4" /> Running…
                    </>
                    ) : (
                    <>
                      <Play aria-hidden="true" className="w-4 h-4" /> Run Scenario
                    </>
                  )}
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export default ScenarioBuilder;