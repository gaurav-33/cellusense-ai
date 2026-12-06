import { useEffect, useRef } from "react";
import Plotly from "plotly.js-basic-dist-min";
import { useApp } from "../context";

type Props = { data: unknown[]; layout?: Record<string, unknown>; height?: number; className?: string };

/** Minimal Plotly wrapper that follows the light/dark theme and resizes with its container. */
export default function Plot({ data, layout = {}, height = 300, className = "" }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const { dark } = useApp();

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const fg = dark ? "#cbd5e1" : "#334155";
    const grid = dark ? "#1d3250" : "#e2e8f0";
    const axis = { gridcolor: grid, zerolinecolor: grid, linecolor: grid, tickfont: { size: 11 }, automargin: true };
    const l = {
      paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)", font: { family: "Inter, sans-serif", color: fg, size: 12 },
      margin: { l: 50, r: 16, t: 28, b: 44 }, height, legend: { orientation: "h", y: -0.25 },
      colorway: ["#8b5cf6", "#06b6d4", "#f59e0b", "#ef4444", "#22c55e", "#d946ef"], ...layout,
      xaxis: { ...axis, ...((layout.xaxis as object) ?? {}) }, yaxis: { ...axis, ...((layout.yaxis as object) ?? {}) },
    };
    Plotly.react(el, data, l, { displaylogo: false, responsive: true, displayModeBar: false });
  }, [data, layout, height, dark]);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(() => Plotly.Plots.resize(el));
    ro.observe(el);
    return () => { ro.disconnect(); Plotly.purge(el); };
  }, []);

  return <div ref={ref} className={`w-full ${className}`} style={{ minHeight: height }} />;
}
