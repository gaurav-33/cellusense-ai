import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, getToken, setToken } from "./api";

export type Dataset = {
  id: number; name: string; provenance: "measured" | "simulated" | "imported_third_party"; source: string;
  description: string | null; row_count: number; n_stations: number | null; is_simulated: boolean; created_at: string;
};
export type User = { id: number; email: string; role: string };

const safeGet = (k: string) => { try { return localStorage.getItem(k); } catch { return null; } };
const safeSet = (k: string, v: string) => { try { localStorage.setItem(k, v); } catch { /* ignore */ } };

type Ctx = {
  dark: boolean; toggleTheme: () => void;
  user: User | null; login: (token: string, user: User) => void; logout: () => void;
  datasets: Dataset[]; refreshDatasets: () => Promise<void>;
  datasetId: number | null; setDatasetId: (id: number | null) => void; dataset: Dataset | null;
  authOpen: boolean; setAuthOpen: (v: boolean) => void;
};
const AppCtx = createContext<Ctx>(null as unknown as Ctx);
export const useApp = () => useContext(AppCtx);

export function AppProvider({ children }: { children: ReactNode }) {
  const [dark, setDark] = useState(() => {
    const s = safeGet("cellusense.theme");
    return s ? s === "dark" : window.matchMedia?.("(prefers-color-scheme: dark)").matches ?? false;
  });
  const [user, setUser] = useState<User | null>(null);
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [datasetId, setDatasetIdState] = useState<number | null>(() => { const v = safeGet("cellusense.dataset"); return v ? Number(v) : null; });
  const [authOpen, setAuthOpen] = useState(false);

  useEffect(() => { document.documentElement.classList.toggle("dark", dark); safeSet("cellusense.theme", dark ? "dark" : "light"); }, [dark]);

  const refreshDatasets = useCallback(async () => {
    try {
      const r = await api<{ datasets: Dataset[] }>("/api/datasets");
      setDatasets(r.datasets);
      setDatasetIdState((cur) => (cur && r.datasets.some((d) => d.id === cur) ? cur : r.datasets[0]?.id ?? null));
    } catch { /* API offline: pages show their own error */ }
  }, []);

  useEffect(() => {
    refreshDatasets();
    if (getToken()) api<User>("/api/auth/me").then(setUser).catch(() => setToken(null));
  }, [refreshDatasets]);

  const value = useMemo<Ctx>(() => ({
    dark, toggleTheme: () => setDark((d) => !d), user,
    login: (token, u) => { setToken(token); setUser(u); setAuthOpen(false); },
    logout: () => { setToken(null); setUser(null); },
    datasets, refreshDatasets, datasetId,
    setDatasetId: (id) => { setDatasetIdState(id); if (id) safeSet("cellusense.dataset", String(id)); },
    dataset: datasets.find((d) => d.id === datasetId) ?? null, authOpen, setAuthOpen,
  }), [dark, user, datasets, refreshDatasets, datasetId, authOpen]);

  return <AppCtx.Provider value={value}>{children}</AppCtx.Provider>;
}
