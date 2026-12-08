import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api } from "./api";

export type Dataset = {
  id: number;
  name: string;
  provenance: "measured" | "simulated" | "imported_third_party";
  source: string;
  description: string | null;
  row_count: number;
  n_stations: number | null;
  is_simulated: boolean;
  created_at: string;
};

const safeGet = (k: string) => {
  try {
    return localStorage.getItem(k);
  } catch {
    return null;
  }
};
const safeSet = (k: string, v: string) => {
  try {
    localStorage.setItem(k, v);
  } catch {
    /* ignore */
  }
};

type Ctx = {
  datasets: Dataset[];
  refreshDatasets: () => Promise<void>;
  datasetId: number | null;
  setDatasetId: (id: number | null) => void;
  dataset: Dataset | null;
};

const AppCtx = createContext<Ctx>(null as unknown as Ctx);
export const useApp = () => useContext(AppCtx);

export function AppProvider({ children }: { children: ReactNode }) {
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [datasetId, setDatasetIdState] = useState<number | null>(() => {
    const v = safeGet("cellusense.dataset");
    return v ? Number(v) : null;
  });

  const refreshDatasets = useCallback(async () => {
    try {
      const r = await api<{ datasets: Dataset[] }>("/api/datasets");
      setDatasets(r.datasets);
      setDatasetIdState((cur) => (cur && r.datasets.some((d) => d.id === cur) ? cur : r.datasets[0]?.id ?? null));
    } catch {
      /* API offline */
    }
  }, []);

  useEffect(() => {
    refreshDatasets();
  }, [refreshDatasets]);

  const value = useMemo<Ctx>(
    () => ({
      datasets,
      refreshDatasets,
      datasetId,
      setDatasetId: (id) => {
        setDatasetIdState(id);
        if (id) safeSet("cellusense.dataset", String(id));
        else safeSet("cellusense.dataset", "");
      },
      dataset: datasets.find((d) => d.id === datasetId) ?? null,
    }),
    [datasets, refreshDatasets, datasetId],
  );

  return <AppCtx.Provider value={value}>{children}</AppCtx.Provider>;
}
