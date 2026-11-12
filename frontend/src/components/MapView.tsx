import { useEffect, useRef, useState } from 'react';
import { listAssets } from '../services/api';
import type { Asset } from '../types';
import maplibregl from 'maplibre-gl';

const DOMAIN_COLORS: Record<string, string> = {
  power: '#3b82f6',
  water: '#0ea5e9',
  transport: '#10b981',
  facility: '#f59e0b',
};

export function MapView() {
  const mapRef = useRef<HTMLDivElement | null>(null);
  const mapInstanceRef = useRef<maplibregl.Map | null>(null);
  const [assets, setAssets] = useState<Asset[]>([]);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    listAssets().then((r) => setAssets(r.data));
  }, []);

  useEffect(() => {
    if (!mapRef.current || loaded) return;

    const map = new maplibregl.Map({
      container: mapRef.current,
      style:
        'https://demotiles.maplibre.org/style.json', // Free ODbL-compliant style
      center: [73.85, 18.52], // Pune, India (approximate)
      zoom: 11,
    });

    map.on('load', () => {
      mapInstanceRef.current = map;
      setLoaded(true);
      addAssetsToMap(map, assets);
    });

    return () => {
      map.remove();
      mapInstanceRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (mapInstanceRef.current && loaded) {
      addAssetsToMap(mapInstanceRef.current, assets);
    }
  }, [assets, loaded]);

  const addAssetsToMap = (map: maplibregl.Map, assets: Asset[]) => {
    // Clear existing markers/layers
    try {
      if (map.getSource('assets')) {
        map.removeLayer('assets-layer');
        map.removeSource('assets');
      }
    } catch {
      // ignore
    }

    const features = assets
      .filter((a) => {
        const lat = typeof a.properties?.latitude === 'number'
          ? a.properties.latitude
          : null;
        const lng = typeof a.properties?.longitude === 'number'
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

    if (features.length === 0) return;

    map.addSource('assets', {
      type: 'GeoJSON',
      data: {
        type: 'FeatureCollection',
        features,
      },
    });

    map.addLayer({
      id: 'assets-layer',
      type: 'circle',
      source: 'assets',
      paint: {
        'circle-color': [
          'match',
          ['get', 'domain'],
          'power', '#3b82f6',
          'water', '#0ea5e9',
          'transport', '#10b981',
          'facility', '#f59e0b',
          '#6b7280',
        ],
        'circle-radius': 8,
        'circle-stroke-color': '#ffffff',
        'circle-stroke-width': 2,
      },
    });
  }, [mapRef.current, loaded]);

  if (!mapRef.current) return null;

  return (
    <div className="w-full h-[600px] rounded-lg shadow border border-slate-200 relative">
      <div ref={mapRef} className="absolute inset-0" />
      {!loaded && (
        <div className="absolute inset-0 flex items-center justify-center bg-white">
          <span className="text-slate-500">Loading map...</span>
        </div>
      )}
      <div className="absolute top-3 right-3 z-10 flex gap-2">
        <button
          onClick={() => {
            const map = mapInstanceRef.current;
            if (map) {
              map.flyTo({
                center: [73.85, 18.52],
                zoom: 11,
              });
            }
          }}
          className="bg-white px-3 py-2 rounded-lg shadow text-slate-700 text-sm hover:bg-slate-50"
        >
          Reset View
        </button>
      </div>
    </div>
  );
}
