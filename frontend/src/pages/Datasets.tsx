import { useEffect, useState, type FormEvent } from "react";
import { api, errText } from "../api";
import { Card, ProvenanceBadge, Spinner } from "../components/ui";
import { useApp } from "../context";

export default function Datasets() {
  const { datasets, refreshDatasets, datasetId, setDatasetId } = useApp();
  const [name, setName] = useState("");
  const [provenance, setProvenance] = useState("measured");
  const [source, setSource] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [jobMsg, setJobMsg] = useState("");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  useEffect(() => {
    refreshDatasets();
  }, [refreshDatasets]);

  const handleUpload = async (e: FormEvent) => {
    e.preventDefault();
    if (!file) return setErr("Please select a CSV file.");
    setBusy(true);
    setErr("");
    setMsg("");
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("name", name.trim() || file.name.replace(/\.csv$/i, ""));
      form.append("provenance", provenance);
      form.append("source", source.trim() || "Uploaded CSV");
      const res = await api<{ dataset: { id: number; name: string; row_count: number } }>("/api/datasets/upload", { form });
      await refreshDatasets();
      setDatasetId(res.dataset.id);
      setMsg(`Uploaded "${res.dataset.name}" (${res.dataset.row_count} rows).`);
      setName("");
      setSource("");
      setFile(null);
    } catch (ex) {
      setErr(errText(ex));
    } finally {
      setBusy(false);
    }
  };

  const handleGenerateDemo = async () => {
    setBusy(true);
    setErr("");
    setMsg("");
    try {
      const res = await api<{ dataset: { id: number; name: string } }>("/api/datasets/synthetic", {
        body: { name: `demo-${Date.now().toString().slice(-4)}`, n_sites: 6, n_points: 1000 },
      });
      await refreshDatasets();
      setDatasetId(res.dataset.id);
      setMsg(`Created demo dataset "${res.dataset.name}".`);
    } catch (ex) {
      setErr(errText(ex));
    } finally {
      setBusy(false);
    }
  };

  const handleTrain = async (id: number) => {
    setBusy(true);
    setErr("");
    setMsg("");
    setJobMsg("Starting training...");
    try {
      const start = await api<{ job_id: string }>("/api/models/train", {
        body: { dataset_id: id, algorithms: ["linear_regression", "gradient_boosting"], n_iter: 3, n_splits: 3 },
      });
      let done = false;
      while (!done) {
        await new Promise((r) => setTimeout(r, 800));
        const j = await api<{ status: string; message: string; error?: string; result?: { version: string; selected_model: string } }>(
          `/api/models/jobs/${start.job_id}`,
        );
        setJobMsg(j.message);
        if (j.status === "completed") {
          done = true;
          setMsg(`Trained & activated model ${j.result?.version} (${j.result?.selected_model}).`);
        } else if (j.status === "failed") {
          throw new Error(j.error || "Training failed");
        }
      }
    } catch (ex) {
      setErr(errText(ex));
    } finally {
      setBusy(false);
      setJobMsg("");
    }
  };

  const handleDelete = async (id: number) => {
    setErr("");
    try {
      await api(`/api/datasets/${id}`, { method: "DELETE" });
      await refreshDatasets();
    } catch (ex) {
      setErr(errText(ex));
    }
  };

  return (
    <div className="space-y-5">
      <div className="butter-card flex flex-wrap items-center justify-between gap-3 rounded-2xl px-4 py-3 sm:px-5">
        <div>
          <h1 className="text-lg font-bold text-espresso-900 sm:text-xl">Datasets &amp; Model Training</h1>
          <p className="text-xs text-espresso-500">Upload your CSV measurements or create a quick demo dataset and train an ML model.</p>
        </div>
        <button
          type="button"
          onClick={handleGenerateDemo}
          disabled={busy}
          className="rounded-xl border border-amberwarm/40 bg-amber-50 px-3.5 py-2 text-xs font-semibold text-amberwarm-dark transition hover:bg-amber-100 disabled:opacity-60"
        >
          Generate Demo Dataset
        </button>
      </div>

      {err && <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{err}</div>}
      {msg && <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{msg}</div>}
      {jobMsg && <Spinner text={`Training: ${jobMsg}`} />}

      <div className="grid gap-5 lg:grid-cols-12">
        <Card title="Upload Measurement CSV" subtitle="Requires at least latitude, longitude, and rsrp_dbm columns." className="lg:col-span-5">
          <form onSubmit={handleUpload} className="space-y-3 text-sm">
            <div>
              <label className="mb-1 block text-xs font-medium text-espresso-700">CSV File</label>
              <input
                type="file"
                accept=".csv"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                className="w-full rounded-xl border border-butter-300 bg-butter-50 px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-espresso-700">Dataset Name</label>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. campus-drive-test"
                className="w-full rounded-xl border border-butter-300 bg-butter-50 px-3 py-2 text-xs focus:border-amberwarm focus:outline-none"
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-espresso-700">Provenance</label>
                <select
                  value={provenance}
                  onChange={(e) => setProvenance(e.target.value)}
                  className="w-full rounded-xl border border-butter-300 bg-butter-50 px-3 py-2 text-xs focus:border-amberwarm focus:outline-none"
                >
                  <option value="measured">Measured</option>
                  <option value="imported_third_party">Imported</option>
                  <option value="simulated">Simulated</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-espresso-700">Source</label>
                <input
                  type="text"
                  value={source}
                  onChange={(e) => setSource(e.target.value)}
                  placeholder="Field drive test"
                  className="w-full rounded-xl border border-butter-300 bg-butter-50 px-3 py-2 text-xs focus:border-amberwarm focus:outline-none"
                />
              </div>
            </div>
            <button
              type="submit"
              disabled={busy}
              className="w-full rounded-xl bg-amberwarm py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-amberwarm-dark disabled:opacity-60"
            >
              {busy ? "Uploading..." : "Upload Dataset"}
            </button>
          </form>
        </Card>

        <Card title="Stored Datasets" subtitle={`${datasets.length} available`} className="lg:col-span-7">
          {datasets.length === 0 ? (
            <p className="text-sm text-espresso-500">No datasets yet. Upload a CSV or click &ldquo;Generate Demo Dataset&rdquo;.</p>
          ) : (
            <div className="space-y-2.5">
              {datasets.map((d) => (
                <div
                  key={d.id}
                  className={`flex flex-wrap items-center justify-between gap-3 rounded-xl border p-3 ${
                    d.id === datasetId ? "border-amberwarm/60 bg-amber-50/50" : "border-butter-300 bg-butter-50"
                  }`}
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => setDatasetId(d.id)}
                        className="truncate text-sm font-semibold text-espresso-900 hover:underline"
                      >
                        {d.name}
                      </button>
                      <ProvenanceBadge provenance={d.provenance} />
                    </div>
                    <div className="mt-0.5 text-xs text-espresso-500">
                      {d.row_count.toLocaleString()} rows · {d.n_stations ?? 0} base stations · {d.source}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => handleTrain(d.id)}
                      disabled={busy}
                      className="rounded-lg bg-espresso-900 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-espresso-700 disabled:opacity-50"
                    >
                      Train ML
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDelete(d.id)}
                      disabled={busy}
                      className="rounded-lg border border-butter-300 px-2.5 py-1.5 text-xs text-espresso-700 hover:bg-red-50 hover:text-red-700"
                    >
                      Delete
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
