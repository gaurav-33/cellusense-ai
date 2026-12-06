import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import Plot from "../components/Plot";
import { Card, DataTable, ErrorNotice, Notice, PageHeader, ProvenanceBadge, Spinner, Stat, fmt } from "../components/ui";
import GettingStarted from "../components/GettingStarted";
import { useApp } from "../context";

type Dist = { n: number; strong: number; moderate: number; weak: number; label?: string; mean_dbm?: number; definition?: string };

const pct = (d: Dist | null, k: "strong" | "moderate" | "weak") => (d && d.n > 0 ? (100 * d[k]) / d.n : 0);
const CLASS_COLORS = { strong: "#16a34a", moderate: "#d97706", weak: "#dc2626" } as const;

export default function Dashboard() {
  const { datasetId, datasets } = useApp();
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true); setError(null);
    api(`/api/dashboard${datasetId ? `?dataset_id=${datasetId}` : ""}`).then(setData).catch(setError).finally(() => setLoading(false));
  }, [datasetId, datasets.length]);

  if (loading) return <Spinner />;
  const d = data;
  const predicted: Dist | null = d?.predicted ?? null;
  const observed: Dist | null = d?.observed ?? null;
  const cov = d?.coverage_overview;
  const m = d?.model;

  return (
    <div className="space-y-5">
      <PageHeader title="Network overview" subtitle="Dataset, model and coverage summary for the selected dataset."
        actions={d?.dataset && <ProvenanceBadge provenance={d.dataset.provenance} />} />
      <ErrorNotice error={error} />
      <GettingStarted steps={[
        { done: datasets.length > 0, title: "Create a dataset", text: "Generate a simulated dataset or upload a CSV.", to: "/datasets", cta: "Open Datasets" },
        { done: !!m, title: "Train the models", text: "Compare four models on unseen map areas.", to: "/datasets", cta: "Train a model" },
        { done: !!predicted?.n, title: "Predict a signal", text: "Estimate RSRP at any spot near a tower.", to: "/predict", cta: "Make a prediction" },
        { done: !!cov, title: "View coverage", text: "Paint strong and weak zones on the map.", to: "/map", cta: "Open the map" },
      ]} />
      {d?.notes?.map((n: string) => <Notice key={n} kind="warn">{n} <Link className="font-semibold underline" to="/datasets">Open Datasets</Link></Notice>)}
      {d?.dataset?.provenance === "simulated" && (
        <Notice kind="warn"><b>Simulated data.</b> Everything below is derived from a synthetic dataset generated from propagation formulas. These are not measurements of any real network, and model metrics reflect fit to the simulator.</Notice>
      )}

      <div className="stagger grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat help="Towers (cells) stored in the selected dataset." label="Base stations" value={d?.stations?.stations ?? "–"} hint={d?.stations ? `${d.stations.sites} sites · ${d.dataset.provenance}` : undefined} />
        <Stat help="Locations where signal strength was recorded or simulated." label="Measurement points" value={d?.measurements?.count?.toLocaleString() ?? "–"} hint={d?.measurements ? `${d.measurements.provenance} data` : undefined} />
        <Stat help="Average predicted signal strength in dBm. Closer to zero is stronger." label="Avg predicted RSRP" value={predicted?.mean_dbm !== undefined ? `${fmt(predicted.mean_dbm)} dBm` : "–"}
          hint={predicted ? (predicted.label?.startsWith("ML") ? `ML model ${(predicted as any).model_version}` : "physics model") : "no predictions yet"} />
        <Stat help="Typical prediction error in dB on map areas the model never saw. Lower is better." label="Model RMSE (hold-out)" value={m ? `${fmt(m.test.rmse, 2)} dB` : "–"} hint={m ? `${m.label} · R² ${fmt(m.test.r2, 3)}` : "train a model"} />
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Signal strength distribution (% of points)">
          {observed?.n || predicted?.n ? (
            <>
              <Plot height={240} data={(["strong", "moderate", "weak"] as const).map((k) => ({
                  type: "bar", orientation: "h", name: k[0].toUpperCase() + k.slice(1), marker: { color: CLASS_COLORS[k] },
                  y: ["Dataset RSRP", "Predicted RSRP"].filter((_, i) => (i === 0 ? observed?.n : predicted?.n)),
                  x: [observed?.n ? pct(observed, k) : null, predicted?.n ? pct(predicted, k) : null].filter((v) => v !== null),
                  hovertemplate: "%{x:.1f}%<extra>" + k + "</extra>" }))}
                layout={{ barmode: "stack", xaxis: { range: [0, 100], title: { text: "% of points" } }, margin: { l: 110, r: 10, t: 10, b: 70 }, legend: { orientation: "h", y: -0.4 } }} />
              <p className="mt-1 text-xs text-slate-500">{observed?.definition}. {observed?.label}. {predicted?.label}.</p>
            </>
          ) : <p className="py-8 text-center text-sm text-slate-400">No signal data yet.</p>}
        </Card>

        <Card title="Network coverage overview">
          {cov ? (
            <>
              <Plot height={200} data={[{ type: "bar", orientation: "h", y: ["Coverage"], x: [cov.pct_strong], name: "Strong", marker: { color: "#16a34a" } },
                { type: "bar", orientation: "h", y: ["Coverage"], x: [cov.pct_moderate], name: "Moderate", marker: { color: "#d97706" } },
                { type: "bar", orientation: "h", y: ["Coverage"], x: [cov.pct_weak], name: "Weak", marker: { color: "#dc2626" } }]}
                layout={{ barmode: "stack", xaxis: { range: [0, 100], title: { text: "% of area" } }, margin: { l: 10, r: 10, t: 10, b: 80 }, legend: { orientation: "h", y: -0.55 } }} />
              <div className="grid grid-cols-3 gap-2 text-center text-sm">
                <div><div className="font-mono text-lg">{fmt(cov.area_km2, 0)}</div><div className="text-xs text-slate-500">km² analysed</div></div>
                <div><div className="font-mono text-lg">{fmt(cov.mean_rsrp_dbm)}</div><div className="text-xs text-slate-500">mean RSRP dBm</div></div>
                <div><div className="font-mono text-lg">{cov.n_stations_used}</div><div className="text-xs text-slate-500">stations used</div></div>
              </div>
              <p className="mt-2 text-xs text-slate-500">{cov.label}. Grid {cov.resolution_m} m. <Link to="/map" className="underline">Open map</Link></p>
              <p className="mt-1 text-xs text-slate-500">Not directly comparable with the point distribution on the left: this is the best server across <i>all</i> bands for an outdoor user without fading, while dataset points are sampled per band, include indoor users and shadow fading, and many sit near cell edges (wide 5G carriers also have low per-resource-element RSRP).</p>
            </>
          ) : <p className="py-8 text-center text-sm text-slate-400">No stations with complete parameters in this dataset.</p>}
        </Card>
      </div>

      <Card title="Model evaluation (held-out geographic groups)" right={m && <Link to="/analytics" className="text-xs text-accent underline">Details</Link>}>
        {m ? (
          <>
            <DataTable columns={[{ key: "model", label: "Model" }, { key: "mae", label: "MAE (dB)", align: "right" }, { key: "rmse", label: "RMSE (dB)", align: "right" },
              { key: "r2", label: "R²", align: "right" }, { key: "cv", label: "CV RMSE (dB)", align: "right" }]}
              rows={Object.values(m.all_models).map((v: any) => ({
                model: <span>{v.label}{v.label === m.label ? " ★" : ""}</span>,
                mae: fmt(v.test.mae, 2), rmse: fmt(v.test.rmse, 2), r2: fmt(v.test.r2, 3), cv: fmt(v.cv.rmse, 2) }))} />
            <p className="mt-2 text-xs text-slate-500">★ selected by lowest grouped cross-validation RMSE. {m.interpretation}</p>
          </>
        ) : <p className="py-6 text-center text-sm text-slate-400">No trained model. Train one on the <Link className="underline" to="/datasets">Datasets</Link> page.</p>}
      </Card>
    </div>
  );
}
