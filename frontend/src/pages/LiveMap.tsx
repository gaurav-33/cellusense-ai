import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api, errText } from "../api";
import MapView, { type NearbyStation } from "../components/MapView";
import { Card, QualityBadge, Spinner } from "../components/ui";
import { useApp } from "../context";

type AutoLocationResp = {
  user_location: {
    latitude: number;
    longitude: number;
    altitude_m: number | null;
    altitude_source: string;
    source: string;
    city: string | null;
    region: string | null;
    country: string | null;
  };
  base_station: NearbyStation & { note?: string };
  nearby_base_stations: NearbyStation[];
  environment: {
    environment_type: string;
    terrain_category: string;
    building_density: number;
    indoor: boolean;
  };
  prediction_payload: Record<string, unknown>;
};

type PredictResp = {
  prediction_id: number;
  primary_method: string;
  rsrp_dbm: number;
  quality: string;
  quality_interpretation: string;
  path_loss_db: number;
  propagation_model: string;
  distance_m: number;
  data_note: string;
};

type SearchResult = {
  name: string;
  latitude: number;
  longitude: number;
  type?: string | null;
  source: string;
};

const BANDS = ["", "B3", "B5", "B40", "n28", "n78"];

export default function LiveMap() {
  const { datasetId, refreshDatasets } = useApp();
  const [loc, setLoc] = useState<AutoLocationResp | null>(null);
  const [activeBs, setActiveBs] = useState<NearbyStation | null>(null);
  const [pred, setPred] = useState<PredictResp | null>(null);
  const [band, setBand] = useState("");
  const [indoor, setIndoor] = useState(false);
  const [loading, setLoading] = useState(true);
  const [demoBusy, setDemoBusy] = useState(false);
  const [err, setErr] = useState("");
  const [fitKey, setFitKey] = useState(0);
  const [searchQ, setSearchQ] = useState("");
  const [searching, setSearching] = useState(false);
  const [searchResults, setSearchResults] = useState<SearchResult[]>([]);

  const runPrediction = useCallback(
    async (resolved: AutoLocationResp, chosenBs: NearbyStation, isIndoor: boolean) => {
      const payload = {
        ...resolved.prediction_payload,
        user_latitude: resolved.user_location.latitude,
        user_longitude: resolved.user_location.longitude,
        user_altitude_m: resolved.user_location.altitude_m,
        bs_latitude: chosenBs.latitude,
        bs_longitude: chosenBs.longitude,
        base_station_elevation_m: chosenBs.altitude_m,
        technology: chosenBs.technology,
        band: chosenBs.band,
        frequency_mhz: chosenBs.frequency_mhz,
        tx_power_dbm: chosenBs.tx_power_dbm,
        antenna_height_m: chosenBs.antenna_height_m,
        antenna_gain_dbi: chosenBs.antenna_gain_dbi,
        indoor: isIndoor,
      };
      const res = await api<PredictResp>("/api/predict/signal", { body: payload });
      setPred(res);
    },
    [],
  );

  const resolveAndPredict = useCallback(
    async (lat?: number, lon?: number, fit = true, bandOverride = band, indoorOverride = indoor) => {
      setLoading(true);
      setErr("");
      try {
        const res = await api<AutoLocationResp>("/api/location/resolve", {
          body: {
            latitude: lat ?? null,
            longitude: lon ?? null,
            dataset_id: datasetId,
            band: bandOverride || null,
            indoor: indoorOverride,
          },
        });
        setLoc(res);
        setActiveBs(res.base_station);
        if (fit) setFitKey((k) => k + 1);
        await runPrediction(res, res.base_station, indoorOverride);
      } catch (e) {
        setErr(errText(e));
      } finally {
        setLoading(false);
      }
    },
    [datasetId, band, indoor, runPrediction],
  );

  const detectBrowserLocation = useCallback(() => {
    if (!navigator.geolocation) {
      resolveAndPredict(undefined, undefined, true);
      return;
    }
    setLoading(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        resolveAndPredict(pos.coords.latitude, pos.coords.longitude, true);
      },
      () => {
        resolveAndPredict(undefined, undefined, true);
      },
      { enableHighAccuracy: true, timeout: 4000, maximumAge: 60000 },
    );
  }, [resolveAndPredict]);

  useEffect(() => {
    detectBrowserLocation();
  }, [datasetId]);

  const handleSelectStation = async (station: NearbyStation) => {
    if (!loc) return;
    setActiveBs(station);
    setErr("");
    try {
      await runPrediction(loc, station, indoor);
    } catch (e) {
      setErr(errText(e));
    }
  };

  const handleQuickDemo = async () => {
    setDemoBusy(true);
    setErr("");
    try {
      const qs = new URLSearchParams();
      if (loc) {
        qs.set("latitude", String(loc.user_location.latitude));
        qs.set("longitude", String(loc.user_location.longitude));
      }
      await api(`/api/demo/quick-start?${qs.toString()}`, { method: "POST" });
      await refreshDatasets();
      await resolveAndPredict(loc?.user_location.latitude, loc?.user_location.longitude, true);
    } catch (e) {
      setErr(errText(e));
    } finally {
      setDemoBusy(false);
    }
  };

  const handleSearch = async (e: FormEvent) => {
    e.preventDefault();
    const q = searchQ.trim();
    if (!q) return;
    setSearching(true);
    setErr("");
    try {
      const res = await api<{ results: SearchResult[] }>(`/api/location/search?q=${encodeURIComponent(q)}&limit=5`);
      setSearchResults(res.results);
      if (res.results.length === 1) {
        setSearchResults([]);
        await resolveAndPredict(res.results[0].latitude, res.results[0].longitude, true);
      } else if (res.results.length === 0) {
        setErr(`No locations found for "${q}". Try a city name or "lat, lon".`);
      }
    } catch (ex) {
      setErr(errText(ex));
    } finally {
      setSearching(false);
    }
  };

  const pickSearchResult = async (item: SearchResult) => {
    setSearchResults([]);
    setSearchQ(item.name);
    await resolveAndPredict(item.latitude, item.longitude, true);
  };

  const stations = loc?.nearby_base_stations ?? [];

  return (
    <div className="space-y-5">
      {/* Top Action Strip */}
      <div className="butter-card flex flex-wrap items-center justify-between gap-3 rounded-2xl px-4 py-3 sm:px-5">
        <div>
          <h1 className="text-lg font-bold text-espresso-900 sm:text-xl">Live Signal & Nearby Base Stations</h1>
          <p className="text-xs text-espresso-500">
            Automatically detects your location &amp; altitude, finds nearby towers, and predicts cellular RSRP.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={band}
            onChange={(e) => {
              const b = e.target.value;
              setBand(b);
              resolveAndPredict(loc?.user_location.latitude, loc?.user_location.longitude, false, b, indoor);
            }}
            aria-label="Band filter"
            className="rounded-xl border border-butter-300 bg-butter-50 px-3 py-2 text-xs font-medium text-espresso-900 focus:border-amberwarm focus:outline-none"
          >
            <option value="">Auto Band</option>
            {BANDS.filter(Boolean).map((b) => (
              <option key={b} value={b}>
                {b}
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => {
              const next = !indoor;
              setIndoor(next);
              if (loc && activeBs) runPrediction(loc, activeBs, next).catch((e) => setErr(errText(e)));
            }}
            className={`rounded-xl border px-3 py-2 text-xs font-medium transition ${
              indoor
                ? "border-amberwarm bg-amberwarm/15 text-amberwarm-dark"
                : "border-butter-300 bg-butter-50 text-espresso-700 hover:bg-butter-200/60"
            }`}
          >
            {indoor ? "Indoor" : "Outdoor"}
          </button>

          <button
            type="button"
            onClick={detectBrowserLocation}
            disabled={loading}
            className="rounded-xl bg-amberwarm px-3.5 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-amberwarm-dark disabled:opacity-60"
          >
            {loading ? "Locating..." : "Use My Location"}
          </button>

          {stations.length === 0 && (
            <button
              type="button"
              onClick={handleQuickDemo}
              disabled={demoBusy}
              className="rounded-xl border border-amberwarm/40 bg-amber-50 px-3.5 py-2 text-xs font-semibold text-amberwarm-dark transition hover:bg-amber-100 disabled:opacity-60"
            >
              {demoBusy ? "Setting up demo..." : "Load Demo Towers & ML"}
            </button>
          )}
        </div>
      </div>

      {/* Location Search Bar */}
      <div className="relative">
        <form onSubmit={handleSearch} className="butter-card flex flex-wrap items-center gap-2 rounded-2xl p-2.5 sm:flex-nowrap">
          <input
            type="text"
            value={searchQ}
            onChange={(e) => setSearchQ(e.target.value)}
            placeholder="Search any city, address, landmark, or lat, lon (e.g. 28.6139, 77.2090)..."
            aria-label="Search location"
            className="min-w-0 flex-1 rounded-xl border border-butter-300 bg-butter-50 px-3.5 py-2 text-xs text-espresso-900 placeholder:text-espresso-500 focus:border-amberwarm focus:outline-none"
          />
          <button
            type="submit"
            disabled={searching || !searchQ.trim()}
            className="rounded-xl bg-espresso-900 px-4 py-2 text-xs font-semibold text-white transition hover:bg-espresso-700 disabled:opacity-50"
          >
            {searching ? "Searching..." : "Search Location"}
          </button>
        </form>
        {searchResults.length > 0 && (
          <div className="butter-card absolute left-0 right-0 z-[650] mt-1.5 divide-y divide-butter-200 overflow-hidden rounded-2xl shadow-lg">
            {searchResults.map((r, idx) => (
              <button
                key={`${r.latitude}-${r.longitude}-${idx}`}
                type="button"
                onClick={() => pickSearchResult(r)}
                className="flex w-full items-center justify-between px-4 py-2.5 text-left text-xs transition hover:bg-butter-100"
              >
                <span className="truncate font-medium text-espresso-900">{r.name}</span>
                <span className="ml-3 shrink-0 font-mono text-[11px] text-espresso-500">
                  {r.latitude.toFixed(4)}, {r.longitude.toFixed(4)}
                </span>
              </button>
            ))}
          </div>
        )}
      </div>

      {err && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{err}</div>
      )}

      {/* Main Responsive Grid: Map + Prediction & Nearby Towers */}
      <div className="grid gap-5 lg:grid-cols-12">
        <div className="space-y-3 lg:col-span-7 xl:col-span-8">
          <Card
            title="Interactive Coverage & Tower Map"
            subtitle="Click anywhere on the map or drag the amber marker to test another location. Click any tower to connect."
            right={loading ? <Spinner text="Updating..." /> : null}
          >
            <MapView
              user={loc ? { lat: loc.user_location.latitude, lon: loc.user_location.longitude } : null}
              activeBs={activeBs}
              stations={stations}
              onSelectStation={handleSelectStation}
              onUserMove={(lat, lon) => resolveAndPredict(lat, lon, false)}
              fitKey={fitKey}
            />
            <div className="mt-3 flex flex-wrap items-center gap-4 text-xs text-espresso-500">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-3 w-3 rounded-full bg-amberwarm" /> Your Location
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-3 w-3 rounded bg-signal-excellent" /> Selected Base Station
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-3 w-3 rounded bg-espresso-900" /> Nearby 4G / 5G Towers
              </span>
            </div>
          </Card>
        </div>

        <div className="space-y-5 lg:col-span-5 xl:col-span-4">
          {/* Prediction Result Card */}
          <Card title="Signal Prediction" subtitle={pred ? `Method: ${pred.primary_method.toUpperCase()} · ${pred.propagation_model}` : "Resolving parameters..."}>
            {pred ? (
              <div className="space-y-4">
                <div className="flex items-baseline justify-between rounded-xl border border-butter-300 bg-butter-50 px-4 py-3">
                  <div>
                    <div className="text-xs font-medium uppercase tracking-wide text-espresso-500">Predicted RSRP</div>
                    <div className="font-mono text-3xl font-bold text-espresso-900">
                      {pred.rsrp_dbm.toFixed(1)} <span className="text-base font-normal text-espresso-500">dBm</span>
                    </div>
                  </div>
                  <QualityBadge q={pred.quality} />
                </div>

                <p className="text-xs leading-relaxed text-espresso-700">{pred.quality_interpretation}</p>

                <div className="grid grid-cols-2 gap-2 text-xs">
                  <div className="rounded-xl bg-butter-100/80 p-2.5">
                    <div className="text-espresso-500">Distance</div>
                    <div className="font-mono font-semibold text-espresso-900">{Math.round(pred.distance_m)} m</div>
                  </div>
                  <div className="rounded-xl bg-butter-100/80 p-2.5">
                    <div className="text-espresso-500">Path Loss</div>
                    <div className="font-mono font-semibold text-espresso-900">{pred.path_loss_db.toFixed(1)} dB</div>
                  </div>
                </div>
              </div>
            ) : (
              <Spinner text="Calculating signal..." />
            )}
          </Card>

          {/* Auto Location & Altitude Card */}
          {loc && (
            <Card title="Auto-Resolved Location" subtitle={`Source: ${loc.user_location.source.replace(/_/g, " ")}`}>
              <div className="grid grid-cols-3 gap-2 text-xs">
                <div className="rounded-xl bg-butter-100/80 p-2.5">
                  <div className="text-espresso-500">Latitude</div>
                  <div className="font-mono font-semibold text-espresso-900">{loc.user_location.latitude.toFixed(4)}°</div>
                </div>
                <div className="rounded-xl bg-butter-100/80 p-2.5">
                  <div className="text-espresso-500">Longitude</div>
                  <div className="font-mono font-semibold text-espresso-900">{loc.user_location.longitude.toFixed(4)}°</div>
                </div>
                <div className="rounded-xl bg-butter-100/80 p-2.5">
                  <div className="text-espresso-500">Altitude</div>
                  <div className="font-mono font-semibold text-espresso-900">
                    {loc.user_location.altitude_m != null ? `${loc.user_location.altitude_m.toFixed(0)} m` : "—"}
                  </div>
                </div>
              </div>
              {(loc.user_location.city || loc.environment) && (
                <div className="mt-2.5 flex flex-wrap gap-2 text-[11px] text-espresso-500">
                  {loc.user_location.city && <span>Area: {loc.user_location.city}</span>}
                  <span>Terrain: {loc.environment.terrain_category}</span>
                  <span>Env: {loc.environment.environment_type}</span>
                </div>
              )}
            </Card>
          )}

          {/* Nearby Base Stations Card */}
          <Card
            title="Nearby Base Stations"
            subtitle={
              stations.length > 0
                ? `${stations.length} closest towers from dataset`
                : "No dataset towers loaded yet — showing estimated site"
            }
          >
            <div className="space-y-2">
              {(stations.length > 0 ? stations : activeBs ? [activeBs] : []).map((s) => {
                const isSelected =
                  activeBs &&
                  s.station_id === activeBs.station_id &&
                  Math.abs(s.latitude - activeBs.latitude) < 1e-6;
                return (
                  <button
                    key={`${s.station_id}-${s.latitude}-${s.longitude}`}
                    type="button"
                    onClick={() => handleSelectStation(s)}
                    className={`flex w-full items-center justify-between rounded-xl border px-3 py-2.5 text-left text-xs transition ${
                      isSelected
                        ? "border-signal-excellent/50 bg-emerald-50/70"
                        : "border-butter-300 bg-butter-50 hover:bg-butter-100"
                    }`}
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 font-semibold text-espresso-900">
                        <span className="truncate">{s.station_id}</span>
                        <span className="rounded bg-butter-200 px-1.5 py-0.5 text-[10px] font-medium text-espresso-700">
                          {s.technology} {s.band ?? `${s.frequency_mhz} MHz`}
                        </span>
                      </div>
                      <div className="mt-0.5 text-[11px] text-espresso-500">
                        Tx {s.tx_power_dbm} dBm · Height {s.antenna_height_m} m
                        {s.altitude_m != null ? ` · Alt ${s.altitude_m} m` : ""}
                      </div>
                    </div>
                    <div className="ml-2 shrink-0 text-right font-mono font-semibold text-espresso-900">
                      {Math.round(s.distance_m)} m
                    </div>
                  </button>
                );
              })}
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}
