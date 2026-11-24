import { randomUUID } from 'node:crypto';
import { expect, type APIRequestContext } from '@playwright/test';

const API_BASE_URL = (
  process.env.PLAYWRIGHT_API_URL ?? 'http://127.0.0.1:8000'
).replace(/\/+$/, '');

export interface AssetFixture {
  asset_id: string;
  domain: string;
  asset_type: string;
  label: string;
  status: string;
  provenance: string;
  properties: Record<string, unknown>;
}

export interface ScenarioFixture {
  scenario_id: string;
  title: string;
  description: string;
  horizon_seconds: number;
  macro_step_seconds: number;
}

export function apiUrl(path: string): string {
  return `${API_BASE_URL}${path.startsWith('/') ? path : `/${path}`}`;
}

export function uniqueFixtureId(prefix: string): string {
  return `${prefix}:${randomUUID()}`;
}

export function uniqueFixtureToken(): string {
  return randomUUID().replace(/-/g, '').slice(0, 12);
}

async function postFixture(
  request: APIRequestContext,
  path: string,
  data?: unknown
): Promise<Record<string, unknown>> {
  const response = await request.post(apiUrl(path), { data });
  const body = await response.text();
  expect(
    response.ok(),
    `${path} fixture failed (${response.status()}): ${body}`
  ).toBeTruthy();
  return body ? (JSON.parse(body) as Record<string, unknown>) : {};
}

export async function createAssetFixture(
  request: APIRequestContext,
  overrides: Partial<AssetFixture> = {}
): Promise<AssetFixture> {
  const fixture: AssetFixture = {
    asset_id: uniqueFixtureId('asset:e2e'),
    domain: 'power',
    asset_type: 'bus',
    label: 'E2E Asset',
    status: 'active',
    provenance: 'benchmark',
    properties: {},
    ...overrides,
  };
  await postFixture(request, '/api/v1/assets/', fixture);
  return fixture;
}

export async function createScenarioFixture(
  request: APIRequestContext,
  overrides: Partial<ScenarioFixture> = {}
): Promise<ScenarioFixture> {
  const fixture: ScenarioFixture = {
    scenario_id: uniqueFixtureId('scenario:e2e'),
    title: 'E2E Scenario',
    description: 'Fixture created by an end-to-end test',
    horizon_seconds: 3600,
    macro_step_seconds: 300,
    ...overrides,
  };
  await postFixture(request, '/api/v1/scenarios/', fixture);
  return fixture;
}

export async function createSimulationFixture(
  request: APIRequestContext
): Promise<string> {
  const result = await postFixture(
    request,
    '/api/v1/simulations/run?horizon_seconds=3600&macro_step_seconds=300&seed=42'
  );
  expect(typeof result.run_id).toBe('string');
  return String(result.run_id);
}
