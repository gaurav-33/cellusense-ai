import { useEffect, useRef } from "react";
import L from "leaflet";

export type GridData = { lat: number[]; lon: number[]; rsrp_dbm?: (number | null)[]; cell_deg: number[] };
export type StationPt = { station_id: string; latitude: number; longitude: number; technology: string; frequency_mhz: number };
export type MeasPt = { latitude: number; longitude: number; rsrp_dbm: number | null };
export type Suggestion = { rank: number; latitude: number; longitude: number };

export function rsrpColor(v: number): string {
  // -125 dBm (red) -> -100 (orange) -> -90 (yellow) -> -70 (green)
  const stops: [number, [number, number, number]][] = [[-125, [220, 38, 38]], [-105, [234, 88, 12]], [-95, [234, 179, 8]], [-85, [132, 204, 22]], [-70, [22, 163, 74]]];
  if (v <= stops[0][0]) return `rgb(${stops[0][1].join(",")})`;
  for (let i = 1; i < stops.length; i++) {
    if (v <= stops[i][0]) {
      const [a, ca] = stops[i - 1]; const [b, cb] = stops[i]; const t = (v - a) / (b - a);
      return `rgb(${ca.map((c, k) => Math.round(c + (cb[k] - c) * t)).join(",")})`;
    }
  }
  return `rgb(${stops[stops.length - 1][1].join(",")})`;
}
export function diffColor(v: number): string {
  const t = Math.max(-1, Math.min(1, v / 20));
  return t >= 0 ? `rgba(14,165,164,${0.25 + 0.65 * t})` : `rgba(220,38,38,${0.25 + 0.65 * -t})`;
}

type Props = {
  grid?: GridData | null; values?: (number | null)[] | null; colorMode?: "rsrp" | "diff"; opacity?: number;
  stations?: StationPt[]; points?: MeasPt[]; weakArea?: unknown | null; suggestions?: Suggestion[];
  user?: { lat: number; lon: number } | null; bs?: { lat: number; lon: number } | null;
  onUserMove?: (lat: number, lon: number) => void; onBsMove?: (lat: number, lon: number) => void;
  onMapClick?: (lat: number, lon: number) => void; height?: number; fitKey?: string | number;
};

const dot = (color: string, label = "", size = 18) =>
  L.divIcon({ className: "", iconSize: [size, size], iconAnchor: [size / 2, size / 2],
    html: `<div style="width:${size}px;height:${size}px;border-radius:50%;background:${color};border:2px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,.5);color:#fff;font:600 11px Inter,sans-serif;display:flex;align-items:center;justify-content:center">${label}</div>` });
const tower = (tech: string) => L.divIcon({ className: "", iconSize: [20, 20], iconAnchor: [10, 10],
  html: `<div style="width:0;height:0;border-left:9px solid transparent;border-right:9px solid transparent;border-bottom:16px solid ${tech === "NR" ? "#7c3aed" : "#0f172a"};filter:drop-shadow(0 1px 2px rgba(255,255,255,.9))"></div>` });

