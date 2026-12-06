import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import MapView, { Legend } from "../components/MapView";
import { Button, Card, DownloadButton, ErrorNotice, Field, NoDataset, Notice, NumberInput, PageHeader, Select, Stat, Toggle, fmt } from "../components/ui";
import { useApp } from "../context";

export default function CoverageMap() {
  const { datasetId, dataset } = useApp();
  const [stations, setStations] = useState<any[]>([]);
  const [tech, setTech] = useState("");
  const [band, setBand] = useState("");
  const [method, setMethod] = useState<"physics" | "ml">("physics");
  const [threshold, setThreshold] = useState(-100);
  const [resolution, setResolution] = useState(300);
  const [indoor, setIndoor] = useState(false);
  const [showPoints, setShowPoints] = useState(false);
  const [compare, setCompare] = useState(false);
  const [view, setView] = useState<"coverage" | "diff">("coverage");
  const [res, setRes] = useState<any>(null);
  const [points, setPoints] = useState<any[]>([]);
  const [err, setErr] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setRes(null); setStations([]); setPoints([]);
    if (!datasetId) return;
    api(`/api/datasets/${datasetId}/stations`).then((r) => setStations(r.stations)).catch(setErr);
  }, [datasetId]);

  const bands = useMemo(() => Array.from(new Set(stations.filter((s) => !tech || s.technology === tech).map((s) => s.band).filter(Boolean))) as string[], [stations, tech]);

  const run = async () => {
    if (!datasetId) return;
    setBusy(true); setErr(null);
    try {
      const body: Record<string, unknown> = { dataset_id: datasetId, method, weak_threshold_dbm: threshold, resolution_m: resolution, compare_technologies: compare && !tech,
        context: { indoor, ue_height_m: 1.5, building_type: "low_loss", indoor_depth_m: 5, obstruction_loss_db: 0, building_density: 0.5, terrain_category: "flat" } };
      if (tech) body.technology = tech;
      if (band) body.band = band;
      const r = await api("/api/predict/coverage", { body });
      setRes(r); setView("coverage");
      try { localStorage.setItem("cellusense.lastAnalysis", String(r.analysis_id)); } catch { /* ignore */ }
      if (showPoints) loadPoints();
    } catch (e) { setErr(e); setRes(null); } finally { setBusy(false); }
  };
  const loadPoints = async () => {
    try { const r = await api(`/api/datasets/${datasetId}/measurements?limit=1500${tech ? `&technology=${tech}` : ""}${band ? `&band=${band}` : ""}`); setPoints(r.points); } catch (e) { setErr(e); }
  };
  useEffect(() => { if (showPoints && datasetId) loadPoints(); else setPoints([]); /* eslint-disable-next-line */ }, [showPoints, tech, band, datasetId]);

  if (!datasetId) return <><PageHeader title="Coverage map" /><NoDataset /></>;
  const s = res?.summary;
  const diff = res?.technology_comparison?.difference;
  const mapStations = res ? res.stations : stations.filter((x) => (!tech || x.technology === tech) && (!band || x.band === band)).map((x) => ({ ...x }));
  const grid = res ? { lat: res.grid.lat, lon: res.grid.lon, rsrp_dbm: res.grid.rsrp_dbm, cell_deg: res.grid.cell_deg } : null;

  return (
    <div className="space-y-4">
      <PageHeader title="Coverage map" subtitle="Best-server predicted RSRP on a grid, with weak-coverage areas outlined in red. Towers: ▲ black = LTE, ▲ purple = NR."
        actions={res && <><DownloadButton path={`/api/reports/coverage/${res.analysis_id}.csv`} filename={`coverage_${res.analysis_id}.csv`}>CSV</DownloadButton><DownloadButton path={`/api/reports/coverage/${res.analysis_id}.pdf`} filename={`coverage_${res.analysis_id}.pdf`}>PDF</DownloadButton><DownloadButton path={`/api/reports/coverage/${res.analysis_id}.html`} filename={`coverage_${res.analysis_id}.html`}>Folium map</DownloadButton></>} />
      {dataset?.provenance === "simulated" && <Notice kind="warn">Stations and points belong to a <b>simulated</b> dataset. The map shows model estimates, not network measurements.</Notice>}
      <Card>
        <div className="grid grid-cols-2 items-end gap-3 md:grid-cols-4 xl:grid-cols-7">
          <Field label="Technology"><Select value={tech} onChange={(v) => { setTech(v); setBand(""); }} options={[{ value: "", label: "All (4G + 5G)" }, { value: "LTE", label: "4G LTE" }, { value: "NR", label: "5G NR" }]} /></Field>
          <Field label="Band"><Select value={band} onChange={setBand} options={[{ value: "", label: "All bands" }, ...bands.map((b) => ({ value: b, label: b }))]} /></Field>
          <Field help="Physics uses radio formulas. ML uses the trained model where it is valid." label="Method"><Select value={method} onChange={setMethod} options={[{ value: "physics", label: "Physics model" }, { value: "ml", label: "ML model" }]} /></Field>
          <Field help="Signal below this level is counted as weak. The default is -100 dBm." label="Weak below (dBm)"><NumberInput value={threshold} onChange={setThreshold} min={-140} max={-60} /></Field>
          <Field help="Size of each map square. Smaller is more detailed but slower." label="Grid (m)"><NumberInput value={resolution} onChange={setResolution} min={50} max={5000} /></Field>
          <div className="flex flex-col gap-1.5"><Toggle label="Indoor user" checked={indoor} onChange={setIndoor} /><Toggle label="Show data points" checked={showPoints} onChange={setShowPoints} /></div>
          <div className="flex flex-col gap-1.5"><Toggle label="Compare 4G vs 5G" checked={compare && !tech} onChange={setCompare} /><Button busy={busy} onClick={run}>Compute coverage</Button></div>
        </div>
        <div className="mt-3"><ErrorNotice error={err} /></div>
      </Card>

      {res?.summary && (
        <div className="stagger grid grid-cols-2 gap-3 lg:grid-cols-5">
          <Stat label="Mean RSRP" value={`${fmt(s.mean_rsrp_dbm)} dBm`} />
          <Stat label="Strong" value={`${fmt(s.pct_strong)}%`} color="#16a34a" hint={s.strong_definition} />
          <Stat label="Moderate" value={`${fmt(s.pct_moderate)}%`} color="#d97706" />
          <Stat label="Weak" value={`${fmt(s.pct_weak)}%`} color="#dc2626" hint={s.weak_definition} />
          <Stat label="Weak area" value={`${fmt(s.weak_area_km2, 1)} km²`} hint={`${s.n_cells_outside_model_validity} cells outside model validity`} />
        </div>
      )}
      {res?.area?.resolution_adjusted && <Notice>Grid resolution was coarsened to {Math.round(res.area.resolution_m)} m to stay within the cell limit.</Notice>}
      {res?.skipped_incomplete_stations?.length > 0 && <Notice kind="warn">{res.skipped_incomplete_stations.length} station(s) skipped because power/height are missing in the dataset.</Notice>}

      <div className="relative">
        {diff && (
          <div className="mb-2 inline-flex overflow-hidden rounded-lg border border-slate-300 text-sm dark:border-ink-700">
            {(["coverage", "diff"] as const).map((v) => <button key={v} className={`px-3 py-1 ${view === v ? "bg-accent text-white" : ""}`} onClick={() => setView(v)}>{v === "coverage" ? "Best-server RSRP" : "5G minus 4G (dB)"}</button>)}
          </div>
        )}
        <MapView height={560} grid={grid ?? (view === "diff" && diff && res ? { lat: res.technology_comparison.grid.lat, lon: res.technology_comparison.grid.lon, cell_deg: res.technology_comparison.grid.cell_deg } : null)}
          values={view === "diff" && diff ? diff.values_db : null} colorMode={view === "diff" && diff ? "diff" : "rsrp"} stations={mapStations}
          points={showPoints ? points : []} weakArea={res?.weak_area?.geometry ?? null} fitKey={res ? `a${res.analysis_id}` : `d${datasetId}`} />
        <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
          {view === "diff" ? <span className="text-xs text-slate-500">Teal: 5G stronger · red: 4G stronger. {diff?.definition}. Mean {fmt(diff?.mean_db)} dB; 5G stronger in {fmt(diff?.pct_cells_nr_stronger, 0)}% of cells.</span> : <Legend />}
          {res && <span className="text-xs text-slate-500">{res.data_note}</span>}
        </div>
      </div>

      {res && compare && !tech && res.technology_comparison && (
        <Card title="4G vs 5G coverage (same grid)">
          <div className="grid gap-3 md:grid-cols-2">
            {Object.entries(res.technology_comparison.summaries).map(([t, v]: [string, any]) => (
              <div key={t} className="rounded-lg border border-slate-200 p-3 text-sm dark:border-ink-700">
                <div className="font-semibold">{t === "LTE" ? "4G LTE" : "5G NR"}</div>
                <div className="mt-1 grid grid-cols-4 gap-2 text-center font-mono"><div>{fmt(v.mean_rsrp_dbm)}<div className="font-sans text-xs text-slate-500">mean dBm</div></div><div>{fmt(v.pct_strong, 0)}%<div className="font-sans text-xs text-slate-500">strong</div></div><div>{fmt(v.pct_weak, 0)}%<div className="font-sans text-xs text-slate-500">weak</div></div><div>{v.n_cells_outside_model_validity}<div className="font-sans text-xs text-slate-500">no model</div></div></div>
              </div>))}
          </div>
          <p className="mt-2 text-xs text-slate-500">NR bands with wide channels (e.g. 100 MHz) spread power over more resource elements, lowering per-RE RSRP versus narrow LTE carriers at equal total power.</p>
        </Card>
      )}
    </div>
  );
}
