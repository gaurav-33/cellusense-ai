import { useEffect, useState } from "react";
import { NavLink, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { api } from "./api";
import AuthModal from "./components/AuthModal";
import { LogoMark } from "./components/Brand";
import PageGuide from "./components/PageGuide";
import { ProvenanceBadge } from "./components/ui";
import { useApp } from "./context";
import Analytics from "./pages/Analytics";
import CoverageMap from "./pages/CoverageMap";
import Dashboard from "./pages/Dashboard";
import Datasets from "./pages/Datasets";
import Help from "./pages/Help";
import Planning from "./pages/Planning";
import Prediction from "./pages/Prediction";
import Reports from "./pages/Reports";

const NAV = [
  { to: "/", label: "Dashboard", icon: "M3 13h8V3H3v10zm0 8h8v-6H3v6zm10 0h8V11h-8v10zm0-18v6h8V3h-8z" },
  { to: "/predict", label: "Signal Prediction", icon: "M5 12.55a11 11 0 0 1 14 0M8.5 16a6 6 0 0 1 7 0M12 20h.01" },
  { to: "/map", label: "Coverage Map", icon: "M9 20l-6-2V4l6 2m0 14l6-2m-6 2V6m6 12l6 2V6l-6-2m0 14V4" },
  { to: "/analytics", label: "Model Analytics", icon: "M4 20V10m6 10V4m6 16v-7m6 7H2" },
  { to: "/planning", label: "Network Planning", icon: "M12 2v4m0 12v4M2 12h4m12 0h4M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z" },
  { to: "/datasets", label: "Datasets", icon: "M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zm0 0v6c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6" },
  { to: "/reports", label: "Reports", icon: "M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9l-6-6zM14 3v6h6M8 13h8M8 17h5" },
  { to: "/help", label: "Help & Guide", icon: "M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3M12 17h.01" },
];
const TABS = ["/", "/predict", "/map", "/planning"];

const Icon = ({ d }: { d: string }) => (
  <svg viewBox="0 0 24 24" className="h-[18px] w-[18px] shrink-0" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d={d} /></svg>
);

export default function App() {
  const { dark, toggleTheme, user, logout, setAuthOpen, datasets, datasetId, setDatasetId, dataset } = useApp();
  const [health, setHealth] = useState<{ status: string; model_loaded: string | null } | null>(null);
  const [offline, setOffline] = useState(false);
  const [menu, setMenu] = useState(false);
  const { pathname } = useLocation();

  useEffect(() => {
    api("/api/health").then((h) => { setHealth(h); setOffline(false); }).catch(() => setOffline(true));
  }, []);
  useEffect(() => { setMenu(false); window.scrollTo({ top: 0 }); }, [pathname]);
  useEffect(() => {
    document.body.style.overflow = menu ? "hidden" : "";
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setMenu(false);
    window.addEventListener("keydown", esc);
    return () => { window.removeEventListener("keydown", esc); document.body.style.overflow = ""; };
  }, [menu]);

  const navCls = ({ isActive }: { isActive: boolean }) =>
    `group relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition-all duration-200 ${isActive ? "bg-white/15 font-medium text-white shadow-inner" : "text-indigo-200/80 hover:translate-x-1 hover:bg-white/10 hover:text-white"}`;

  return (
    <div className="flex min-h-screen">
      <aside aria-label="Main navigation" className={`fixed inset-y-0 left-0 z-[900] flex w-64 transform flex-col bg-gradient-to-b from-ink-900 via-ink-900 to-[#2a1a63] text-slate-300 shadow-2xl transition-transform duration-300 md:sticky md:top-0 md:h-screen md:w-60 md:translate-x-0 md:shadow-none ${menu ? "translate-x-0" : "-translate-x-full"}`}>
        <div className="flex items-center gap-3 border-b border-white/10 px-4 py-4">
          <LogoMark />
          <div className="min-w-0"><div className="text-sm font-bold text-white">CelluSense <span className="gradient-text">AI</span></div><div className="text-[11px] text-indigo-200/70">Network intelligence</div></div>
          <button className="ml-auto rounded-lg p-1.5 text-white/70 hover:bg-white/10 md:hidden" aria-label="Close menu" onClick={() => setMenu(false)}><Icon d="M6 6l12 12M18 6 6 18" /></button>
        </div>
        <nav className="stagger flex-1 space-y-1 overflow-y-auto p-3">
          {NAV.map((n) => (
            <NavLink key={n.to} to={n.to} end={n.to === "/"} className={navCls}>
              {({ isActive }) => (<>
                <span className={`absolute left-0 top-1/2 h-5 w-1 -translate-y-1/2 rounded-r-full bg-gradient-to-b from-bloom to-aqua transition-opacity ${isActive ? "opacity-100" : "opacity-0"}`} />
                <Icon d={n.icon} />{n.label}
              </>)}
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-white/10 p-3 text-[11px] leading-relaxed text-indigo-200/70">
          Predictions are model estimates. Simulated data is labelled and never presented as measured network data.
        </div>
      </aside>
      <div className={`fixed inset-0 z-[800] bg-ink-950/60 backdrop-blur-sm transition-opacity duration-300 md:hidden ${menu ? "opacity-100" : "pointer-events-none opacity-0"}`} onClick={() => setMenu(false)} />

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-[700] flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-slate-200/70 bg-white/80 px-3 py-2.5 backdrop-blur-lg sm:px-4 dark:border-ink-700 dark:bg-ink-950/80">
          <button className="rounded-lg p-2 text-slate-700 hover:bg-accent/10 md:hidden dark:text-slate-200" aria-label="Open menu" onClick={() => setMenu(true)}><Icon d="M4 6h16M4 12h16M4 18h16" /></button>
          <div className="flex min-w-0 items-center gap-2 text-sm">
            <span className="hidden text-slate-500 sm:inline dark:text-slate-400">Dataset</span>
            <select className="max-w-[150px] min-h-[40px] truncate rounded-xl border border-slate-300 bg-white px-2 py-1.5 text-base sm:min-h-0 sm:text-sm transition focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/30 sm:max-w-[220px] dark:border-ink-700 dark:bg-ink-800" value={datasetId ?? ""}
              onChange={(e) => setDatasetId(e.target.value ? Number(e.target.value) : null)} aria-label="Active dataset">
              {datasets.length === 0 && <option value="">none</option>}
              {datasets.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </select>
            {dataset && <ProvenanceBadge provenance={dataset.provenance} />}
          </div>
          <div className="ml-auto flex items-center gap-2 text-sm">
            <span className={`hidden items-center gap-1.5 text-xs lg:flex ${offline ? "text-red-500" : "text-slate-500 dark:text-slate-400"}`}>
              <span className="relative flex h-2 w-2"><span className={`absolute inline-flex h-full w-full animate-ping rounded-full opacity-60 ${offline ? "bg-red-500" : "bg-emerald-500"}`} /><span className={`relative h-2 w-2 rounded-full ${offline ? "bg-red-500" : "bg-emerald-500"}`} /></span>
              {offline ? "API offline" : `API ok${health?.model_loaded ? ` · model ${health.model_loaded}` : " · no model"}`}
            </span>
            <NavLink to="/help" className="flex h-10 w-10 items-center justify-center rounded-full border border-accent/40 sm:h-8 sm:w-8 text-accent transition hover:bg-accent hover:text-white dark:text-accent-light" aria-label="Help" title="Help & guide"><Icon d="M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3M12 17h.01" /></NavLink>
            <button onClick={toggleTheme} className="flex h-10 w-10 items-center justify-center rounded-full border border-slate-300 transition hover:rotate-12 sm:h-8 sm:w-8 hover:border-accent dark:border-ink-700" aria-label={dark ? "Switch to light theme" : "Switch to dark theme"} title={dark ? "Light theme" : "Dark theme"}>
              <Icon d={dark ? "M12 4V2m0 20v-2m8-8h2M2 12h2m13.7-5.7 1.4-1.4M4.9 19.1l1.4-1.4m0-11.4L4.9 4.9m14.2 14.2-1.4-1.4M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z" : "M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"} />
            </button>
            {user ? (
              <button onClick={logout} className="max-w-[140px] truncate rounded-xl border border-slate-300 px-3 py-2.5 text-xs sm:py-1.5 transition hover:border-accent dark:border-ink-700" title={`${user.email} · Log out`}><span className="hidden sm:inline">{user.email} · </span>Log out</button>
            ) : (
              <button onClick={() => setAuthOpen(true)} className="btn-shine rounded-xl bg-gradient-to-r from-accent to-bloom px-4 py-2.5 text-xs font-semibold sm:py-1.5 text-white shadow-md shadow-accent/30 transition active:scale-95">Log in</button>
            )}
          </div>
        </header>
        {offline && (
          <div className="m-4 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-800 dark:border-red-500/40 dark:bg-red-500/10 dark:text-red-300">
            Cannot reach the API. Start the backend (<code className="font-mono">uvicorn app.main:create_app --factory --port 8000</code>) or use docker compose.
          </div>
        )}
        <main className="min-w-0 flex-1 p-3 pb-24 sm:p-5 md:p-6 md:pb-6">
          <div key={pathname} className="page-enter">
            {pathname !== "/help" && <PageGuide />}
            <Routes>
              <Route path="/" element={<Dashboard />} />
              <Route path="/predict" element={<Prediction />} />
              <Route path="/map" element={<CoverageMap />} />
              <Route path="/analytics" element={<Analytics />} />
              <Route path="/planning" element={<Planning />} />
              <Route path="/datasets" element={<Datasets />} />
              <Route path="/reports" element={<Reports />} />
              <Route path="/help" element={<Help />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </div>
        </main>
      </div>

      <nav aria-label="Quick navigation" className="fixed inset-x-0 bottom-0 z-[750] flex border-t border-slate-200/70 bg-white/90 pb-[env(safe-area-inset-bottom)] backdrop-blur-lg md:hidden dark:border-ink-700 dark:bg-ink-950/90">
        {NAV.filter((n) => TABS.includes(n.to)).map((n) => (
          <NavLink key={n.to} to={n.to} end={n.to === "/"} className={({ isActive }) => `flex min-w-0 flex-1 flex-col items-center gap-0.5 py-2 text-[10px] transition ${isActive ? "font-semibold text-accent dark:text-accent-light" : "text-slate-500 dark:text-slate-400"}`}>
            <Icon d={n.icon} /><span className="truncate">{n.label.replace("Signal ", "").replace("Network ", "").replace("Coverage ", "")}</span>
          </NavLink>
        ))}
        <button onClick={() => setMenu(true)} className="flex flex-1 flex-col items-center gap-0.5 py-2 text-[10px] text-slate-500 dark:text-slate-400"><Icon d="M4 6h16M4 12h16M4 18h16" />More</button>
      </nav>
      <AuthModal />
    </div>
  );
}
