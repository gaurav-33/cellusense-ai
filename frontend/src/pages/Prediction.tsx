import { useCallback, useState } from "react";
import { api } from "../api";
import MapView from "../components/MapView";
import Plot from "../components/Plot";
import { Button, Card, DownloadButton, ErrorNotice, Field, Notice, NumberInput, PageHeader, QUALITY_COLOR, Select, Stat, Toggle, fmt } from "../components/ui";

const BANDS = [
  { value: "B5", label: "B5 · LTE 850 MHz (10 MHz)" }, { value: "B3", label: "B3 · LTE 1800 MHz (20 MHz)" },
  { value: "B40", label: "B40 · LTE 2300 MHz (20 MHz)" }, { value: "n28", label: "n28 · NR 700 MHz (20 MHz)" },
  { value: "n78", label: "n78 · NR 3500 MHz (100 MHz)" }, { value: "custom", label: "Custom frequency…" },
];
const ENV = ["rural", "suburban", "urban", "dense_urban"].map((v) => ({ value: v, label: v.replace("_", " ") }));

const defaults = {
  user_latitude: 28.62, user_longitude: 77.23, bs_latitude: 28.6, bs_longitude: 77.2, band: "B3", technology: "LTE", frequency_mhz: 1800,
  tx_power_dbm: 46, antenna_height_m: 40, antenna_gain_dbi: 17, environment_type: "urban", building_density: 0.5, indoor: false,
  terrain_category: "flat", obstruction_loss_db: 0, method: "auto",
};

