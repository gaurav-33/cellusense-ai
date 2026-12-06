"""Folium export of coverage results (stand-alone interactive HTML for reports and sharing)."""
from __future__ import annotations

import numpy as np

from .coverage import CoverageResult, weak_area_geojson


def coverage_folium_html(result: CoverageResult, title: str = "CelluSense coverage") -> str:
    import folium
    from folium.plugins import HeatMap

    centre = [float(np.mean(result.lat)), float(np.mean(result.lon))]
    fmap = folium.Map(location=centre, zoom_start=12, tiles="OpenStreetMap", control_scale=True)
    valid = result.valid
    weights = np.clip((result.rsrp_dbm[valid] + 140.0) / 96.0, 0.0, 1.0)  # -140 dBm -> 0, -44 dBm -> 1
    HeatMap([[float(a), float(b), float(w)] for a, b, w in zip(result.lat[valid], result.lon[valid], weights)],
            name="Predicted RSRP (brighter = stronger)", radius=12, blur=14, min_opacity=0.3).add_to(fmap)
    weak = weak_area_geojson(result)
    if weak["geometry"]:
        folium.GeoJson({"type": "Feature", "geometry": weak["geometry"], "properties": {}},
                       name=f"Weak coverage (< {result.weak_threshold_dbm:g} dBm)",
                       style_function=lambda _: {"color": "#d62828", "weight": 1, "fillOpacity": 0.25}).add_to(fmap)
    for st in result.stations:
        folium.Marker([st.lat, st.lon], tooltip=f"{st.station_id}",
                      popup=f"{st.station_id}<br>{st.technology} {st.frequency_mhz:g} MHz<br>"
                            f"{st.tx_power_dbm:g} dBm, {st.antenna_height_m:g} m").add_to(fmap)
    folium.LayerControl().add_to(fmap)
    html = fmap.get_root().render()
    return html.replace("<head>", f"<head><title>{title}</title>", 1)
