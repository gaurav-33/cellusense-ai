import { useEffect, useRef } from "react";
import L from "leaflet";

export type NearbyStation = {
  station_id: string;
  dataset_id: number | null;
  latitude: number;
  longitude: number;
  altitude_m: number | null;
  technology: string;
  band: string | null;
  frequency_mhz: number;
  tx_power_dbm: number;
  antenna_height_m: number;
  antenna_gain_dbi: number;
  distance_m: number;
  source: string;
};

type Props = {
  user: { lat: number; lon: number } | null;
  activeBs: NearbyStation | null;
  stations: NearbyStation[];
  onSelectStation?: (station: NearbyStation) => void;
  onUserMove?: (lat: number, lon: number) => void;
  fitKey?: string | number;
  className?: string;
};

const userIcon = () =>
  L.divIcon({
    className: "",
    iconSize: [28, 28],
    iconAnchor: [14, 14],
    html: `<div style="position:relative;width:28px;height:28px;display:flex;align-items:center;justify-content:center">
      <span style="position:absolute;inset:0;border-radius:9999px;background:rgba(201,122,22,0.22);border:1.5px solid rgba(201,122,22,0.55)"></span>
      <span style="width:14px;height:14px;border-radius:9999px;background:#c97a16;border:2px solid #fffdf8;box-shadow:0 2px 6px rgba(36,31,23,0.4)"></span>
    </div>`,
  });

const stationIcon = (tech: string, isActive: boolean) => {
  const fill = isActive ? "#1f7a4c" : tech === "NR" ? "#b45309" : "#241f17";
  const ring = isActive ? "box-shadow:0 0 0 4px rgba(31,122,76,0.25), 0 2px 8px rgba(0,0,0,0.3);" : "box-shadow:0 2px 5px rgba(0,0,0,0.25);";
  const size = isActive ? 26 : 20;
  return L.divIcon({
    className: "",
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
    html: `<div style="width:${size}px;height:${size}px;border-radius:8px;background:${fill};border:2px solid #fffdf8;${ring}color:#fff;font:700 10px Inter,sans-serif;display:flex;align-items:center;justify-content:center">${tech === "NR" ? "5G" : "4G"}</div>`,
  });
};

export default function MapView({
  user,
  activeBs,
  stations,
  onSelectStation,
  onUserMove,
  fitKey,
  className = "",
}: Props) {
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);
  const layerGroup = useRef<L.LayerGroup | null>(null);
  const lastFit = useRef<string | number | undefined>(undefined);
  const moveRef = useRef(onUserMove);
  moveRef.current = onUserMove;
  const selectRef = useRef(onSelectStation);
  selectRef.current = onSelectStation;

  useEffect(() => {
    if (!el.current || map.current) return;
    const m = L.map(el.current, { preferCanvas: true, zoomControl: true }).setView([28.6139, 77.209], 13);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: "&copy; OpenStreetMap contributors",
    }).addTo(m);
    layerGroup.current = L.layerGroup().addTo(m);
    m.on("click", (e: L.LeafletMouseEvent) => moveRef.current?.(e.latlng.lat, e.latlng.lng));
    map.current = m;
    const obs = new ResizeObserver(() => m.invalidateSize());
    obs.observe(el.current);
    return () => {
      obs.disconnect();
      m.remove();
      map.current = null;
    };
  }, []);

  useEffect(() => {
    const m = map.current;
    const g = layerGroup.current;
    if (!m || !g) return;
    g.clearLayers();
    const bounds: L.LatLngExpression[] = [];

    if (user) {
      L.circle([user.lat, user.lon], {
        radius: 350,
        color: "#c97a16",
        weight: 1,
        opacity: 0.45,
        fillColor: "#f59e0b",
        fillOpacity: 0.08,
        interactive: false,
      }).addTo(g);

      const uMarker = L.marker([user.lat, user.lon], {
        icon: userIcon(),
        draggable: !!onUserMove,
        zIndexOffset: 500,
      })
        .bindTooltip(`Your location<br>${user.lat.toFixed(5)}, ${user.lon.toFixed(5)}`)
        .addTo(g);

      if (onUserMove) {
        uMarker.on("dragend", () => {
          const ll = uMarker.getLatLng();
          moveRef.current?.(ll.lat, ll.lng);
        });
      }
      bounds.push([user.lat, user.lon]);
    }

    const allStations = [...stations];
    if (activeBs && !allStations.some((s) => s.station_id === activeBs.station_id && s.latitude === activeBs.latitude && s.longitude === activeBs.longitude)) {
      allStations.unshift(activeBs);
    }

    allStations.forEach((s) => {
      const isActive =
        !!activeBs &&
        s.station_id === activeBs.station_id &&
        Math.abs(s.latitude - activeBs.latitude) < 1e-6 &&
        Math.abs(s.longitude - activeBs.longitude) < 1e-6;

      const marker = L.marker([s.latitude, s.longitude], {
        icon: stationIcon(s.technology, isActive),
        zIndexOffset: isActive ? 400 : 200,
      })
        .bindTooltip(
          `<b>${s.station_id}</b> (${s.technology} ${s.band ?? `${s.frequency_mhz} MHz`})<br>${Math.round(s.distance_m)} m away${s.altitude_m != null ? ` · Alt ${s.altitude_m} m` : ""}`,
        )
        .addTo(g);

      marker.on("click", (e) => {
        L.DomEvent.stopPropagation(e);
        selectRef.current?.(s);
      });
      bounds.push([s.latitude, s.longitude]);
    });

    if (user && activeBs) {
      L.polyline(
        [
          [user.lat, user.lon],
          [activeBs.latitude, activeBs.longitude],
        ],
        { color: "#1f7a4c", weight: 2.5, dashArray: "6 6", interactive: false },
      ).addTo(g);
    }

    if (bounds.length && lastFit.current !== fitKey) {
      if (bounds.length === 1) {
        m.setView(bounds[0], 14);
      } else {
        m.fitBounds(L.latLngBounds(bounds), { padding: [36, 36], maxZoom: 15 });
      }
      lastFit.current = fitKey;
    }
  }, [user, activeBs, stations, onUserMove, fitKey]);

  return (
    <div
      ref={el}
      className={`h-[340px] w-full overflow-hidden rounded-2xl border border-butter-300 bg-butter-100 sm:h-[420px] lg:h-[520px] ${className}`}
    />
  );
}
