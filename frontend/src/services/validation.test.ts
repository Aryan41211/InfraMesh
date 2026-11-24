import { describe, expect, it } from 'vitest';
import { SCENARIO_EVENT_TYPE_LABELS } from './validation';

describe('scenario event labels', () => {
  it('describes repair completion as physical repair completion', () => {
    expect(SCENARIO_EVENT_TYPE_LABELS.repair_complete).toBe(
      'Physical Repair Completion'
    );
  });
});
