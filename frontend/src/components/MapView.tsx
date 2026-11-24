import { Component, useEffect, useRef, useState, useCallback } from 'react';
import type { ErrorInfo, ReactNode } from 'react';
import { useMapAssets } from '../services/query';
import type { MapAsset } from '../types';
import { assetsToGeoJsonFeatures } from './geoUtils';
import maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';

const DOMAIN_COLORS: Record<string, string> = {
  power: '#d97706',
  water: '#0ea5e9',
  transport: '#0891b2',
  facility: '#b45309',
};
const HIDDEN_DOMAIN_COLOR = '#6b7280';
const DEMO_TILE_NOTICE =
  'Basemap uses public demo tiles unless VITE_MAPLIBRE_STYLE_URL is configured.';

const DEFAULT_CENTER = [73.85, 18.52] as [number, number];
const DEFAULT_ZOOM = 11;

function hasCoordinates(asset: MapAsset): boolean {
  return (
    asset.crs === 'EPSG:4326' &&
    typeof asset.latitude === 'number' &&
    Number.isFinite(asset.latitude) &&
    asset.latitude >= -90 &&
    asset.latitude <= 90 &&
    typeof asset.longitude === 'number' &&
    Number.isFinite(asset.longitude) &&
    asset.longitude >= -180 &&
    asset.longitude <= 180
  );
}

function nonMappableReason(asset: MapAsset): string | null {
  if (hasCoordinates(asset)) return null;
  if (asset.crs !== 'EPSG:4326') return 'unsupported CRS';
  if (
    typeof asset.latitude !== 'number' ||
    typeof asset.longitude !== 'number' ||
    !Number.isFinite(asset.latitude) ||
    !Number.isFinite(asset.longitude)
  ) {
    return 'missing coordinates';
  }
  return 'out-of-range coordinates';
}

function assetErrorMessage(error: unknown): string {
  const detail = (error as { response?: { data?: { detail?: unknown } } })
    ?.response?.data?.detail;
  if (typeof detail === 'string' && detail.trim()) return detail;
  if (error instanceof Error && error.message) return error.message;
  return 'Failed to load assets for the map.';
}

class MapViewErrorBoundary extends Component<
  { children: ReactNode },
  { hasError: boolean }
