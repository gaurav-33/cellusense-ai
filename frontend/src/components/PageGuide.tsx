import { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { PAGE_GUIDES } from "../helpContent";

const key = (p: string) => `cellusense.guide.${p}`;
const safeGet = (k: string) => { try { return localStorage.getItem(k); } catch { return null; } };
const safeSet = (k: string, v: string) => { try { localStorage.setItem(k, v); } catch { /* ignore */ } };

/** Collapsible "What is this page?" panel. Open on first visit, remembers when closed. */
export default function PageGuide() {
  const { pathname } = useLocation();
  const g = PAGE_GUIDES[pathname];
  const [openMap, setOpenMap] = useState<Record<string, boolean>>({});
  if (!g || pathname === "/help") return null;
  const saved = safeGet(key(pathname));
  const open = openMap[pathname] ?? (saved ? saved === "open" : window.innerWidth >= 768); // collapsed by default on phones
  const toggle = () => { const n = !open; setOpenMap((m) => ({ ...m, [pathname]: n })); safeSet(key(pathname), n ? "open" : "closed"); };
  return (
    <div className="mb-5 overflow-hidden rounded-2xl border border-accent/25 bg-gradient-to-r from-accent/10 via-bloom/5 to-aqua/10 animate-fade-in">
      <button onClick={toggle} aria-expanded={open} className="flex w-full items-center gap-2 px-4 py-2.5 text-left text-sm font-medium text-accent-dark dark:text-accent-light">
        <span className="flex h-5 w-5 items-center justify-center rounded-full bg-accent text-[11px] font-bold text-white">i</span>
        What is this page?
        <svg viewBox="0 0 24 24" className={`ml-auto h-4 w-4 transition-transform ${open ? "rotate-180" : ""}`} fill="none" stroke="currentColor" strokeWidth="2"><path d="m6 9 6 6 6-6" /></svg>
      </button>
      {open && (
        <div className="animate-fade-in px-4 pb-4 text-sm text-slate-700 dark:text-slate-300">
          <p>{g.what}</p>
          <ol className="mt-2 grid gap-2 sm:grid-cols-3">
            {g.steps.map((s, i) => (
              <li key={i} className="flex gap-2 rounded-xl bg-white/70 p-2.5 text-xs dark:bg-ink-900/60"><span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-accent text-[11px] font-bold text-white">{i + 1}</span>{s}</li>
            ))}
          </ol>
          {g.tip && <p className="mt-2 text-xs text-slate-500 dark:text-slate-400"><b>Tip:</b> {g.tip} <Link to="/help" className="font-medium text-accent underline dark:text-accent-light">More help</Link></p>}
        </div>
      )}
    </div>
  );
}