export default function Prediction() {
  const [f, setF] = useState<typeof defaults>(defaults);
  const [res, setRes] = useState<any>(null);
  const [err, setErr] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const set = <K extends keyof typeof defaults>(k: K) => (v: (typeof defaults)[K]) => setF((p) => ({ ...p, [k]: v }));
  const moveUser = useCallback((lat: number, lon: number) => setF((p) => ({ ...p, user_latitude: +lat.toFixed(6), user_longitude: +lon.toFixed(6) })), []);
  const moveBs = useCallback((lat: number, lon: number) => setF((p) => ({ ...p, bs_latitude: +lat.toFixed(6), bs_longitude: +lon.toFixed(6) })), []);

  const run = async () => {
    setBusy(true); setErr(null);
    const { band, frequency_mhz, technology, ...rest } = f;
    const body: Record<string, unknown> = { ...rest };
    if (band === "custom") { body.frequency_mhz = frequency_mhz; body.technology = technology; } else body.band = band;
    try { setRes(await api("/api/predict/signal", { body })); } catch (e) { setErr(e); setRes(null); } finally { setBusy(false); }
  };

  const q = res?.quality as string | undefined;
  const items: any[] = res?.contributing_factors?.items ?? [];
  return (
    <div className="space-y-5">
      <PageHeader title="Signal prediction" subtitle="Predict RSRP for one user location. Drag the markers on the map or type coordinates. The model is chosen automatically and falls back to physics when the ML model cannot be trusted for the input." />
      <div className="grid gap-5 xl:grid-cols-[minmax(0,420px)_minmax(0,1fr)]">
        <Card title="Inputs">
          <div className="grid grid-cols-2 gap-3">
            <Field label="User latitude"><NumberInput value={f.user_latitude} onChange={set("user_latitude")} min={-90} max={90} /></Field>
            <Field label="User longitude"><NumberInput value={f.user_longitude} onChange={set("user_longitude")} min={-180} max={180} /></Field>
            <Field label="Base station latitude"><NumberInput value={f.bs_latitude} onChange={set("bs_latitude")} min={-90} max={90} /></Field>
            <Field label="Base station longitude"><NumberInput value={f.bs_longitude} onChange={set("bs_longitude")} min={-180} max={180} /></Field>
            <div className="col-span-2"><Field help="The slice of radio spectrum used. Low bands travel farther; higher bands carry more data over shorter range." label="Frequency band"><Select value={f.band} onChange={set("band")} options={BANDS} /></Field></div>
            {f.band === "custom" && <>
              <Field label="Frequency (MHz)" hint="150–7125"><NumberInput value={f.frequency_mhz} onChange={set("frequency_mhz")} min={150} max={7125} /></Field>
              <Field label="Technology"><Select value={f.technology} onChange={set("technology")} options={[{ value: "LTE", label: "4G LTE" }, { value: "NR", label: "5G NR" }]} /></Field>
            </>}
            <Field help="Total power the tower transmits. 46 dBm is about 40 W, typical for a macro cell." label="Transmit power (dBm)"><NumberInput value={f.tx_power_dbm} onChange={set("tx_power_dbm")} min={0} max={60} /></Field>
            <Field label="Antenna height (m)"><NumberInput value={f.antenna_height_m} onChange={set("antenna_height_m")} min={1} max={200} /></Field>
            <Field help="How much the tower antenna focuses power toward users, in dBi." label="Antenna gain (dBi)"><NumberInput value={f.antenna_gain_dbi} onChange={set("antenna_gain_dbi")} min={-5} max={30} /></Field>
            <Field label="Environment"><Select value={f.environment_type} onChange={set("environment_type")} options={ENV} /></Field>
            <Field help="0 is open land, 1 is very dense buildings. Denser areas lose more signal." label="Building density (0–1)"><NumberInput value={f.building_density} onChange={set("building_density")} step="0.05" min={0} max={1} /></Field>
            <Field label="Terrain"><Select value={f.terrain_category} onChange={set("terrain_category")} options={["flat", "rolling", "hilly"].map((v) => ({ value: v, label: v }))} /></Field>
            <Field help="Extra loss from something specific in the way, such as a large building. Leave 0 if unknown." label="Obstruction loss (dB)"><NumberInput value={f.obstruction_loss_db} onChange={set("obstruction_loss_db")} min={0} max={60} /></Field>
            <Field help="Auto uses the ML model when the inputs are inside what it was trained on, and physics otherwise." label="Method"><Select value={f.method} onChange={set("method")} options={[{ value: "auto", label: "Auto (ML if valid)" }, { value: "physics", label: "Physics model only" }, { value: "ml", label: "ML model only" }]} /></Field>
          </div>
          <div className="mt-3"><Toggle label="User is indoors (adds building penetration loss)" checked={f.indoor} onChange={set("indoor")} /></div>
          <div className="mt-4 flex items-center gap-3"><Button busy={busy} onClick={run}>Predict signal</Button></div>
          <div className="mt-3"><ErrorNotice error={err} /></div>
        </Card>

        <div className="space-y-5">
          <MapView height={300} user={{ lat: f.user_latitude, lon: f.user_longitude }} bs={{ lat: f.bs_latitude, lon: f.bs_longitude }}
            onUserMove={moveUser} onBsMove={moveBs} onMapClick={moveUser} />
          <p className="-mt-3 text-xs text-slate-500">Click the map to move the user (U); drag B to move the base station.</p>

          {res && (
            <>
              <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                <Stat label="Predicted RSRP" value={`${fmt(res.rsrp_dbm)} dBm`} color={q ? QUALITY_COLOR[q] : undefined}
                  hint={res.uncertainty?.calibrated ? `90% interval ${fmt(res.uncertainty.lower_dbm)} … ${fmt(res.uncertainty.upper_dbm)}` : "uncalibrated estimate"} />
                <Stat label="Signal quality" value={q} color={q ? QUALITY_COLOR[q] : undefined} hint={res.primary_method === "ml" ? "ML model" : "physics model"} />
                <Stat label="Path loss" value={`${fmt(res.path_loss_db)} dB`} hint={res.propagation_model} />
                <Stat label="Distance" value={`${fmt(res.distance_geodesic_wgs84_m, 0)} m`} hint="WGS84 geodesic" />
              </div>
              <Notice>{res.quality_interpretation} <span className="text-xs opacity-80">({res.quality_note})</span></Notice>
              <Notice kind="warn">{res.data_note}</Notice>
              {res.warnings?.map((w: string) => <Notice key={w} kind="warn">{w}</Notice>)}
              <div className="grid gap-5 lg:grid-cols-2">
                <Card title="Contributing factors (dB)">
                  <Plot height={Math.max(220, items.length * 34)} data={[{ type: "bar", orientation: "h", y: items.map((i) => i.factor ?? i.feature).reverse(), x: items.map((i) => i.contribution_db).reverse(),
                    marker: { color: items.map((i) => (i.contribution_db >= 0 ? "#16a34a" : "#dc2626")).reverse() }, hovertemplate: "%{x:.2f} dB<extra></extra>" }]} layout={{ margin: { l: 190, r: 10, t: 8, b: 36 }, xaxis: { title: { text: "dB" } } }} />
                  <p className="text-xs text-slate-500">{res.contributing_factors.method}</p>
                </Card>
                <Card title="Model details">
                  <dl className="space-y-1.5 text-sm">
                    <div className="flex justify-between"><dt className="text-slate-500">Propagation model</dt><dd className="font-mono">{res.propagation_model}</dd></div>
                    <div className="text-xs text-slate-500">{res.selection_reason}</div>
                    <div className="flex justify-between"><dt className="text-slate-500">Physics RSRP (median)</dt><dd className="font-mono">{fmt(res.physics.rsrp_dbm)} dBm</dd></div>
                    <div className="flex justify-between"><dt className="text-slate-500">ML RSRP</dt><dd className="font-mono">{res.ml ? `${fmt(res.ml.rsrp_dbm)} dBm` : "not used"}</dd></div>
                    {res.ml && <div className="text-xs text-slate-500">{res.ml.algorithm} ({res.ml.model_version}), trained on {Object.keys(res.ml.trained_on).join(", ")} data. Calibrated ±{fmt(res.uncertainty.half_width_db)} dB, empirical hold-out coverage {fmt(res.uncertainty.empirical_test_coverage * 100, 0)}%.</div>}
                    {res.ml_unavailable_reason && <div className="text-xs text-amber-700 dark:text-amber-300">ML not used: {res.ml_unavailable_reason}</div>}
                    {!res.uncertainty?.calibrated && <div className="text-xs text-slate-500">Shadow-fading σ ≈ {fmt(res.uncertainty.shadow_fading_sigma_db)} dB (model assumption, not calibrated against measurements).</div>}
                    <div className="flex justify-between"><dt className="text-slate-500">Resource blocks</dt><dd className="font-mono">{res.link_budget_components.n_resource_blocks}</dd></div>
                  </dl>
                  <div className="mt-3 flex gap-2">
                    <DownloadButton path={`/api/reports/predictions/${res.prediction_id}.csv`} filename={`prediction_${res.prediction_id}.csv`}>CSV</DownloadButton>
                    <DownloadButton path={`/api/reports/predictions/${res.prediction_id}.pdf`} filename={`prediction_${res.prediction_id}.pdf`}>PDF</DownloadButton>
                  </div>
                </Card>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
