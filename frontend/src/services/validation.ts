import { z } from 'zod';

export const scenarioSchema = z.object({
  scenario_id: z.string().min(1, 'Scenario ID is required').max(100, 'Scenario ID too long'),
  title: z.string().min(1, 'Title is required').max(200, 'Title too long'),
  description: z.string().max(1000, 'Description too long').optional().default(''),
  horizon_seconds: z.coerce.number().int().min(60, 'Horizon must be at least 60 seconds').max(86400, 'Horizon too large'),
  macro_step_seconds: z.coerce.number().int().min(1, 'Macro step must be at least 1 second').max(3600, 'Macro step too large'),
});

export type ScenarioFormData = z.infer<typeof scenarioSchema>;

export const scenarioEventSchema = z.object({
  event_id: z.string().min(1, 'Event ID is required').max(100, 'Event ID too long'),
  simulation_time: z.coerce.number().int().min(0, 'Time must be non-negative').max(86400, 'Time too large'),
  event_type: z.enum(['power_disruption', 'water_disruption', 'road_closure', 'repair_complete']),
  target_asset_id: z.string().min(1, 'Target asset is required').max(100, 'Asset ID too long'),
});

export type ScenarioEventFormData = z.infer<typeof scenarioEventSchema>;

export const SCENARIO_EVENT_TYPE_LABELS = {
  power_disruption: 'Power Disruption',
  water_disruption: 'Water Disruption',
  road_closure: 'Road Closure',
  repair_complete: 'Physical Repair Completion',
} as const;