> {
  state = { hasError: false };

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('MapView render error:', error, info);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="page p-6 md:p-8">
          <div className="alert alert-error">
            <p className="alert-title">Map workspace unavailable</p>
            <p className="alert-desc">
              The map could not be rendered. Other pages remain available.
            </p>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

export function MapView() {
  return (
    <MapViewErrorBoundary>
      <MapViewContent />
    </MapViewErrorBoundary>
  );
}

function MapViewContent() {
  const mapRef = useRef<HTMLDivElement | null>(null);
  const mapInstanceRef = useRef<maplibregl.Map | null>(null);
  const assetsRef = useRef<MapAsset[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [mapError, setMapError] = useState<string | null>(null);
  const [mapInitToken, setMapInitToken] = useState(0);
  const [selectedDomain, setSelectedDomain] = useState<string>('all');
  const [selectedAsset, setSelectedAsset] = useState<MapAsset | null>(null);

  const {
    data: assets = [],
    isLoading: assetsLoading,
    isError: assetsFailed,
    error: assetsError,
    refetch: refetchAssets,
  } = useMapAssets();

  useEffect(() => {
    assetsRef.current = assets;
  }, [assets]);

  const assetsErrorText = assetsFailed ? assetErrorMessage(assetsError) : null;

  // Initialize map. The asset ref gives MapLibre's load callback current data
  // without making the callback depend on the query result.
  const initMap = useCallback(() => {
    const container = mapRef.current;
    if (!container || mapInstanceRef.current) return;

    try {
      const map = new maplibregl.Map({
        container,
        style:
          import.meta.env.VITE_MAPLIBRE_STYLE_URL ||
          'https://demotiles.maplibre.org/style.json',
        center: DEFAULT_CENTER,
        zoom: DEFAULT_ZOOM,
        interactive: true,
      });
      mapInstanceRef.current = map;

      map.on('load', () => {
        setLoaded(true);
        setMapError(null);
        const mappableAssets = assetsRef.current.filter(hasCoordinates);
        if (mappableAssets.length > 0) {
          const bounds = new maplibregl.LngLatBounds();
          mappableAssets.forEach((asset) => {
            bounds.extend([asset.longitude as number, asset.latitude as number]);
          });
          map.fitBounds(bounds, { padding: 50, duration: 0 });
        }
      });

      map.on('error', (event) => {
        console.error('MapLibre error:', event);
        setMapError(
          'Map tiles failed to load. The map service may be unavailable.'
        );
      });
    } catch (err) {
      console.error('Failed to initialize MapLibre:', err);
      setMapError('Unable to initialize the map. WebGL may not be supported.');
    }
  }, []);

  useEffect(() => {
    initMap();
    return () => {
      const map = mapInstanceRef.current;
      if (map) {
        map.remove();
        mapInstanceRef.current = null;
      }
    };
  }, [initMap, mapInitToken]);

  const retryMap = useCallback(() => {
    const map = mapInstanceRef.current;
    if (map) {
      map.remove();
      mapInstanceRef.current = null;
    }
    setLoaded(false);
    setMapError(null);
    setMapInitToken((token) => token + 1);
  }, []);

  // Resize map on viewport/container changes (sidebar toggle, rotation, etc.)
  useEffect(() => {
    const map = mapInstanceRef.current;
    if (!map) return;
    const handleResize = () => map.resize();
    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, [mapInstanceRef.current]);

  // Memoized click handler so the layer effect can add/remove it cleanly.
  // Without this, every effect re-run would stack another `map.on('click')`
  // listener without ever removing the previous one (listener leak).
  const handleAssetClick = useCallback(
    (e: maplibregl.MapMouseEvent & { features?: maplibregl.GeoJSONFeature[] }) => {
      const map = mapInstanceRef.current;
      if (!map) return;
      const feature = e.features?.[0];
      if (feature && feature.geometry && feature.geometry.type === 'Point') {
        const geometry = feature.geometry as {
          type: 'Point';
          coordinates: [number, number];
        };
        const coords = geometry.coordinates;
        const assetId = feature.properties.id as string;
        const asset = assetsRef.current.find((a) => a.asset_id === assetId);
        if (asset) {
          setSelectedAsset(asset);
          map.flyTo({
            center: coords as [number, number],
            zoom: 15,
          });
        }
      }
    },
    []
  );

  // Render assets when map is loaded
  useEffect(() => {
    const map = mapInstanceRef.current;
    if (!loaded || !map || assetsLoading) return;

    // Remove existing layer and any stale click listeners first
    map.off('click', 'assets-layer', handleAssetClick);
    if (map.getLayer('assets-layer')) {
      map.removeLayer('assets-layer');
    }
    if (map.getSource('assets')) {
      map.removeSource('assets');
    }

    // Filter assets: only those with valid coordinates
    const mappableAssets = assets.filter(hasCoordinates);

    const domainFiltered =
      selectedDomain === 'all'
        ? mappableAssets
        : mappableAssets.filter((a) => a.domain === selectedDomain);

    if (domainFiltered.length === 0) {
      return;
    }

    const features = assetsToGeoJsonFeatures(domainFiltered);

    map.addSource('assets', {
      type: 'geojson',
      data: {
        type: 'FeatureCollection',
        features,
      },
    });

    const domainMatch: (string | string[])[] = [
      'match',
      ['get', 'domain'],
    ];
    for (const [domain, color] of Object.entries(DOMAIN_COLORS)) {
      domainMatch.push(domain, color);
    }
    domainMatch.push(HIDDEN_DOMAIN_COLOR);

    map.addLayer({
      id: 'assets-layer',
      type: 'circle',
      source: 'assets',
      paint: {
        'circle-color': domainMatch as unknown as maplibregl.ExpressionSpecification,
        'circle-radius': 8,
        'circle-stroke-color': '#ffffff',
        'circle-stroke-width': 2,
      },
    });

    // Click handler for asset selection
    map.on('click', 'assets-layer', handleAssetClick);

    return () => {
      map.off('click', 'assets-layer', handleAssetClick);
      if (map.getLayer('assets-layer')) {
        map.removeLayer('assets-layer');
      }
      if (map.getSource('assets')) {
        map.removeSource('assets');
      }
    };
  }, [loaded, assets, assetsLoading, selectedDomain, handleAssetClick]);

  const mappableCount = assets.filter(hasCoordinates).length;

  const nonMappableCount = assets.length - mappableCount;

  const allLayersHidden = selectedDomain === 'hidden';
  const domainAssetCount =
    selectedDomain === 'all' || allLayersHidden
      ? mappableCount
      : assets.filter(
          (asset) => hasCoordinates(asset) && asset.domain === selectedDomain
        ).length;
  const filterEmpty =
    selectedDomain !== 'all' &&
    !allLayersHidden &&
    domainAssetCount === 0 &&
    mappableCount > 0;

  const reasonCounts = assets.reduce<Record<string, number>>((acc, asset) => {
    const reason = nonMappableReason(asset);
    if (reason) acc[reason] = (acc[reason] ?? 0) + 1;
    return acc;
  }, {});
  const reasonEntries = Object.entries(reasonCounts).filter(([, count]) => count > 0);

  return (
    <div className="page p-6 md:p-8">
      <div className="page-header">
        <div className="page-header-content">
          <h1 className="page-title">Infrastructure Map</h1>
          <p className="page-subtitle">
            Geographic view of registered infrastructure assets across power,
            water, and transport domains.
          </p>
        </div>
        <div className="page-actions">
          <button
            onClick={() => {
              const map = mapInstanceRef.current;
              if (map) {
                map.easeTo({ center: DEFAULT_CENTER, zoom: DEFAULT_ZOOM });
              }
            }}
            className="btn btn-ghost btn-sm"
            disabled={!loaded || mapError !== null}
          >
            Reset View
          </button>
        </div>
      </div>

      <p className="text-xs text-slate-500 mb-3">{DEMO_TILE_NOTICE}</p>

      {/* Map load error */}
      {mapError && (
        <div className="mb-4">
          <div className="alert alert-error">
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
              <p className="alert-title">Map unavailable</p>
              <p className="alert-desc">{mapError}</p>
              <button
                onClick={retryMap}
                className="btn btn-primary btn-sm mt-3"
              >
                <RefreshCwIcon className="w-4 h-4" /> Retry
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Assets load error */}
      {assetsErrorText && (
        <div className="mb-4">
          <div className="alert alert-error">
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
              <p className="alert-title">Unable to load map assets</p>
              <p className="alert-desc">{assetsErrorText}</p>
              <button
                onClick={() => void refetchAssets()}
                className="btn btn-primary btn-sm mt-3"
              >
                <RefreshCwIcon className="w-4 h-4" /> Retry
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Map canvas + controls */}
      <div className="card h-[600px] relative overflow-hidden">
        <div
          id="maplibre-map"
          ref={mapRef}
          className="absolute inset-0"
          aria-label="Infrastructure map"
        />
        {!loaded && !mapError && (
          <div className="absolute inset-0 flex items-center justify-center bg-white/90 backdrop-blur-sm z-10">
            <div className="flex flex-col items-center gap-2 text-slate-500">
              <RefreshCwIcon className="w-6 h-6 animate-spin" />
              <span className="text-sm">Loading map…</span>
            </div>
          </div>
        )}
        {loaded && !mapError && allLayersHidden && (
          <div className="absolute inset-0 flex items-center justify-center bg-white/90 backdrop-blur-sm z-10">
            <div className="text-center text-slate-500">
              <p className="text-sm">All asset layers are hidden.</p>
              <p className="text-xs mt-1">
                Select a domain layer to show registered assets again.
              </p>
            </div>
          </div>
        )}
        {loaded && !mapError && filterEmpty && (
          <div className="absolute inset-0 flex items-center justify-center bg-white/90 backdrop-blur-sm z-10">
            <div className="text-center text-slate-500">
              <p className="text-sm">No assets match this domain filter.</p>
              <p className="text-xs mt-1">
                Choose “All Domains” or another layer.
              </p>
            </div>
          </div>
        )}
        {loaded && !mapError && mappableCount === 0 && assets.length > 0 && (
          <div className="absolute inset-0 flex items-center justify-center bg-white/90 backdrop-blur-sm z-10">
            <div className="text-center text-slate-500">
              <svg
                xmlns="http://www.w3.org/2000/svg"
                className="w-8 h-8 mx-auto mb-2 text-slate-400"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
                strokeWidth={2}
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4M4 7c0-2.21-3.582-4-8-4S0 4.79 0 7"
                />
              </svg>
              <p className="text-sm">No assets with geographic coordinates.</p>
            </div>
          </div>
        )}
        {loaded && !mapError && assets.length === 0 && (
          <div className="absolute inset-0 flex items-center justify-center bg-white/90 backdrop-blur-sm z-10">
            <div className="text-center text-slate-500">
              <svg
                xmlns="http://www.w3.org/2000/svg"
                className="w-8 h-8 mx-auto mb-2 text-slate-400"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
                strokeWidth={2}
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  d="M4 7v10c0 2.21 3.582 4 8 4s8-1.79 8-4V7M4 7c0 2.21 3.582 4 8 4s8-1.79 8-4M4 7c0-2.21-3.582-4-8-4S0 4.79 0 7"
                />
              </svg>
              <p className="text-sm">No assets to display.</p>
            </div>
          </div>
        )}

        {/* Map controls */}
        <div className="absolute top-4 left-4 z-20 flex flex-col gap-2">
          <div className="bg-white rounded-lg shadow border border-slate-200 p-1">
            <button
              onClick={() => {
                const map = mapInstanceRef.current;
                if (map) {
                  const z = map.getZoom();
                  map.easeTo({ zoom: z + 1 });
                }
              }}
              className="w-8 h-8 flex items-center justify-center text-slate-600 hover:bg-slate-50 hover:text-slate-900 rounded"
              aria-label="Zoom in"
            >
              <PlusIcon className="w-4 h-4" aria-hidden="true" />
            </button>
            <button
              onClick={() => {
                const map = mapInstanceRef.current;
                if (map) {
                  const z = map.getZoom();
                  map.easeTo({ zoom: z - 1 });
                }
              }}
              className="w-8 h-8 flex items-center justify-center text-slate-600 hover:bg-slate-50 hover:text-slate-900 rounded"
              aria-label="Zoom out"
            >
              <MinusIcon aria-hidden="true" />
            </button>
          </div>
        </div>

        <div className="absolute bottom-4 right-4 z-20 flex flex-col gap-2">
          <button
            onClick={() => {
              const map = mapInstanceRef.current;
              if (map) {
                map.easeTo({ center: DEFAULT_CENTER, zoom: DEFAULT_ZOOM });
              }
            }}
            disabled={!loaded || mapError !== null}
            className="btn btn-secondary btn-sm"
          >
            <RefreshCwIcon className="w-4 h-4" /> Reset
          </button>
        </div>

        {/* Domain filter */}
        <div className="absolute top-4 right-4 z-20">
          <div className="bg-white rounded-lg shadow border border-slate-200 p-1">
            <select
              aria-label="Filter by domain"
              value={selectedDomain}
              onChange={(e) => setSelectedDomain(e.target.value)}
              className="form-select text-sm"
            >
              <option value="all">All Domains</option>
              <option value="power">Power</option>
              <option value="water">Water</option>
              <option value="transport">Transport</option>
              <option value="facility">Facility</option>
            </select>
          </div>
        </div>

        {/* Layer legend */}
        <div className="absolute bottom-4 left-4 z-20">
          <div className="bg-white rounded-lg shadow border border-slate-200 p-3">
            <div className="flex items-center gap-2 mb-1">
              <span className="text-xs font-semibold text-slate-600">Layers</span>
            </div>
            {Object.entries(DOMAIN_COLORS).map(([domain, color]) => {
              const isActive = selectedDomain === domain;
              return (
                <button
                  key={domain}
                  role="switch"
                  aria-pressed={isActive}
                  type="button"
                  onClick={() => setSelectedDomain(isActive ? 'all' : domain)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      setSelectedDomain(isActive ? 'all' : domain);
                    }
                  }}
                  className="flex items-center gap-2 cursor-pointer hover:bg-slate-50 rounded p-1 focus-visible:bg-blue-50 focus-visible:text-white"
                >
                  <div className="w-4 h-4 rounded-full border border-slate-300" style={{ backgroundColor: color }} />
                  <span className="text-xs text-slate-700 font-medium">
                    {domain.charAt(0).toUpperCase() + domain.slice(1)}
                  </span>
                </button>
              );
            })}
            <div className="mt-1 pt-1 border-t border-slate-200 flex items-center gap-2">
              <span className="text-xs font-semibold text-slate-600">Hidden</span>
              <span
                role="img"
                aria-label="Hidden domain marker color"
                className="w-4 h-4 rounded-full border border-slate-300"
                style={{ backgroundColor: HIDDEN_DOMAIN_COLOR }}
              />
              <div className="flex items-center gap-1">
                <label className="flex items-center gap-1 cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={selectedDomain === 'hidden'}
                    onChange={(e) => setSelectedDomain(e.target.checked ? 'hidden' : 'all')}
                    className="w-4 h-4 text-blue-600 rounded border-slate-300"
                  />
                  <span className="text-xs text-slate-600">Hide all</span>
                </label>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Asset count summary below map */}
      <div className="mt-4">
        <div className="flex flex-wrap gap-4 text-sm text-slate-500">
          <span>
            {mappableCount} mappable{assets.length > 0 ? ` of ${assets.length}` : ''}
          </span>
          {nonMappableCount > 0 && (
            <span className="flex flex-wrap items-center gap-1 text-amber-700">
              <svg xmlns="http://www.w3.org/2000/svg" className="w-3 h-3" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
              {nonMappableCount} not mappable
              {reasonEntries.map(([reason, count]) => (
                <span key={reason} className="ml-2">
                  {count} {reason}
                </span>
              ))}
            </span>
          )}
        </div>
      </div>

      {/* Asset detail panel */}
      {selectedAsset && (
        <div className="card mt-4">
          <div className="card-header flex justify-between items-center mb-4">
            <h2 className="card-title">Asset Details</h2>
            <button
              onClick={() => setSelectedAsset(null)}
              className="text-xs text-slate-500 hover:text-slate-900"
            >
              Close
            </button>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="space-y-3">
              <p className="text-xs font-semibold text-slate-500 uppercase">
                Asset ID
              </p>
              <p className="font-mono text-sm">{selectedAsset.asset_id}</p>
              <p className="text-xs font-semibold text-slate-500 uppercase mt-3">
                Label
              </p>
              <p className="text-sm">{selectedAsset.label}</p>
              <p className="text-xs font-semibold text-slate-500 uppercase mt-3">
                Domain
              </p>
              <p className="text-sm">
                {selectedAsset.domain.charAt(0).toUpperCase() + selectedAsset.domain.slice(1)}
              </p>
            </div>
            <div className="space-y-3">
              <p className="text-xs font-semibold text-slate-500 uppercase">
                Type
              </p>
              <p className="text-sm">{selectedAsset.asset_type}</p>
              <p className="text-xs font-semibold text-slate-500 uppercase mt-3">
                Status
              </p>
              <span className={`text-xs font-medium border px-2 py-0.5 rounded ${selectedAsset.status === 'active' ? 'bg-green-50 text-green-700 border-green-200' : 'bg-slate-50 text-slate-700 border-slate-200'}`}>
                {selectedAsset.status.charAt(0).toUpperCase() + selectedAsset.status.slice(1)}
              </span>
              <p className="text-xs font-semibold text-slate-500 uppercase mt-3">
                Provenance
              </p>
              <p className="text-sm">{selectedAsset.provenance}</p>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function RefreshCwIcon({ className }: { className?: string }) {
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

function PlusIcon({ className }: { className?: string }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      fill="none"
      viewBox="0 0 24 24"
      stroke="currentColor"
      strokeWidth={2}
      aria-hidden="true"
    >
      <path strokeLinecap="round" strokeLinejoin="round" d="M12 4v16m8-8H4" />
    </svg>
  );
}

function MinusIcon() {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      className="w-4 h-4"
      fill="none"
      viewBox="0 0 24 24"
      stroke="currentColor"
      strokeWidth={2}
      aria-hidden="true"
    >
      <path strokeLinecap="round" strokeLinejoin="round" d="M20 12H4" />
    </svg>
  );
}