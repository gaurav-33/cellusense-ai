import { useEffect, useState } from "react";
import { api, download, errText } from "../api";
import { Card, QualityBadge, Spinner } from "../components/ui";

type HistItem = {
  id: number;
  created_at: string;
  rsrp_dbm: number;
  quality: string;
  method: string;
  propagation_model: string;
  path_loss_db: number;
};

export default function History() {
  const [items, setItems] = useState<HistItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState("");

  useEffect(() => {
    api<{ predictions: HistItem[] }>("/api/predictions?limit=50")
      .then((r) => setItems(r.predictions))
      .catch((e) => setErr(errText(e)))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-5">
      <div className="butter-card rounded-2xl px-4 py-3 sm:px-5">
        <h1 className="text-lg font-bold text-espresso-900 sm:text-xl">Prediction History</h1>
        <p className="text-xs text-espresso-500">Recent signal predictions with one-click CSV and PDF export.</p>
      </div>

      {err && <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{err}</div>}

      <Card>
        {loading ? (
          <Spinner text="Loading predictions..." />
        ) : items.length === 0 ? (
          <p className="text-sm text-espresso-500">No predictions yet. Open the Live Map to run one automatically.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-butter-300 text-espresso-500">
                <tr>
                  <th className="py-2 pr-3 font-medium">#</th>
                  <th className="py-2 pr-3 font-medium">RSRP</th>
                  <th className="py-2 pr-3 font-medium">Quality</th>
                  <th className="py-2 pr-3 font-medium">Method</th>
                  <th className="py-2 pr-3 font-medium">Model</th>
                  <th className="py-2 pr-3 font-medium">Path Loss</th>
                  <th className="py-2 text-right font-medium">Export</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-butter-200">
                {items.map((p) => (
                  <tr key={p.id}>
                    <td className="py-2.5 pr-3 font-mono text-espresso-500">{p.id}</td>
                    <td className="py-2.5 pr-3 font-mono font-semibold text-espresso-900">{p.rsrp_dbm.toFixed(1)} dBm</td>
                    <td className="py-2.5 pr-3"><QualityBadge q={p.quality} /></td>
                    <td className="py-2.5 pr-3 uppercase text-espresso-700">{p.method}</td>
                    <td className="py-2.5 pr-3 text-espresso-700">{p.propagation_model}</td>
                    <td className="py-2.5 pr-3 font-mono text-espresso-700">{p.path_loss_db.toFixed(1)} dB</td>
                    <td className="py-2.5 text-right space-x-2">
                      <button
                        type="button"
                        onClick={() => download(`/api/reports/predictions/${p.id}.csv`, `prediction_${p.id}.csv`)}
                        className="rounded-lg border border-butter-300 bg-butter-50 px-2.5 py-1 font-medium text-espresso-700 hover:bg-butter-200"
                      >
                        CSV
                      </button>
                      <button
                        type="button"
                        onClick={() => download(`/api/reports/predictions/${p.id}.pdf`, `prediction_${p.id}.pdf`)}
                        className="rounded-lg border border-butter-300 bg-butter-50 px-2.5 py-1 font-medium text-espresso-700 hover:bg-butter-200"
                      >
                        PDF
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
