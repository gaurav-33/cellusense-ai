import { useEffect, useRef, useState, type ChangeEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { ApiError, download, errText } from "../api";
import { useApp } from "../context";

export const QUALITY_COLOR: Record<string, string> = {
  Excellent: "#16a34a", Good: "#65a30d", Fair: "#d97706", Poor: "#ea580c", "Very poor": "#dc2626",
};
export const fmt = (v: number | null | undefined, d = 1) => (v === null || v === undefined || Number.isNaN(v) ? "–" : v.toFixed(d));

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        <h1 className="flex items-center gap-2.5 text-xl font-bold tracking-tight text-slate-900 sm:text-2xl dark:text-white">
          <span className="h-6 w-1.5 shrink-0 rounded-full bg-gradient-to-b from-accent via-bloom to-aqua" />{title}
        </h1>
        {subtitle && <p className="mt-1 max-w-3xl text-sm text-slate-500 dark:text-slate-400">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

/** Small "?" bubble that explains a term on hover, keyboard focus or tap. */
export function InfoTip({ text, className = "" }: { text: ReactNode; className?: string }) {
  const [open, setOpen] = useState(false);
  return (
    <span className={`relative inline-flex ${className}`} onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)}>
      <button type="button" aria-label="What does this mean?" aria-expanded={open}
        onClick={(e) => { e.preventDefault(); e.stopPropagation(); setOpen((o) => !o); }} onBlur={() => setOpen(false)}
        className="relative flex h-5 w-5 items-center justify-center rounded-full bg-accent/15 text-[11px] font-bold before:absolute before:-inset-2 before:content-[''] sm:h-4 sm:w-4 sm:text-[10px] text-accent transition hover:bg-accent hover:text-white dark:text-accent-light">?</button>
      {open && (
        <span role="tooltip" className="absolute left-1/2 top-full z-[1000] mt-2 w-60 -translate-x-1/2 animate-pop rounded-lg border border-accent/30 bg-white p-2.5 text-left text-xs font-normal normal-case leading-relaxed tracking-normal text-slate-700 shadow-xl dark:bg-ink-800 dark:text-slate-200">{text}</span>
      )}
    </span>
  );
}

/** Fades/slides children in when they scroll into view. */
export function Reveal({ children, delay = 0, className = "" }: { children: ReactNode; delay?: number; className?: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") { setSeen(true); return; }
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) { setSeen(true); io.disconnect(); } }, { threshold: 0.12 });
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return <div ref={ref} style={{ transitionDelay: `${delay}ms` }} className={`reveal ${seen ? "in" : ""} ${className}`}>{children}</div>;
}

/** Animates the first number found in a string (e.g. "-95.2 dBm") from 0 to its value. */
function CountUp({ value }: { value: string }) {
  const m = value.match(/-?\d[\d,]*\.?\d*/);
  const [shown, setShown] = useState(value);
  useEffect(() => {
    if (!m || window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) { setShown(value); return; }
    const raw = m[0]; const target = Number(raw.replace(/,/g, ""));
    if (!Number.isFinite(target)) { setShown(value); return; }
    const dec = raw.includes(".") ? raw.split(".")[1].length : 0;
    const comma = raw.includes(",");
    const t0 = performance.now(); let id = 0;
    const tick = (t: number) => {
      const k = Math.min(1, (t - t0) / 800); const e = 1 - Math.pow(1 - k, 3);
      const v = target * e;
      const txt = comma ? Math.round(v).toLocaleString() : v.toFixed(dec);
      setShown(value.replace(raw, txt));
      if (k < 1) id = requestAnimationFrame(tick); else setShown(value);
    };
    id = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(id);
  }, [value]); // eslint-disable-line react-hooks/exhaustive-deps
  return <>{shown}</>;
}

export function Card({ title, children, className = "", right }: { title?: ReactNode; children: ReactNode; className?: string; right?: ReactNode }) {
  return (
    <section className={`animate-fade-up rounded-2xl border border-slate-200/80 bg-white/90 p-4 shadow-sm backdrop-blur transition-shadow hover:shadow-md sm:p-5 dark:border-ink-700 dark:bg-ink-900/80 ${className}`}>
      {(title || right) && (
        <div className="mb-3 flex items-center justify-between gap-2">
          {title && <h2 className="text-sm font-semibold text-slate-800 dark:text-slate-100">{title}</h2>}
          {right}
        </div>
      )}
      {children}
    </section>
  );
}

