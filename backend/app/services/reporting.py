"""CSV and PDF report builders (reportlab + matplotlib)."""
from __future__ import annotations

import csv
import io
from datetime import datetime, timezone

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # noqa: E402
from reportlab.lib.units import cm  # noqa: E402
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle  # noqa: E402

FOOTER = ("CelluSense AI report. Values are model-generated estimates; simulated data is never real network measurement.")


def _flat(prefix: str, obj, out: dict):
    if isinstance(obj, dict):
        for k, v in obj.items():
            _flat(f"{prefix}{k}.", v, out)
    elif isinstance(obj, (list, tuple)):
        out[prefix[:-1]] = "; ".join(str(x) for x in obj) if all(not isinstance(x, (dict, list)) for x in obj) else str(obj)
    else:
        out[prefix[:-1]] = obj


def prediction_csv(record) -> bytes:
    flat: dict = {}
    _flat("input.", record.request, flat)
    res = dict(record.result)
    res.pop("ml", None)
    for k in ("contributing_factors", "link_budget_components", "physics", "radio", "uncertainty"):
        _flat(f"{k}.", res.pop(k, {}) or {}, flat)
    _flat("result.", res, flat)
    flat = {"prediction_id": record.id, "created_at": record.created_at.isoformat(), **flat}
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["field", "value"])
    for k, v in flat.items():
        w.writerow([k, v])
    return buf.getvalue().encode()


def coverage_csv(analysis) -> bytes:
    g = analysis.grid or {}
    thr = analysis.weak_threshold_dbm
    stations = analysis.parameters.get("stations", [])
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["latitude", "longitude", "rsrp_dbm", "class", "serving_station", "method", "provenance_note"])
    note = "model-generated estimate; not a measurement"
    for lat, lon, r, s in zip(g.get("lat", []), g.get("lon", []), g.get("rsrp_dbm", []), g.get("serving_index", [])):
        cls = "outside_model_validity" if r is None else "strong" if r >= -90 else "weak" if r < thr else "moderate"
        w.writerow([lat, lon, "" if r is None else r, cls, stations[s]["station_id"] if 0 <= s < len(stations) else "",
                    analysis.method, note])
    return buf.getvalue().encode()


def coverage_html(analysis) -> bytes:
    """Rebuild a CoverageResult from the stored grid and render it with Folium."""
    from types import SimpleNamespace
    from app.geo.coverage import CoverageResult
    from app.geo.mapping import coverage_folium_html

    g = analysis.grid or {}
    rsrp = np.array([np.nan if v is None else v for v in g.get("rsrp_dbm", [])], dtype=float)
    stations = [SimpleNamespace(**{k: st[k] for k in ("station_id", "technology", "frequency_mhz", "tx_power_dbm",
                                                      "antenna_height_m")}, lat=st["latitude"], lon=st["longitude"])
                for st in analysis.parameters.get("stations", [])]
    res = CoverageResult(lat=np.array(g["lat"]), lon=np.array(g["lon"]), rsrp_dbm=rsrp,
                         serving_index=np.array(g.get("serving_index", [])), per_station_rsrp=np.empty((0, len(rsrp))),
                         shape=tuple(g["shape"]), cell_deg=tuple(g["cell_deg"]), stations=stations,
                         method=analysis.method, weak_threshold_dbm=analysis.weak_threshold_dbm)
    return coverage_folium_html(res, f"CelluSense coverage analysis #{analysis.id}").encode()


def _styles():
    ss = getSampleStyleSheet()
    return {"title": ParagraphStyle("t", parent=ss["Title"], fontSize=18, spaceAfter=6),
            "h": ParagraphStyle("h", parent=ss["Heading2"], fontSize=12, spaceBefore=10, spaceAfter=4),
            "p": ParagraphStyle("p", parent=ss["BodyText"], fontSize=9, leading=12),
            "small": ParagraphStyle("s", parent=ss["BodyText"], fontSize=7.5, leading=10, textColor=colors.grey)}