export default function MapView(p: Props) {
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);
  const layers = useRef<L.LayerGroup | null>(null);
  const markers = useRef<L.LayerGroup | null>(null);
  const lastFit = useRef<string | number | undefined>(undefined);
  const clickRef = useRef(p.onMapClick);
  clickRef.current = p.onMapClick;

  useEffect(() => {
    if (!el.current || map.current) return;
    const m = L.map(el.current, { preferCanvas: true, zoomControl: true }).setView([28.61, 77.21], 11);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: "© OpenStreetMap contributors" }).addTo(m);
    layers.current = L.layerGroup().addTo(m);
    markers.current = L.layerGroup().addTo(m);
    m.on("click", (e: L.LeafletMouseEvent) => clickRef.current?.(e.latlng.lat, e.latlng.lng));
    map.current = m;
    return () => { m.remove(); map.current = null; };
  }, []);

  useEffect(() => {
    const m = map.current, g = layers.current;
    if (!m || !g) return;
    g.clearLayers();
    const bounds: L.LatLngExpression[] = [];
    const renderer = L.canvas({ padding: 0.3 });
    if (p.grid) {
      const vals = p.values ?? p.grid.rsrp_dbm ?? [];
      const [dlat, dlon] = p.grid.cell_deg;
      for (let i = 0; i < p.grid.lat.length; i++) {
        const v = vals[i];
        if (v === null || v === undefined) continue;
        const color = p.colorMode === "diff" ? diffColor(v) : rsrpColor(v);
        L.rectangle([[p.grid.lat[i] - dlat / 2, p.grid.lon[i] - dlon / 2], [p.grid.lat[i] + dlat / 2, p.grid.lon[i] + dlon / 2]],
          { renderer, stroke: false, fillColor: color, fillOpacity: p.colorMode === "diff" ? 0.9 : p.opacity ?? 0.55, interactive: false }).addTo(g);
      }
      if (p.grid.lat.length) {
        bounds.push([Math.min(...p.grid.lat), Math.min(...p.grid.lon)], [Math.max(...p.grid.lat), Math.max(...p.grid.lon)]);
      }
    }
    if (p.weakArea) {
      L.geoJSON({ type: "Feature", properties: {}, geometry: p.weakArea } as GeoJSON.Feature,
        { style: { color: "#b91c1c", weight: 1.5, dashArray: "4 3", fillColor: "#dc2626", fillOpacity: 0.12 }, interactive: false }).addTo(g);
    }
    p.points?.forEach((pt) => {
      L.circleMarker([pt.latitude, pt.longitude], { renderer, radius: 3, weight: 0.5, color: "#0f172a", fillColor: pt.rsrp_dbm === null ? "#94a3b8" : rsrpColor(pt.rsrp_dbm), fillOpacity: 0.95 })
        .bindTooltip(`RSRP ${pt.rsrp_dbm?.toFixed(1) ?? "–"} dBm`).addTo(g);
      bounds.push([pt.latitude, pt.longitude]);
    });
    p.stations?.forEach((s) => {
      L.marker([s.latitude, s.longitude], { icon: tower(s.technology) })
        .bindTooltip(`${s.station_id}<br>${s.technology} ${s.frequency_mhz} MHz`).addTo(g);
      bounds.push([s.latitude, s.longitude]);
    });
    p.suggestions?.forEach((s) => {
      L.marker([s.latitude, s.longitude], { icon: dot("#8b5cf6", String(s.rank), 24) }).bindTooltip(`Suggested site #${s.rank}`).addTo(g);
      bounds.push([s.latitude, s.longitude]);
    });
    if (bounds.length && lastFit.current !== p.fitKey) {
      m.fitBounds(L.latLngBounds(bounds), { padding: [24, 24], maxZoom: 15 });
      lastFit.current = p.fitKey;
    }
  }, [p.grid, p.values, p.colorMode, p.opacity, p.stations, p.points, p.weakArea, p.suggestions, p.fitKey]);

  useEffect(() => {
    const m = map.current, g = markers.current;
    if (!m || !g) return;
    g.clearLayers();
    const mk = (pos: { lat: number; lon: number }, color: string, label: string, cb?: (a: number, b: number) => void) => {
      const marker = L.marker([pos.lat, pos.lon], { icon: dot(color, label, 22), draggable: !!cb }).addTo(g);
      if (cb) marker.on("dragend", () => { const ll = marker.getLatLng(); cb(ll.lat, ll.lng); });
    };
    if (p.bs) mk(p.bs, "#0f172a", "B", p.onBsMove);
    if (p.user) mk(p.user, "#8b5cf6", "U", p.onUserMove);
    if (p.bs && p.user) L.polyline([[p.bs.lat, p.bs.lon], [p.user.lat, p.user.lon]], { color: "#64748b", weight: 2, dashArray: "5 5" }).addTo(g);
  }, [p.user?.lat, p.user?.lon, p.bs?.lat, p.bs?.lon, p.onUserMove, p.onBsMove]);

  return <div ref={el} style={{ height: p.height ?? 520 }} className="w-full overflow-hidden rounded-xl border border-slate-200 dark:border-ink-700" />;
}

export function Legend() {
  const ticks = [-120, -110, -100, -90, -80, -70];
  return (
    <div className="flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
      <span>RSRP</span>
      <div className="flex overflow-hidden rounded">{ticks.map((t) => <div key={t} style={{ background: rsrpColor(t) }} className="h-3 w-7" />)}</div>
      <span>-120 → -70 dBm</span>
    </div>
  );
}
