import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import Plot from "../components/Plot";
import { Button, Card, DataTable, ErrorNotice, Field, NoDataset, Notice, NumberInput, PageHeader, ProvenanceBadge, Select, Spinner, TextInput, Toggle } from "../components/ui";
import { useApp } from "../context";

const BANDS = [["B5", "B5 · LTE 850"], ["B3", "B3 · LTE 1800"], ["B40", "B40 · LTE 2300"], ["n28", "n28 · NR 700"], ["n78", "n78 · NR 3500"]];
const ALGOS = [["linear_regression", "Linear Regression"], ["random_forest", "Random Forest"], ["gradient_boosting", "Gradient Boosting"], ["xgboost", "XGBoost"]];

function Generate({ onDone }: { onDone: () => void }) {
  const [f, setF] = useState({ name: "simulated-demo", n_sites: 8, n_points: 4000, region_radius_km: 8, seed: 42, center_latitude: 28.6139, center_longitude: 77.209, missing_rate: 0 });
  const [bands, setBands] = useState<string[]>(["B3", "B5", "B40", "n78"]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  const set = (k: string) => (v: number | string) => setF((p) => ({ ...p, [k]: v }));
  return (
    <Card title="Generate simulated dataset">
      <Notice kind="warn">Creates <b>SIMULATED</b> data from the propagation engine plus random shadow fading. Labelled as simulated everywhere. It is not a real network measurement. The centre defaults to an arbitrary demo location.</Notice>
      <div className="mt-3 grid grid-cols-2 gap-3 md:grid-cols-4">
        <Field label="Name"><TextInput value={f.name} onChange={set("name")} /></Field>
        <Field label="Sites"><NumberInput value={f.n_sites} onChange={set("n_sites")} min={1} max={60} /></Field>
        <Field label="Points"><NumberInput value={f.n_points} onChange={set("n_points")} min={100} max={60000} /></Field>
        <Field label="Region radius (km)"><NumberInput value={f.region_radius_km} onChange={set("region_radius_km")} min={2} max={30} /></Field>
        <Field label="Centre latitude"><NumberInput value={f.center_latitude} onChange={set("center_latitude")} /></Field>
        <Field label="Centre longitude"><NumberInput value={f.center_longitude} onChange={set("center_longitude")} /></Field>
        <Field label="Random seed"><NumberInput value={f.seed} onChange={set("seed")} step="1" min={0} /></Field>
        <Field label="Inject missing values" hint="0–0.4"><NumberInput value={f.missing_rate} onChange={set("missing_rate")} step="0.05" min={0} max={0.4} /></Field>
      </div>
      <div className="mt-3 flex flex-wrap gap-4">{BANDS.map(([id, label]) => <Toggle key={id} label={label} checked={bands.includes(id)} onChange={(c) => setBands((b) => c ? [...b, id] : b.filter((x) => x !== id))} />)}</div>
      <div className="mt-3 flex items-center gap-3">
        <Button busy={busy} disabled={!bands.length} onClick={async () => { setBusy(true); setErr(null); try { await api("/api/datasets/synthetic", { body: { ...f, bands } }); onDone(); } catch (e) { setErr(e); } finally { setBusy(false); } }}>Generate dataset</Button>
        <ErrorNotice error={err} />
      </div>
    </Card>
  );
}

function Upload({ onDone }: { onDone: () => void }) {
  const file = useRef<HTMLInputElement>(null);
  const [name, setName] = useState("");
  const [provenance, setProvenance] = useState("measured");
  const [source, setSource] = useState("");
  const [busy, setBusy] = useState<"" | "validate" | "save">("");
  const [err, setErr] = useState<unknown>(null);
  const [report, setReport] = useState<any>(null);

  const send = async (validateOnly: boolean) => {
    const f = file.current?.files?.[0];
    if (!f) { setErr(new Error("Choose a CSV file first")); return; }
    setBusy(validateOnly ? "validate" : "save"); setErr(null); setReport(null);
    const form = new FormData();
    form.append("file", f); form.append("name", name || f.name.replace(/\.csv$/i, "")); form.append("provenance", provenance);
    form.append("source", source); form.append("validate_only", String(validateOnly));
    try {
      const r = await api("/api/datasets/upload", { form });
      setReport(r.report);
      if (!validateOnly) onDone();
    } catch (e: any) { setErr(e); if (e?.details) setReport(e.details); } finally { setBusy(""); }
  };

  return (
    <Card title="Import measurement CSV">
      <p className="mb-3 text-xs text-slate-500">Required columns: <code>latitude, longitude, rsrp_dbm</code>. Recommended: <code>bs_latitude, bs_longitude, frequency_mhz, technology, cell_id, tx_power_dbm, antenna_height_m, rsrq_db, sinr_db, rssi_dbm, timestamp</code>. Common aliases (lat, lon, rsrp, tech…) are mapped automatically. Provenance is declared by you and cannot be verified by the platform; files containing rows marked simulated are refused as "measured".</p>
      <div className="grid gap-3 md:grid-cols-4">
        <Field label="CSV file"><input ref={file} type="file" accept=".csv,text/csv" className="w-full text-sm" /></Field>
        <Field label="Dataset name"><TextInput value={name} onChange={setName} placeholder="drive-test-2025" /></Field>
        <Field label="Provenance"><Select value={provenance} onChange={setProvenance} options={[{ value: "measured", label: "Measured" }, { value: "imported_third_party", label: "Imported (third-party)" }, { value: "simulated", label: "Simulated" }]} /></Field>
        <Field label="Source (required)"><TextInput value={source} onChange={setSource} placeholder="e.g. open drive-test dataset X, 2024" /></Field>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button variant="secondary" busy={busy === "validate"} onClick={() => send(true)}>Validate only</Button>
        <Button busy={busy === "save"} onClick={() => send(false)}>Validate &amp; save</Button>
      </div>
      <div className="mt-3 space-y-2"><ErrorNotice error={err} />
        {report && (
          <div className="rounded-lg border border-slate-200 p-3 text-sm dark:border-ink-700">
            <div>Rows read <b>{report.n_rows_in}</b> · valid <b>{report.n_rows_valid}</b> · dropped <b>{report.n_dropped}</b></div>
            {Object.keys(report.dropped_reasons ?? {}).length > 0 && <ul className="mt-1 list-inside list-disc text-xs text-slate-600 dark:text-slate-400">{Object.entries(report.dropped_reasons).map(([k, v]) => <li key={k}>{k}: {String(v)}</li>)}</ul>}
            {report.warnings?.map((w: string) => <div key={w} className="mt-1 text-xs text-amber-700 dark:text-amber-300">⚠ {w}</div>)}
            {report.errors?.map((w: string) => <div key={w} className="mt-1 text-xs text-red-600">✕ {w}</div>)}
          </div>
        )}
      </div>
    </Card>
  );
}

function Train({ datasetId }: { datasetId: number }) {
  const [algos, setAlgos] = useState(ALGOS.map((a) => a[0]));
  const [nIter, setNIter] = useState(6);
  const [coords, setCoords] = useState(true);
  const [job, setJob] = useState<any>(null);
  const [err, setErr] = useState<unknown>(null);
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  const poll = (id: string) => {
    timer.current = window.setTimeout(async () => {
      try { const j = await api(`/api/models/jobs/${id}`); setJob(j); if (j.status === "running") poll(id); } catch (e) { setErr(e); }
    }, 1200);
  };
  const start = async () => {
    setErr(null); setJob({ status: "running", progress: 0, message: "starting" });
    try { const r = await api("/api/models/train", { body: { dataset_id: datasetId, algorithms: algos, n_iter: nIter, include_coordinates: coords } }); poll(r.job_id); }
    catch (e) { setErr(e); setJob(null); }
  };
  const running = job?.status === "running";
  return (
    <Card title="Train prediction models">
      <p className="mb-3 text-xs text-slate-500">Models are validated on whole geographic groups (500 m grid squares) held out from training, so nearby correlated points cannot leak into the test set. The best model is chosen by grouped cross-validation RMSE.</p>
      <div className="flex flex-wrap gap-4">{ALGOS.map(([id, l]) => <Toggle key={id} label={l} checked={algos.includes(id)} onChange={(c) => setAlgos((a) => c ? [...a, id] : a.filter((x) => x !== id))} />)}</div>
      <div className="mt-3 flex flex-wrap items-end gap-4">
        <Field label="Search iterations"><div className="w-28"><NumberInput value={nIter} onChange={setNIter} step="1" min={1} max={30} /></div></Field>
        <Toggle label="Use user lat/lon as features" checked={coords} onChange={setCoords} />
        <Button busy={running} disabled={!algos.length} onClick={start}>Train on this dataset</Button>
      </div>
      <div className="mt-3 space-y-2"><ErrorNotice error={err} />
        {job && (
          <div>
            <div className="h-2 overflow-hidden rounded bg-slate-200 dark:bg-ink-700"><div className="h-full bg-accent transition-all" style={{ width: `${Math.round((job.progress ?? 0) * 100)}%` }} /></div>
            <div className="mt-1 text-xs text-slate-500">{job.status === "failed" ? <span className="text-red-600">Failed: {job.error}</span> : job.status === "completed" ? <span className="text-emerald-600">Done. Model {job.result.version} ({job.result.selected_model}) is now active · hold-out RMSE {job.result.test_metrics.rmse.toFixed(2)} dB</span> : job.message}</div>
          </div>
        )}
      </div>
    </Card>
  );
}

function Stats({ datasetId }: { datasetId: number }) {
  const [s, setS] = useState<any>(null);
  const [err, setErr] = useState<unknown>(null);
  useEffect(() => { setS(null); setErr(null); api(`/api/datasets/${datasetId}/stats`).then(setS).catch(setErr); }, [datasetId]);
  if (err) return <ErrorNotice error={err} />;
  if (!s) return <Spinner label="Computing statistics…" />;
  const st = s.statistics;
  const miss = Object.entries(st.missing as Record<string, any>).filter(([, v]) => v.count > 0).sort((a, b) => b[1].count - a[1].count);
  const hist = (key: string, title: string, color: string) => st.histograms[key] && (
    <Card title={title} key={key}><Plot height={220} data={[{ type: "bar", x: st.histograms[key].edges.slice(0, -1).map((e: number, i: number) => (e + st.histograms[key].edges[i + 1]) / 2), y: st.histograms[key].counts, marker: { color } }]} layout={{ bargap: 0.05, margin: { l: 45, r: 10, t: 10, b: 36 } }} /></Card>
  );
  return (
    <div className="space-y-4">
      <Notice kind={s.dataset.provenance === "simulated" ? "warn" : "info"}>{s.provenance_notice} Source: {s.dataset.source}</Notice>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Missing values by column">{miss.length ? <Plot height={240} data={[{ type: "bar", orientation: "h", y: miss.map((m) => m[0]), x: miss.map((m) => m[1].pct), marker: { color: "#f59e0b" } }]} layout={{ xaxis: { title: { text: "% missing" } }, margin: { l: 130, r: 10, t: 10, b: 40 } }} /> : <p className="py-8 text-center text-sm text-slate-400">No missing values in any column.</p>}
          <p className="text-xs text-slate-500">Empty optional columns (e.g. RSRQ/SINR/RSSI in simulated data) are intentionally not fabricated.</p></Card>
        <Card title="Categories">{Object.entries(st.categories ?? {}).map(([k, v]: [string, any]) => <div key={k} className="mb-1 text-sm"><span className="font-medium">{k}:</span> {Object.entries(v).map(([a, b]) => `${a} (${b})`).join(" · ")}</div>)}
          <div className="mt-2 text-sm"><span className="font-medium">Spatial groups (500 m cells):</span> {st.n_spatial_groups}</div></Card>
        {hist("rsrp_dbm", "RSRP distribution (dBm)", "#8b5cf6")}{hist("distance_km", "Distance to base station (km)", "#06b6d4")}
      </div>
      <Card title="Summary statistics &amp; outliers (IQR rule)">
        <DataTable columns={[{ key: "c", label: "Column" }, { key: "n", label: "Count", align: "right" }, { key: "mean", label: "Mean", align: "right" }, { key: "std", label: "Std", align: "right" }, { key: "min", label: "Min", align: "right" }, { key: "max", label: "Max", align: "right" }, { key: "o", label: "IQR outliers", align: "right" }]}
          rows={Object.entries(st.numeric_summary).map(([c, v]: [string, any]) => ({ c, n: v.count, mean: v.mean?.toFixed(2), std: v.std?.toFixed(2), min: v.min?.toFixed(2), max: v.max?.toFixed(2), o: st.outliers[c]?.iqr_outliers ?? 0 }))} />
      </Card>
    </div>
  );
}

export default function Datasets() {
  const { datasets, refreshDatasets, datasetId, setDatasetId, dataset } = useApp();
  const [del, setDel] = useState<unknown>(null);
  return (
    <div className="space-y-5">
      <PageHeader title="Dataset management" subtitle="Every dataset carries a provenance label. Simulated, measured and third-party data are kept visibly separate." />
      <Card title="Datasets">
        <DataTable empty="No datasets yet: generate a simulated one or import a CSV below."
          columns={[{ key: "name", label: "Name" }, { key: "prov", label: "Provenance" }, { key: "rows", label: "Points", align: "right" }, { key: "st", label: "Stations", align: "right" }, { key: "src", label: "Source" }, { key: "act", label: "" }]}
          rows={datasets.map((d) => ({ name: <button className={`font-medium ${d.id === datasetId ? "text-accent" : ""}`} onClick={() => setDatasetId(d.id)}>{d.name}{d.id === datasetId ? " (active)" : ""}</button>,
            prov: <ProvenanceBadge provenance={d.provenance} />, rows: d.row_count.toLocaleString(), st: d.n_stations ?? 0, src: <span className="line-clamp-1 max-w-xs text-xs text-slate-500" title={d.source}>{d.source}</span>,
            act: <button className="text-xs text-red-600 underline" onClick={async () => { if (!confirm(`Delete dataset "${d.name}" and its data?`)) return; try { await api(`/api/datasets/${d.id}`, { method: "DELETE" }); await refreshDatasets(); } catch (e) { setDel(e); } }}>Delete</button> }))} />
        {del ? <div className="mt-2"><ErrorNotice error={del} /></div> : null}
      </Card>
      <div className="grid gap-5 xl:grid-cols-1"><Generate onDone={refreshDatasets} /><Upload onDone={refreshDatasets} /></div>
      {dataset ? (<><Train datasetId={dataset.id} /><h2 className="pt-2 text-sm font-semibold uppercase tracking-wide text-slate-500">Statistics · {dataset.name}</h2><Stats datasetId={dataset.id} /></>) : <NoDataset />}
    </div>
  );
}