def _table(rows, col_widths=None, header=True):
    t = Table(rows, colWidths=col_widths, hAlign="LEFT")
    style = [("FONTSIZE", (0, 0), (-1, -1), 8), ("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey),
             ("VALIGN", (0, 0), (-1, -1), "TOP")]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f3a5f")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white)]
    t.setStyle(TableStyle(style))
    return t


def _img(fig, width_cm=16):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=130, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    img = Image(buf)
    ratio = img.imageHeight / img.imageWidth
    img.drawWidth, img.drawHeight = width_cm * cm, width_cm * cm * ratio
    return img


def _build(title: str, subtitle: str, flow: list) -> bytes:
    st = _styles()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=1.6 * cm,
                            bottomMargin=1.6 * cm, title=title, author="CelluSense AI")
    head = [Paragraph(title, st["title"]), Paragraph(subtitle, st["p"]), Spacer(1, 6)]
    foot = [Spacer(1, 10), Paragraph(FOOTER, st["small"])]
    doc.build(head + flow + foot)
    return buf.getvalue()


def _fmt(v, nd=2):
    return "-" if v is None else f"{v:.{nd}f}" if isinstance(v, float) else str(v)


def prediction_pdf(record) -> bytes:
    st, r, q = _styles(), record.result, record.request
    rows = [["Parameter", "Value"]] + [[k, str(v)] for k, v in q.items()]
    out = [["Result", "Value"], ["Predicted RSRP (dBm)", _fmt(r["rsrp_dbm"])], ["Signal quality", r["quality"]],
           ["Primary method", r["primary_method"]], ["Propagation model", r["propagation_model"]],
           ["Path loss (dB)", _fmt(r["path_loss_db"])], ["Distance (m)", _fmt(r["distance_m"], 1)]]
    u = r.get("uncertainty") or {}
    if u.get("calibrated"):
        out.append(["90% interval (dBm)", f"{_fmt(u['lower_dbm'])} to {_fmt(u['upper_dbm'])}"])
    flow = [Paragraph("Inputs", st["h"]), _table(rows, [6 * cm, 11 * cm]), Paragraph("Result", st["h"]),
            _table(out, [6 * cm, 11 * cm]), Paragraph("Contributing factors", st["h"]),
            Paragraph(r["contributing_factors"]["method"], st["p"]),
            _table([["Factor", "Contribution (dB)"]] + [[i.get("factor") or i.get("feature"), _fmt(i["contribution_db"])]
                                                        for i in r["contributing_factors"]["items"]], [10 * cm, 5 * cm]),
            Spacer(1, 6), Paragraph(r["data_note"], st["p"]), Paragraph(r["quality_note"], st["small"])]
    for w in r.get("warnings", []):
        flow.append(Paragraph(f"Warning: {w}", st["small"]))
    return _build("Signal prediction report", f"Prediction #{record.id} - {record.created_at:%Y-%m-%d %H:%M} UTC", flow)


def coverage_pdf(analysis) -> bytes:
    st, s, g = _styles(), analysis.summary, analysis.grid or {}
    flow = []
    if g.get("lat"):
        lat, lon = np.array(g["lat"]), np.array(g["lon"])
        r = np.array([np.nan if v is None else v for v in g["rsrp_dbm"]], dtype=float)
        fig, ax = plt.subplots(figsize=(7, 5.2))
        sc = ax.scatter(lon, lat, c=r, s=max(4, 2500 / max(len(lat), 1) * 3), cmap="RdYlGn", vmin=-120, vmax=-70, marker="s")
        for stn in analysis.parameters.get("stations", []):
            ax.plot(stn["longitude"], stn["latitude"], "k^", ms=6)
        fig.colorbar(sc, ax=ax, label="Best-server RSRP (dBm)")
        ax.set_xlabel("Longitude"); ax.set_ylabel("Latitude"); ax.set_title("Predicted coverage (model estimate)")
        ax.set_aspect(1 / max(np.cos(np.radians(lat.mean())), 0.1))
        flow.append(_img(fig, 15))
    rows = [["Metric", "Value"], ["Method", s.get("method")], ["Grid cells evaluated", s.get("n_evaluated_cells")],
            ["Cells outside model validity", s.get("n_cells_outside_model_validity")],
            ["Mean RSRP (dBm)", _fmt(s.get("mean_rsrp_dbm"))], ["Strong (%)", _fmt(s.get("pct_strong"), 1)],
            ["Moderate (%)", _fmt(s.get("pct_moderate"), 1)], ["Weak (%)", _fmt(s.get("pct_weak"), 1)],
            ["Weak area (km2)", _fmt(s.get("weak_area_km2"))], ["Weak threshold", s.get("weak_definition")],
            ["Strong threshold", s.get("strong_definition")]]
    flow += [Paragraph("Summary", st["h"]), _table(rows, [7 * cm, 9 * cm])]
    sc = analysis.summary.get("station_comparison") or []
    if sc:
        flow += [Paragraph("Base stations", st["h"]),
                 _table([["Station", "Tech", "MHz", "Cells served", "Standalone %", "Exclusive %"]] +
                        [[x["station_id"], x["technology"], f"{x['frequency_mhz']:g}", x["cells_served"],
                          _fmt(x["standalone_coverage_pct"], 1), _fmt(x["exclusive_coverage_pct"], 1)] for x in sc[:25]])]
    gaps = analysis.summary.get("coverage_gaps") or []
    if gaps:
        flow += [Paragraph("Largest weak-coverage clusters", st["h"]),
                 _table([["Latitude", "Longitude", "Area km2", "Mean RSRP", "Nearest tower m"]] +
                        [[_fmt(x["centroid_lat"], 5), _fmt(x["centroid_lon"], 5), _fmt(x["area_km2"]),
                          _fmt(x["mean_rsrp_dbm"], 1), _fmt(x["nearest_station_m"], 0)] for x in gaps[:10]])]
    flow.append(Paragraph("Assumptions", st["h"]))
    for a in analysis.summary.get("assumptions", []):
        flow.append(Paragraph("- " + a, st["p"]))
    return _build("Coverage analysis report", f"Analysis #{analysis.id} - {analysis.created_at:%Y-%m-%d %H:%M} UTC", flow)


