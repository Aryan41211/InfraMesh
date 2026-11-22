import type { Asset, MapAsset } from '../types';

type GeoSourceAsset = Asset | MapAsset;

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
 * Extract WGS 84 [longitude, latitude] from either the map API response or
 * the legacy asset shape. Invalid, missing, or non-WGS84 values are excluded
 * so no marker can be created from fabricated or misinterpreted coordinates.
 */
function pointCoordinates(asset: GeoSourceAsset): [number, number] | null {
  if ('crs' in asset && asset.crs !== 'EPSG:4326') {
    return null;
  }

  const latitude = 'latitude' in asset ? asset.latitude : asset.properties?.latitude;
  const longitude =
    'longitude' in asset ? asset.longitude : asset.properties?.longitude;

  if (typeof latitude !== 'number' || typeof longitude !== 'number') {
    return null;
  }
  if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) {
    return null;
  }
  if (latitude < -90 || latitude > 90 || longitude < -180 || longitude > 180) {
    return null;
  }

  return [longitude, latitude];
}

/**
 * Convert a list of assets into GeoJSON Point features.
 *
 * Accepts either ``MapAsset`` objects from GET /assets/map or legacy
 * ``Asset`` objects carrying geographic properties. Only valid WGS 84
 * coordinates are included; assets without them are silently dropped. The
 * output is a pure function of its input: no map, DOM, or side effects are
 * involved, so it can be tested independently of maplibre-gl / WebGL.
 */
export function assetsToGeoJsonFeatures(
  assets: GeoSourceAsset[]
): GeoJsonPointFeature[] {
  return assets.flatMap((asset) => {
    const coordinates = pointCoordinates(asset);
    if (coordinates === null) {
      return [];
    }
    return [
      {
        type: 'Feature' as const,
        geometry: {
          type: 'Point' as const,
          coordinates,
        },
        properties: {
          id: asset.asset_id,
          label: asset.label,
          domain: asset.domain,
          type: asset.asset_type,
          status: asset.status,
        },
      },
    ];
  });
}
