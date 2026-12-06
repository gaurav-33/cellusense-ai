import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { Card, DataTable, DownloadButton, ErrorNotice, Notice, PageHeader, Spinner, fmt } from "../components/ui";
import { useApp } from "../context";

export default function Reports() {
  const { user } = useApp();
  const [preds, setPreds] = useState<any[] | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const [model, setModel] = useState<any>(null);
  let last: string | null = null;
  try { last = localStorage.getItem("cellusense.lastAnalysis"); } catch { /* storage unavailable */ }

  useEffect(() => {
    api("/api/predictions?limit=25").then((r) => setPreds(r.predictions)).catch(setErr);
    api("/api/models/metrics").then(setModel).catch(setErr);
  }, [user]);

  return (
    <div className="space-y-5">
      <PageHeader title="Reports" subtitle="Export prediction results and coverage analyses as CSV or PDF. Every report states that values are model-generated estimates." />
      <ErrorNotice error={err} />
      <Card title="Coverage analysis">
        {last ? (
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <span>Most recent analysis from the Coverage Map: <b>#{last}</b></span>
            <DownloadButton path={`/api/reports/coverage/${last}.csv`} filename={`coverage_${last}.csv`}>Coverage CSV</DownloadButton>
            <DownloadButton path={`/api/reports/coverage/${last}.pdf`} filename={`coverage_${last}.pdf`}>Coverage PDF</DownloadButton>
            <DownloadButton path={`/api/reports/coverage/${last}.html`} filename={`coverage_${last}.html`}>Interactive map (HTML)</DownloadButton>
          </div>
        ) : <Notice>No coverage analysis yet. Compute one on the <Link className="underline" to="/map">Coverage Map</Link>.</Notice>}
      </Card>
      <Card title="Model evaluation">
        {model?.available ? (
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <span>Active model <b>{model.version}</b> ({model.selected_label}) · hold-out RMSE {fmt(model.metrics.test.rmse, 2)} dB</span>
            <DownloadButton path="/api/reports/model.pdf" filename={`model_${model.version}.pdf`}>Model PDF</DownloadButton>
          </div>
        ) : <Notice>No trained model yet.</Notice>}
      </Card>
      <Card title="Prediction history" right={<span className="text-xs text-slate-500">{user ? "your predictions" : "anonymous predictions (log in to keep them private)"}</span>}>
        {!preds ? <Spinner /> : (
          <DataTable empty="No predictions yet. Make one on the Signal Prediction page."
            columns={[{ key: "id", label: "#" }, { key: "t", label: "Time" }, { key: "r", label: "RSRP (dBm)", align: "right" }, { key: "q", label: "Quality" }, { key: "m", label: "Method" }, { key: "p", label: "Propagation model" }, { key: "x", label: "Export" }]}
            rows={preds.map((p) => ({ id: p.id, t: new Date(p.created_at).toLocaleString(), r: fmt(p.rsrp_dbm), q: p.quality, m: p.method, p: p.propagation_model,
              x: <span className="flex gap-2"><DownloadButton path={`/api/reports/predictions/${p.id}.csv`} filename={`prediction_${p.id}.csv`}>CSV</DownloadButton><DownloadButton path={`/api/reports/predictions/${p.id}.pdf`} filename={`prediction_${p.id}.pdf`}>PDF</DownloadButton></span> }))} />
        )}
      </Card>
    </div>
  );
}
