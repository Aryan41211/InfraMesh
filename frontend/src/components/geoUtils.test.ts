import { describe, it, expect } from 'vitest';
import { assetsToGeoJsonFeatures } from './geoUtils';
import type { Asset } from '../types';

function makeAsset(overrides: Partial<Asset> = {}): Asset {
  return {
    asset_id: 'asset:test:1',
    domain: 'power',
    asset_type: 'bus',
    label: 'Test Bus',
    status: 'active',
    provenance: 'benchmark',
    properties: {},
    ...overrides,
  };
}

describe('assetsToGeoJsonFeatures', () => {
  it('returns an empty array for an empty input', () => {
    expect(assetsToGeoJsonFeatures([])).toEqual([]);
  });

  it('filters out assets without latitude', () => {
    const assets = [
      makeAsset({ properties: { longitude: 73.85 } }),
      makeAsset({
        properties: { latitude: 18.52, longitude: 73.85 },
      }),
    ];
    const features = assetsToGeoJsonFeatures(assets);
    expect(features).toHaveLength(1);
    expect(features[0].properties.id).toBe('asset:test:1');
  });

  it('filters out assets without longitude', () => {
    const assets = [
      makeAsset({ properties: { latitude: 18.52 } }),
      makeAsset({
        properties: { latitude: 18.52, longitude: 73.85 },
      }),
    ];
    const features = assetsToGeoJsonFeatures(assets);
    expect(features).toHaveLength(1);
  });

  it('filters out assets with null latitude or longitude', () => {
    const assets = [
      makeAsset({ properties: { latitude: null, longitude: 73.85 } }),
      makeAsset({ properties: { latitude: 18.52, longitude: null } }),
      makeAsset({
        properties: { latitude: 18.52, longitude: 73.85 },
      }),
    ];
    const features = assetsToGeoJsonFeatures(assets);
    expect(features).toHaveLength(1);
  });

  it('filters out assets with undefined latitude or longitude', () => {
    const assets = [
      makeAsset({ properties: { longitude: 73.85 } }),
      makeAsset({ properties: { latitude: 18.52 } }),
      makeAsset({ properties: {} }),
      makeAsset({
        properties: { latitude: 18.52, longitude: 73.85 },
      }),
    ];
    const features = assetsToGeoJsonFeatures(assets);
    expect(features).toHaveLength(1);
  });

  it('includes assets with valid coordinates', () => {
    const assets = [
      makeAsset({
        asset_id: 'asset:power:bus_1',
        label: 'Bus 1',
        domain: 'power',
        asset_type: 'bus',
        properties: { latitude: 18.52, longitude: 73.85 },
      }),
      makeAsset({
        asset_id: 'asset:water:pump_1',
        label: 'Pump 1',
        domain: 'water',
        asset_type: 'pump',
        properties: { latitude: 18.53, longitude: 73.86 },
      }),
    ];
    const features = assetsToGeoJsonFeatures(assets);
    expect(features).toHaveLength(2);
  });

  it('produces correct GeoJSON feature structure', () => {
    const assets = [
      makeAsset({
        asset_id: 'asset:power:bus_1',
        label: 'Bus 1',
        domain: 'power',
        asset_type: 'bus',
        status: 'active',
        properties: { latitude: 18.52, longitude: 73.85 },
      }),
    ];
    const features = assetsToGeoJsonFeatures(assets);
    expect(features).toHaveLength(1);
    const feature = features[0];
    expect(feature.type).toBe('Feature');
    expect(feature.geometry.type).toBe('Point');
    expect(feature.geometry.coordinates).toEqual([73.85, 18.52]);
    expect(feature.properties.id).toBe('asset:power:bus_1');
    expect(feature.properties.label).toBe('Bus 1');
    expect(feature.properties.domain).toBe('power');
    expect(feature.properties.type).toBe('bus');
    expect(feature.properties.status).toBe('active');
  });

  it('is a pure function: same input produces same output', () => {
    const assets = [
      makeAsset({
        properties: { latitude: 18.52, longitude: 73.85 },
      }),
    ];
    const first = assetsToGeoJsonFeatures(assets);
    const second = assetsToGeoJsonFeatures(assets);
    expect(first).toEqual(second);
    expect(first).not.toBe(second); // new array each call
  });

  it('does not mutate the input array', () => {
    const assets = [
      makeAsset({ properties: { latitude: 18.52, longitude: 73.85 } }),
    ];
    const before = [...assets];
    assetsToGeoJsonFeatures(assets);
    expect(assets).toEqual(before);
  });
});
