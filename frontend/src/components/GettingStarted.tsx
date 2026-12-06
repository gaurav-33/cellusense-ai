import { useState } from "react";
import { Link } from "react-router-dom";

type Step = { done: boolean; title: string; text: string; to: string; cta: string };

/** Setup checklist on the dashboard. Hides itself once everything is done or dismissed. */
export default function GettingStarted({ steps }: { steps: Step[] }) {
  const [hidden, setHidden] = useState(() => { try { return localStorage.getItem("cellusense.gs") === "hide"; } catch { return false; } });
  const done = steps.filter((s) => s.done).length;
  if (hidden || done === steps.length) return null;
  const next = steps.findIndex((s) => !s.done);
  return (
    <section className="animate-fade-up rounded-2xl border border-accent/30 bg-white/90 p-4 shadow-sm dark:bg-ink-900/80 sm:p-5">
      <div className="mb-3 flex flex-wrap items-center gap-3">
        <h2 className="text-base font-semibold text-slate-900 dark:text-white">Get started in 4 steps</h2>
        <span className="rounded-full bg-accent/10 px-2 py-0.5 text-xs font-medium text-accent dark:text-accent-light">{done} of {steps.length} done</span>
        <button className="ml-auto text-xs text-slate-500 underline" onClick={() => { setHidden(true); try { localStorage.setItem("cellusense.gs", "hide"); } catch { /* ignore */ } }}>Hide</button>
      </div>
      <div className="mb-4 h-1.5 overflow-hidden rounded-full bg-slate-200 dark:bg-ink-700"><div className="h-full rounded-full bg-gradient-to-r from-accent via-bloom to-aqua transition-all duration-700" style={{ width: `${(100 * done) / steps.length}%` }} /></div>
      <ol className="stagger grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {steps.map((s, i) => (
          <li key={s.title} className={`rounded-xl border p-3 text-sm transition ${s.done ? "border-emerald-300/60 bg-emerald-50/70 dark:border-emerald-500/30 dark:bg-emerald-500/10" : i === next ? "border-accent bg-accent/5 ring-2 ring-accent/20" : "border-slate-200 dark:border-ink-700"}`}>
            <div className="flex items-center gap-2 font-medium text-slate-900 dark:text-white">
              <span className={`flex h-5 w-5 items-center justify-center rounded-full text-[11px] font-bold ${s.done ? "bg-emerald-500 text-white" : "bg-accent text-white"}`}>{s.done ? "✓" : i + 1}</span>{s.title}
            </div>
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{s.text}</p>
            {!s.done && <Link to={s.to} className="mt-2 inline-block text-xs font-semibold text-accent underline dark:text-accent-light">{s.cta} →</Link>}
          </li>
        ))}
      </ol>
    </section>
  );
}
