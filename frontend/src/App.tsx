import { useEffect, useState } from "react";
import { NavLink, Navigate, Route, Routes } from "react-router-dom";
import { api } from "./api";
import { LogoMark } from "./components/Brand";
import { ProvenanceBadge } from "./components/ui";
import { useApp } from "./context";
import Datasets from "./pages/Datasets";
import History from "./pages/History";
import LiveMap from "./pages/LiveMap";

const NAV = [
  { to: "/", label: "Live Map" },
  { to: "/datasets", label: "Datasets" },
  { to: "/history", label: "History" },
];

export default function App() {
  const { datasets, datasetId, setDatasetId, dataset } = useApp();
  const [health, setHealth] = useState<{ status: string; model_loaded: string | null } | null>(null);
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    api("/api/health")
      .then((h) => {
        setHealth(h);
        setOffline(false);
      })
      .catch(() => setOffline(true));
  }, []);

  return (
    <div className="min-h-screen flex flex-col">
      <header className="sticky top-0 z-[700] border-b border-butter-300 bg-butter-50/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-3 px-4 py-3 sm:px-6">
          <NavLink to="/" className="flex items-center gap-2.5">
            <LogoMark size={34} />
            <div>
              <div className="text-sm font-bold text-espresso-900">CelluSense AI</div>
              <div className="text-[11px] text-espresso-500">Signal &amp; Tower Explorer</div>
            </div>
          </NavLink>

          <nav className="flex items-center gap-1 rounded-xl border border-butter-300 bg-butter-100/80 p-1">
            {NAV.map((n) => (
              <NavLink
                key={n.to}
                to={n.to}
                end={n.to === "/"}
                className={({ isActive }) =>
                  `rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                    isActive ? "bg-amberwarm text-white shadow-sm" : "text-espresso-700 hover:bg-butter-200/70"
                  }`
                }
              >
                {n.label}
              </NavLink>
            ))}
          </nav>

          <div className="ml-auto flex flex-wrap items-center gap-2 text-xs">
            <select
              value={datasetId ?? ""}
              onChange={(e) => setDatasetId(e.target.value ? Number(e.target.value) : null)}
              aria-label="Active dataset"
              className="max-w-[180px] truncate rounded-xl border border-butter-300 bg-white px-2.5 py-1.5 text-xs font-medium text-espresso-900 focus:border-amberwarm focus:outline-none"
            >
              {datasets.length === 0 && <option value="">No dataset</option>}
              {datasets.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
            {dataset && <ProvenanceBadge provenance={dataset.provenance} />}

            <span className={`hidden items-center gap-1.5 rounded-full border border-butter-300 bg-butter-100 px-2.5 py-1 sm:inline-flex ${offline ? "text-red-700" : "text-espresso-700"}`}>
              <span className={`h-2 w-2 rounded-full ${offline ? "bg-red-500" : "bg-signal-excellent"}`} />
              {offline ? "API Offline" : health?.model_loaded ? `ML ${health.model_loaded}` : "Physics Ready"}
            </span>
          </div>
        </div>
      </header>

      {offline && (
        <div className="mx-auto mt-4 w-full max-w-7xl px-4 sm:px-6">
          <div className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-800">
            Cannot reach the backend API. Start it with <code className="font-mono">backend\.venv\Scripts\uvicorn app.main:create_app --factory --port 8000</code>.
          </div>
        </div>
      )}

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-5 sm:px-6">
        <Routes>
          <Route path="/" element={<LiveMap />} />
          <Route path="/datasets" element={<Datasets />} />
          <Route path="/history" element={<History />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </div>
  );
}
