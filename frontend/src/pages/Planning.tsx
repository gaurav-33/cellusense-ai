import { useState } from "react";
import { api } from "../api";
import MapView from "../components/MapView";
import Plot from "../components/Plot";
import { Button, Card, DataTable, ErrorNotice, Field, NoDataset, Notice, NumberInput, PageHeader, Select, Stat, TextInput, fmt } from "../components/ui";
import { useApp } from "../context";

const parseList = (s: string) => s.split(",").map((x) => x.trim()).filter(Boolean);
const nums = (s: string) => parseList(s).map(Number).filter((n) => Number.isFinite(n));

export default function Planning() {
  const { datasetId, dataset } = useApp();
  const [tech, setTech] = useState("LTE");
  const [band, setBand] = useState("B3");
  const [threshold, setThreshold] = useState(-100);
  const [resolution, setResolution] = useState(400);
  const [bands, setBands] = useState("B5, B3, B40");
  const [heights, setHeights] = useState("30, 40, 50, 60");
  const [powers, setPowers] = useState("40, 43, 46, 49");
  const [k, setK] = useState(3);
  const [site, setSite] = useState({ technology: "LTE", frequency_mhz: 1800, tx_power_dbm: 46, antenna_height_m: 35, antenna_gain_dbi: 17, bandwidth_mhz: 20, scs_khz: 15, environment: "urban" });
  const [an, setAn] = useState<any>(null);
  const [rec, setRec] = useState<any>(null);
  const [err, setErr] = useState<unknown>(null);
  const [busy, setBusy] = useState("");

  if (!datasetId) return <><PageHeader title="Network planning" /><NoDataset /></>;
  const base = () => ({ dataset_id: datasetId, technology: tech || undefined, band: band || undefined, weak_threshold_dbm: threshold, resolution_m: resolution });
  const run = (kind: "analyze" | "recommend") => async () => {
    setBusy(kind); setErr(null);
    try {
      if (kind === "analyze") setAn(await api("/api/network/analyze", { body: { ...base(), bands: parseList(bands), antenna_heights_m: nums(heights), tx_powers_dbm: nums(powers) } }));
      else setRec(await api("/api/network/recommend", { body: { ...base(), k, new_site: { ...site, scs_khz: site.technology === "NR" && site.bandwidth_mhz > 50 ? 30 : 15 } } }));
    } catch (e) { setErr(e); } finally { setBusy(""); }
  };
  const scen = (rows: any[] | undefined, title: string) => rows && rows.length > 0 && (
    <Card title={title}>
      <Plot height={250} data={[{ type: "bar", name: "Mean RSRP (dBm)", x: rows.map((r) => r.scenario), y: rows.map((r) => r.mean_rsrp_dbm), marker: { color: "#8b5cf6" }, yaxis: "y" },
        { type: "scatter", mode: "lines+markers", name: "Weak area (%)", x: rows.map((r) => r.scenario), y: rows.map((r) => r.pct_weak), marker: { color: "#dc2626" }, yaxis: "y2" }]}
        layout={{ yaxis: { title: { text: "Mean RSRP (dBm)" } }, yaxis2: { title: { text: "% weak" }, overlaying: "y", side: "right", rangemode: "tozero" } }} />
      <DataTable columns={[{ key: "s", label: "Scenario" }, { key: "m", label: "Mean RSRP", align: "right" }, { key: "st", label: "Strong %", align: "right" }, { key: "w", label: "Weak %", align: "right" }, { key: "a", label: "Weak km²", align: "right" }, { key: "mu", label: "Models used" }]}
        rows={rows.map((r) => ({ s: r.scenario, m: fmt(r.mean_rsrp_dbm), st: fmt(r.pct_strong), w: fmt(r.pct_weak), a: fmt(r.weak_area_km2), mu: <span className="text-xs text-slate-500">{Object.entries(r.models_used).map(([n, v]) => `${n}: ${v}`).join(" · ")}</span> }))} />
    </Card>
  );

  return (
    <div className="space-y-5">
      <PageHeader title="Network planning" subtitle="Compare scenarios and get preliminary site suggestions. Results are physics-model estimates under stated assumptions and rank options relative to each other; they are not validated against a real network." />
      {dataset?.provenance === "simulated" && <Notice kind="warn">Working on a <b>simulated</b> dataset: suggestions illustrate the method, not a real deployment.</Notice>}
      <Card title="Scenario settings">
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Field label="Technology of base stations"><Select value={tech} onChange={setTech} options={[{ value: "", label: "All" }, { value: "LTE", label: "4G LTE" }, { value: "NR", label: "5G NR" }]} /></Field>
          <Field label="Weak below (dBm)"><NumberInput value={threshold} onChange={setThreshold} min={-140} max={-60} /></Field>
          <Field label="Grid (m)"><NumberInput value={resolution} onChange={setResolution} min={100} max={5000} /></Field>
          <Field label="Band of base stations" hint="analyse one band at a time for clearer results"><Select value={band} onChange={setBand} options={[{ value: "", label: "All bands" }, ...["B5", "B3", "B40", "n28", "n78"].map((b) => ({ value: b, label: b }))]} /></Field>
          <Field label="Bands to compare" hint="B5, B3, B40, n28, n78 (re-tunes every station)"><TextInput value={bands} onChange={setBands} /></Field>
          <Field label="Antenna heights (m)" hint="comma separated, max 8"><TextInput value={heights} onChange={setHeights} /></Field>
          <Field label="Transmit powers (dBm)" hint="comma separated, max 8"><TextInput value={powers} onChange={setPowers} /></Field>
          <div className="flex items-end"><Button busy={busy === "analyze"} onClick={run("analyze")}>Analyse scenarios</Button></div>
        </div>
      </Card>
      <ErrorNotice error={err} />

      {an && (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Stat label="Baseline mean RSRP" value={`${fmt(an.baseline.mean_rsrp_dbm)} dBm`} />
            <Stat label="Baseline weak area" value={`${fmt(an.baseline.pct_weak)}%`} hint={`${fmt(an.baseline.weak_area_km2, 1)} km²`} color="#dc2626" />
            <Stat label="Coverage gaps found" value={an.coverage_gaps.length} hint="clusters of ≥ 3 weak cells" />
            <Stat label="Stations analysed" value={an.stations.length} hint={an.skipped_incomplete_stations.length ? `${an.skipped_incomplete_stations.length} skipped (incomplete)` : undefined} />
          </div>
          <Card title="Compare base stations">
            <DataTable columns={[{ key: "id", label: "Station" }, { key: "t", label: "Tech" }, { key: "f", label: "MHz", align: "right" }, { key: "c", label: "Cells served", align: "right" }, { key: "m", label: "Mean RSRP when serving", align: "right" }, { key: "s", label: "Standalone %", align: "right" }, { key: "e", label: "Exclusive %", align: "right" }]}
              rows={an.station_comparison.map((s: any) => ({ id: s.station_id, t: s.technology, f: s.frequency_mhz, c: s.cells_served, m: fmt(s.mean_rsrp_when_serving_dbm), s: fmt(s.standalone_coverage_pct), e: fmt(s.exclusive_coverage_pct) }))} />
          </Card>
          {scen(an.band_comparison, "Frequency band comparison")}
          {an.band_comparison_note && <Notice kind="warn">{an.band_comparison_note}</Notice>}
          {scen(an.antenna_height_comparison, "Antenna height")}
          {an.antenna_height_note && <p className="-mt-3 text-xs text-slate-500">{an.antenna_height_note}</p>}
          {scen(an.tx_power_comparison, "Transmit power")}
          <Card title="Largest coverage gaps">
            <DataTable empty="No weak-coverage clusters under these assumptions." columns={[{ key: "lat", label: "Latitude", align: "right" }, { key: "lon", label: "Longitude", align: "right" }, { key: "a", label: "Area km²", align: "right" }, { key: "m", label: "Mean RSRP", align: "right" }, { key: "d", label: "Nearest tower (m)", align: "right" }]}
              rows={an.coverage_gaps.slice(0, 10).map((g: any) => ({ lat: g.centroid_lat.toFixed(5), lon: g.centroid_lon.toFixed(5), a: fmt(g.area_km2, 2), m: fmt(g.mean_rsrp_dbm), d: fmt(g.nearest_station_m, 0) }))} />
          </Card>
          <Card title="Assumptions"><ul className="list-inside list-disc space-y-1 text-xs text-slate-600 dark:text-slate-400">{an.assumptions.map((a: string) => <li key={a}>{a}</li>)}</ul></Card>
        </>
      )}

      <Card title="Preliminary site-placement suggestions">
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-8">
          <Field label="New sites (k)"><NumberInput value={k} onChange={setK} step="1" min={1} max={10} /></Field>
          <Field label="Technology"><Select value={site.technology} onChange={(v) => setSite({ ...site, technology: v })} options={[{ value: "LTE", label: "LTE" }, { value: "NR", label: "NR" }]} /></Field>
          <Field label="Frequency (MHz)"><NumberInput value={site.frequency_mhz} onChange={(v) => setSite({ ...site, frequency_mhz: v })} /></Field>
          <Field label="Bandwidth (MHz)"><NumberInput value={site.bandwidth_mhz} onChange={(v) => setSite({ ...site, bandwidth_mhz: v })} /></Field>
          <Field label="Power (dBm)"><NumberInput value={site.tx_power_dbm} onChange={(v) => setSite({ ...site, tx_power_dbm: v })} /></Field>
          <Field label="Height (m)"><NumberInput value={site.antenna_height_m} onChange={(v) => setSite({ ...site, antenna_height_m: v })} /></Field>
          <Field label="Gain (dBi)"><NumberInput value={site.antenna_gain_dbi} onChange={(v) => setSite({ ...site, antenna_gain_dbi: v })} /></Field>
          <div className="flex items-end"><Button busy={busy === "recommend"} onClick={run("recommend")}>Suggest sites</Button></div>
        </div>
        {rec && (
          <div className="mt-4 space-y-3">
            {rec.message && <Notice>{rec.message} Try a stricter weak threshold (e.g. −90 dBm) or analyse a single band.</Notice>}
            <div className="grid grid-cols-3 gap-3"><Stat label="Weak area before" value={`${fmt(rec.weak_area_before_km2, 1)} km²`} /><Stat label="After suggestions" value={`${fmt(rec.weak_area_after_km2, 1)} km²`} color="#16a34a" /><Stat label="Reduction" value={`${fmt(rec.weak_area_reduction_pct, 0)}%`} /></div>
            <MapView height={420} stations={rec.stations} suggestions={rec.suggestions} fitKey={`r${rec.suggestions.length}${rec.weak_area_after_km2}`} />
            <DataTable empty="No suggestions." columns={[{ key: "r", label: "#" }, { key: "lat", label: "Latitude", align: "right" }, { key: "lon", label: "Longitude", align: "right" }, { key: "c", label: "Cells recovered", align: "right" }, { key: "a", label: "Area recovered km²", align: "right" }, { key: "w", label: "Weak km² after", align: "right" }]}
              rows={rec.suggestions.map((s: any) => ({ r: s.rank, lat: s.latitude.toFixed(5), lon: s.longitude.toFixed(5), c: s.cells_recovered, a: fmt(s.area_recovered_km2, 2), w: fmt(s.weak_area_after_km2, 2) }))} />
            <Notice kind="warn"><b>Assumptions and limits:</b><ul className="mt-1 list-inside list-disc text-xs">{rec.assumptions.map((a: string) => <li key={a}>{a}</li>)}</ul></Notice>
          </div>
        )}
      </Card>
    </div>
  );
}
