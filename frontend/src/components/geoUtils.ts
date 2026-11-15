import type { Asset } from '../types';

/**
 * GeoJSON Point feature produced from a water/power/transport asset that
 * has valid geographic coordinates.
 */
export interface GeoJsonPointFeature {
  type: 'Feature';
  geometry: {
    type: 'Point';
    coordinates: [number, number]; // [longitude, latitude]
  };
  properties: {
    id: string;
    label: string;
    domain: string;
    type: string;
    status: string;
  };
}

/**
 * Convert a list of assets into GeoJSON Point features.
 *
 * Only assets whose ``properties.latitude`` and ``properties.longitude`` are
 * numbers are included. Assets without valid coordinates are silently
 * dropped. The output is a pure function of its input: no map, DOM, or
 * side effects are involved, so it can be tested independently of
 * maplibre-gl / WebGL.
 */
export function assetsToGeoJsonFeatures(
  assets: Asset[]
): GeoJsonPointFeature[] {
  return assets
    .filter((a) => {
      const lat =
        typeof a.properties?.latitude === 'number'
          ? a.properties.latitude
          : null;
      const lng =
        typeof a.properties?.longitude === 'number'
          ? a.properties.longitude
          : null;
      return lat != null && lng != null;
    })
    .map((a) => {
      const lat = a.properties?.latitude as number;
      const lng = a.properties?.longitude as number;
      return {
        type: 'Feature' as const,
        geometry: {
          type: 'Point' as const,
          coordinates: [lng, lat],
        },
        properties: {
          id: a.asset_id,
          label: a.label,
          domain: a.domain,
          type: a.asset_type,
          status: a.status,
        },
      };
    });
}
