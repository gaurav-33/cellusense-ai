import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import Plot from "../components/Plot";
import { Button, Card, DataTable, DownloadButton, ErrorNotice, Notice, PageHeader, Select, Spinner, Stat, fmt } from "../components/ui";

export default function Analytics() {
  const [c, setC] = useState<any>(null);
  const [versions, setVersions] = useState<any[]>([]);
  const [err, setErr] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const [dep, setDep] = useState("");
  const [tick, setTick] = useState(0);

  useEffect(() => {
    setLoading(true);
    Promise.all([api("/api/models/comparison"), api("/api/models/versions")])
      .then(([cmp, v]) => { setC(cmp); setVersions(v.versions); const f = cmp.shap?.dependence_points ? Object.keys(cmp.shap.dependence_points)[0] : ""; setDep((p) => p || f); })
      .catch(setErr).finally(() => setLoading(false));
  }, [tick]);

  if (loading) return <Spinner />;
  if (!c?.available) return <><PageHeader title="Model analytics" /><Notice kind="warn">{c?.message ?? "No model available."} Train one on the <Link className="underline" to="/datasets">Datasets</Link> page.</Notice><ErrorNotice error={err} /></>;

  const models = Object.entries(c.models) as [string, any][];
  const sel = c.models[c.selected_model];
  const labels = models.map(([, m]) => m.label);
  const ed = c.error_distribution;
  const ap: { actual: number; predicted: number }[] = c.actual_vs_predicted;
  const lo = Math.min(...ap.map((p) => p.actual)), hi = Math.max(...ap.map((p) => p.actual));
  const fi: any[] = c.feature_importance.slice(0, 12);
  const shap = c.shap;
  const depPts: any[] = shap?.dependence_points?.[dep] ?? [];

  return (
    <div className="space-y-5">
      <PageHeader title="Model analytics" subtitle={`Version ${c.version} · ${c.validation_scheme}`} actions={<DownloadButton path="/api/reports/model.pdf" filename={`model_${c.version}.pdf`}>PDF report</DownloadButton>} />
      <Notice kind="warn">{c.interpretation}</Notice>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <Stat label="Selected" value={c.selected_label} hint={c.selection_criterion} />
        <Stat label="Hold-out MAE" value={`${fmt(sel.test.mae, 2)} dB`} />
        <Stat label="Hold-out RMSE" value={`${fmt(sel.test.rmse, 2)} dB`} />
        <Stat label="Hold-out R²" value={fmt(sel.test.r2, 3)} />
        <Stat label={`${Math.round(c.uncertainty.nominal_coverage * 100)}% interval`} value={`±${fmt(c.uncertainty.half_width_db)} dB`} hint={`hold-out coverage ${fmt(c.uncertainty.empirical_test_coverage * 100, 0)}%`} />
      </div>

      <Card title="Algorithm comparison">
        <DataTable columns={[{ key: "m", label: "Model" }, { key: "cmae", label: "CV MAE", align: "right" }, { key: "crmse", label: "CV RMSE", align: "right" }, { key: "cr2", label: "CV R²", align: "right" },
          { key: "tmae", label: "Test MAE", align: "right" }, { key: "trmse", label: "Test RMSE", align: "right" }, { key: "tr2", label: "Test R²", align: "right" }, { key: "train", label: "Train RMSE", align: "right" }]}
          rows={[...models.map(([k, m]) => ({ m: <span className={k === c.selected_model ? "font-semibold text-accent" : ""}>{m.label}{k === c.selected_model ? " ★" : ""}</span>, cmae: fmt(m.cv.mae, 2), crmse: fmt(m.cv.rmse, 2), cr2: fmt(m.cv.r2, 3), tmae: fmt(m.test.mae, 2), trmse: fmt(m.test.rmse, 2), tr2: fmt(m.test.r2, 3), train: fmt(m.train.rmse, 2) })),
            ...(c.physics_baseline ? [{ m: <em>Physics baseline (not trained)</em>, cmae: "–", crmse: "–", cr2: "–", tmae: fmt(c.physics_baseline.mae, 2), trmse: fmt(c.physics_baseline.rmse, 2), tr2: fmt(c.physics_baseline.r2, 3), train: "–" }] : [])]} />
        <p className="mt-2 text-xs text-slate-500">★ chosen on grouped cross-validation (validation) performance, not training performance. Train RMSE is shown only to reveal overfitting. On simulated data the physics baseline is expected to be hard to beat, because the labels come from the same formulas plus noise.</p>
        <Plot height={260} data={[{ type: "bar", name: "CV RMSE", x: labels, y: models.map(([, m]) => m.cv.rmse), marker: { color: "#06b6d4" } }, { type: "bar", name: "Test RMSE", x: labels, y: models.map(([, m]) => m.test.rmse), marker: { color: "#8b5cf6" } },
          ...(c.physics_baseline ? [{ type: "scatter", mode: "lines", name: "Physics baseline", x: labels, y: labels.map(() => c.physics_baseline.rmse), line: { dash: "dash", color: "#f59e0b" } }] : [])]} layout={{ barmode: "group", yaxis: { title: { text: "RMSE (dB)" } } }} />
      </Card>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="Actual vs predicted RSRP (hold-out)"><Plot height={340} data={[{ type: "scatter", mode: "markers", x: ap.map((p) => p.actual), y: ap.map((p) => p.predicted), marker: { size: 5, opacity: 0.55, color: "#8b5cf6" }, name: "points" },
          { type: "scatter", mode: "lines", x: [lo, hi], y: [lo, hi], line: { dash: "dash", color: "#ef4444" }, name: "ideal" }]} layout={{ xaxis: { title: { text: "Actual (dBm)" } }, yaxis: { title: { text: "Predicted (dBm)" } } }} /></Card>
        <Card title="Prediction error distribution (actual − predicted)"><Plot height={340} data={[{ type: "bar", x: ed.edges.slice(0, -1).map((e: number, i: number) => (e + ed.edges[i + 1]) / 2), y: ed.counts, marker: { color: "#06b6d4" } }]} layout={{ bargap: 0.04, xaxis: { title: { text: "Error (dB)" } }, yaxis: { title: { text: "Count" } } }} />
          <p className="text-xs text-slate-500">mean {fmt(ed.mean, 2)} dB · σ {fmt(ed.std, 2)} dB · 5–95%: {fmt(ed.p05)} … {fmt(ed.p95)} dB · 90% of |errors| ≤ {fmt(ed.abs_p90)} dB</p></Card>
        <Card title="Permutation feature importance"><Plot height={360} data={[{ type: "bar", orientation: "h", y: fi.map((f) => f.feature).reverse(), x: fi.map((f) => f.importance_rmse_increase_db).reverse(), marker: { color: "#8b5cf6" } }]} layout={{ margin: { l: 190, r: 10, t: 8, b: 40 }, xaxis: { title: { text: "RMSE increase when shuffled (dB)" } } }} />
          <p className="text-xs text-slate-500">Measured on held-out groups. Distance and log-distance are shuffled together because they carry the same information.</p></Card>
        <Card title="SHAP explanations">
          {shap?.available ? (
            <>
              <Plot height={250} data={[{ type: "bar", orientation: "h", y: Object.keys(shap.mean_abs_shap).slice(0, 10).reverse(), x: Object.values(shap.mean_abs_shap).slice(0, 10).reverse(), marker: { color: "#06b6d4" } }]} layout={{ margin: { l: 170, r: 10, t: 8, b: 40 }, xaxis: { title: { text: "mean |SHAP| (dB)" } } }} />
              {Object.keys(shap.dependence_points).length > 0 && <>
                <div className="mt-2 w-56"><Select value={dep} onChange={setDep} options={Object.keys(shap.dependence_points).map((k) => ({ value: k, label: `Dependence: ${k}` }))} /></div>
                <Plot height={230} data={[{ type: "scatter", mode: "markers", x: depPts.map((p) => p.value), y: depPts.map((p) => p.shap), marker: { size: 5, opacity: 0.6, color: "#d946ef" } }]} layout={{ xaxis: { title: { text: dep } }, yaxis: { title: { text: "SHAP (dB)" } } }} /></>}
              <p className="text-xs text-slate-500">{shap.method} on {shap.n_samples} training samples; contributions in {shap.unit}.</p>
            </>
          ) : <Notice kind="warn">SHAP unavailable: {shap?.reason}. Permutation importance is shown instead.</Notice>}
        </Card>
      </div>

      <Card title="Model versions">
        <DataTable columns={[{ key: "v", label: "Version" }, { key: "a", label: "Algorithm" }, { key: "p", label: "Trained on" }, { key: "r", label: "Test RMSE", align: "right" }, { key: "s", label: "Status" }, { key: "x", label: "" }]}
          rows={versions.map((v) => ({ v: v.version, a: v.algorithm, p: v.trained_on_provenance, r: fmt(v.metrics?.test?.rmse, 2), s: v.is_active ? <span className="font-medium text-emerald-600">active</span> : "inactive",
            x: !v.is_active && <Button variant="secondary" onClick={async () => { try { await api(`/api/models/${v.version}/activate`, { method: "POST" }); setTick((t) => t + 1); } catch (e) { setErr(e); } }}>Activate</Button> }))} />
        <div className="mt-2"><ErrorNotice error={err} /></div>
      </Card>
    </div>
  );
}