def model_pdf(report: dict) -> bytes:
    st = _styles()
    rows = [["Model", "CV MAE", "CV RMSE", "CV R2", "Test MAE", "Test RMSE", "Test R2"]]
    for k, m in report["models"].items():
        rows.append([m["label"] + (" *" if k == report["selected_model"] else ""), _fmt(m["cv"]["mae"]), _fmt(m["cv"]["rmse"]),
                     _fmt(m["cv"]["r2"], 3), _fmt(m["test"]["mae"]), _fmt(m["test"]["rmse"]), _fmt(m["test"]["r2"], 3)])
    flow = [Paragraph(report["interpretation"], st["p"]), Paragraph("Model comparison (dB)", st["h"]), _table(rows),
            Paragraph(f"* selected by {report['selection_criterion']}. Validation: {report['validation_scheme']}.", st["small"])]
    if report.get("physics_baseline"):
        b = report["physics_baseline"]
        flow.append(Paragraph(f"Physics baseline on the same hold-out rows: MAE {b['mae']:.2f}, RMSE {b['rmse']:.2f}, "
                              f"R2 {b['r2']:.3f} dB.", st["p"]))
    ed = report["error_distribution"]
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4))
    axes[0].bar(0.5 * (np.array(ed["edges"][:-1]) + np.array(ed["edges"][1:])), ed["counts"],
                width=(ed["edges"][1] - ed["edges"][0]) * 0.9, color="#1f3a5f")
    axes[0].set_title("Prediction error (actual - predicted, dB)"); axes[0].set_xlabel("dB")
    a = report["actual_vs_predicted"]
    axes[1].scatter([x["actual"] for x in a], [x["predicted"] for x in a], s=6, alpha=0.5)
    lo, hi = min(x["actual"] for x in a), max(x["actual"] for x in a)
    axes[1].plot([lo, hi], [lo, hi], "r--", lw=1); axes[1].set_title("Actual vs predicted RSRP (dBm)")
    flow.append(_img(fig, 17))
    imp = report["feature_importance"][:10]
    fig, ax = plt.subplots(figsize=(7, 3.2))
    ax.barh([i["feature"] for i in imp][::-1], [i["importance_rmse_increase_db"] for i in imp][::-1], color="#2a9d8f")
    ax.set_title("Permutation importance (RMSE increase, dB)")
    flow += [Paragraph("Explainability", st["h"]), _img(fig, 14)]
    u = report["uncertainty"]
    flow.append(Paragraph(f"Calibrated {int(u['nominal_coverage'] * 100)}% interval: +/-{u['half_width_db']:.1f} dB "
                          f"(empirical hold-out coverage {u['empirical_test_coverage'] * 100:.1f}%).", st["p"]))
    return _build("Model evaluation report", f"Version {report['version']} - trained {report['created_at'][:19]} UTC", flow)