export function Stat({ label, value, hint, color, help }: { label: string; value: ReactNode; hint?: ReactNode; color?: string; help?: ReactNode }) {
  return (
    <div className="lift animate-fade-up rounded-2xl border border-slate-200/80 bg-white/90 p-4 shadow-sm backdrop-blur dark:border-ink-700 dark:bg-ink-900/80">
      <div className="flex items-center gap-1.5 text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">{label}{help && <InfoTip text={help} />}</div>
      <div className={`mt-1 font-mono font-semibold ${typeof value === "string" && value.length > 9 ? "text-base leading-8" : "whitespace-nowrap text-xl xl:text-2xl"} ${color ? "" : "text-slate-900 dark:text-white"}`} style={color ? { color } : undefined}>
        {typeof value === "string" ? <CountUp value={value} /> : value}
      </div>
      {hint && <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">{hint}</div>}
    </div>
  );
}

export function ProvenanceBadge({ provenance }: { provenance: string }) {
  const sim = provenance === "simulated";
  const cls = sim
    ? "bg-amber-100 text-amber-800 ring-amber-300 dark:bg-amber-500/15 dark:text-amber-300 dark:ring-amber-500/40"
    : provenance === "measured"
      ? "bg-emerald-100 text-emerald-800 ring-emerald-300 dark:bg-emerald-500/15 dark:text-emerald-300 dark:ring-emerald-500/40"
      : "bg-sky-100 text-sky-800 ring-sky-300 dark:bg-sky-500/15 dark:text-sky-300 dark:ring-sky-500/40";
  return <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide ring-1 ${cls}`}>{provenance.replace(/_/g, " ")}</span>;
}

export function Notice({ kind = "info", children }: { kind?: "info" | "warn" | "error"; children: ReactNode }) {
  const cls = kind === "error"
    ? "border-red-200 bg-red-50 text-red-800 dark:border-red-500/40 dark:bg-red-500/10 dark:text-red-300"
    : kind === "warn"
      ? "border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-200"
      : "border-violet-200 bg-violet-50 text-violet-900 dark:border-violet-400/30 dark:bg-violet-500/10 dark:text-violet-200";
  return <div role={kind === "error" ? "alert" : "note"} className={`animate-fade-in rounded-xl border px-3.5 py-2.5 text-sm ${cls}`}>{children}</div>;
}

export function ErrorNotice({ error }: { error: unknown }) {
  const { setAuthOpen } = useApp();
  if (!error) return null;
  const unauth = error instanceof ApiError && error.status === 401;
  return (
    <Notice kind="error">
      {errText(error)}
      {unauth && <button className="ml-2 font-semibold underline" onClick={() => setAuthOpen(true)}>Log in</button>}
    </Notice>
  );
}

export function Spinner({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex items-center gap-3 py-8 text-sm text-slate-500 dark:text-slate-400" role="status">
      <span className="flex h-5 items-end gap-[3px]" aria-hidden>
        {[0, 1, 2, 3].map((i) => <span key={i} className="h-full w-1 origin-bottom animate-bars rounded-full bg-accent" style={{ animationDelay: `${i * 0.12}s` }} />)}
      </span>{label}
    </div>
  );
}

/** Loading placeholder with a shimmer. */
export function Skeleton({ className = "h-24" }: { className?: string }) {
  return <div className={`skeleton rounded-2xl ${className}`} aria-hidden />;
}

export function Button({ variant = "primary", busy, children, className = "", ...rest }:
  { variant?: "primary" | "secondary" | "danger"; busy?: boolean } & React.ButtonHTMLAttributes<HTMLButtonElement>) {
  const v = variant === "primary" ? "btn-shine bg-gradient-to-r from-accent to-bloom text-white shadow-md shadow-accent/30 hover:shadow-lg hover:shadow-accent/40"
    : variant === "danger" ? "bg-red-600 text-white hover:bg-red-700"
      : "border border-slate-300 bg-white text-slate-700 hover:border-accent hover:text-accent dark:border-ink-700 dark:bg-ink-800 dark:text-slate-200 dark:hover:border-accent-light dark:hover:text-accent-light";
  return (
    <button {...rest} disabled={rest.disabled || busy}
      className={`inline-flex items-center justify-center gap-2 min-h-[44px] rounded-xl px-4 py-2.5 text-sm font-medium transition active:scale-[.97] sm:min-h-0 sm:px-3.5 sm:py-2 disabled:cursor-not-allowed disabled:opacity-50 ${v} ${className}`}>
      {busy && <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white/40 border-t-white" />}{children}
    </button>
  );
}

const inputCls = "w-full rounded-xl border border-slate-300 bg-white min-h-[44px] px-3 py-2 text-base text-slate-900 shadow-sm sm:min-h-0 sm:px-2.5 sm:text-sm transition focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/30 sm:py-1.5 dark:border-ink-700 dark:bg-ink-800 dark:text-slate-100";

export function Field({ label, hint, help, children }: { label: string; hint?: string; help?: ReactNode; children: ReactNode }) {
  return (
    <label className="block text-xs font-medium text-slate-600 dark:text-slate-400">
      <span className="flex items-center gap-1.5">{label}{help && <InfoTip text={help} />}</span>{children && <div className="mt-1">{children}</div>}
      {hint && <span className="mt-0.5 block text-[11px] font-normal text-slate-400">{hint}</span>}
    </label>
  );
}

export function NumberInput({ value, onChange, step = "any", min, max }:
  { value: number; onChange: (v: number) => void; step?: string; min?: number; max?: number }) {
  return (
    <input type="number" className={inputCls} value={Number.isNaN(value) ? "" : value} step={step} min={min} max={max}
      onChange={(e: ChangeEvent<HTMLInputElement>) => onChange(e.target.value === "" ? NaN : Number(e.target.value))} />
  );
}

export function Select<T extends string | number>({ value, onChange, options }:
  { value: T; onChange: (v: T) => void; options: { value: T; label: string }[] }) {
  return (
    <select className={inputCls} value={value} onChange={(e) => {
      const o = options.find((x) => String(x.value) === e.target.value); if (o) onChange(o.value);
    }}>
      {options.map((o) => <option key={String(o.value)} value={o.value}>{o.label}</option>)}
    </select>
  );
}

export function TextInput({ value, onChange, placeholder, type = "text" }:
  { value: string; onChange: (v: string) => void; placeholder?: string; type?: string }) {
  return <input type={type} className={inputCls} value={value} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} />;
}

export function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <label className="flex cursor-pointer items-center gap-2 text-sm text-slate-700 dark:text-slate-300">
      <input type="checkbox" className="h-5 w-5 rounded border-slate-300 text-accent focus:ring-accent sm:h-4 sm:w-4" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      {label}
    </label>
  );
}

export function DataTable({ columns, rows, empty = "No data" }: { columns: { key: string; label: string; align?: "right" }[]; rows: Record<string, ReactNode>[]; empty?: string }) {
  if (!rows.length) return <div className="py-6 text-center text-sm text-slate-400">{empty}</div>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead>
          <tr className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500 dark:border-ink-700 dark:text-slate-400">
            {columns.map((c) => <th key={c.key} className={`px-2 py-2 font-medium ${c.align === "right" ? "text-right" : ""}`}>{c.label}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} className="border-b border-slate-100 transition-colors last:border-0 hover:bg-accent/5 dark:border-ink-800">
              {columns.map((c) => <td key={c.key} className={`px-2 py-1.5 ${c.align === "right" ? "text-right font-mono" : ""}`}>{r[c.key]}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function DownloadButton({ path, filename, children }: { path: string; filename: string; children: ReactNode }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<unknown>(null);
  return (
    <span className="inline-flex flex-col">
      <Button variant="secondary" busy={busy} onClick={async () => { setBusy(true); setErr(null); try { await download(path, filename); } catch (e) { setErr(e); } finally { setBusy(false); } }}>{children}</Button>
      {err ? <span className="mt-1 text-xs text-red-600">{errText(err)}</span> : null}
    </span>
  );
}

export function NoDataset() {
  return (
    <div className="animate-fade-up rounded-2xl border border-dashed border-accent/40 bg-accent/5 p-8 text-center">
      <div className="mx-auto mb-3 flex h-12 w-12 animate-float items-center justify-center rounded-2xl gradient-bg text-white"><svg viewBox="0 0 24 24" className="h-6 w-6" fill="none" stroke="currentColor" strokeWidth="1.8"><path d="M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3zm0 0v6c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6" /></svg></div>
      <h3 className="font-semibold text-slate-900 dark:text-white">Pick or create a dataset first</h3>
      <p className="mx-auto mt-1 max-w-md text-sm text-slate-500 dark:text-slate-400">A dataset holds the towers and measurement points every page works with. Generate a simulated one in a click, or upload your own CSV.</p>
      <Link to="/datasets" className="btn-shine mt-4 inline-flex min-h-[44px] items-center rounded-xl bg-gradient-to-r from-accent to-bloom px-5 py-2 text-sm font-medium text-white shadow-md shadow-accent/30">Go to Datasets</Link>
    </div>
  );
}
