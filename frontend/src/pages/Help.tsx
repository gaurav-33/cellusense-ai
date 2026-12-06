import { useState } from "react";
import { Link } from "react-router-dom";
import { SignalHero } from "../components/Brand";
import { Reveal } from "../components/ui";
import { FAQ, GLOSSARY } from "../helpContent";

const BENEFITS = [
  { t: "See your signal", d: "Turn towers and settings into a clear map of strong and weak coverage in seconds.", c: "from-violet-500 to-fuchsia-500", i: "M9 20l-6-2V4l6 2m0 14l6-2m-6 2V6m6 12l6 2V6l-6-2m0 14V4" },
  { t: "Predict before you build", d: "Test a different band, antenna height or power and see the effect without touching a real network.", c: "from-fuchsia-500 to-rose-500", i: "M5 12.55a11 11 0 0 1 14 0M8.5 16a6 6 0 0 1 7 0M12 20h.01" },
  { t: "Trust the numbers", d: "Physics models are only used inside their valid ranges, and AI models are tested on areas they never saw.", c: "from-cyan-500 to-blue-500", i: "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6l8-3zM9 12l2 2 4-4" },
  { t: "Honest by design", d: "Every dataset says if it is measured or simulated. Nothing is presented as real unless it is.", c: "from-emerald-500 to-cyan-500", i: "M4 20V10m6 10V4m6 16v-7m6 7H2" },
];

const FLOW = [
  { t: "Data", d: "Simulated towers and points, or your own CSV." },
  { t: "Check", d: "Ranges, duplicates and missing values are validated." },
  { t: "Physics", d: "Radio formulas estimate signal loss over distance." },
  { t: "AI", d: "Four models learn from data and are compared fairly." },
  { t: "Maps & plans", d: "Coverage, gaps, what-ifs and reports." },
];

const PAGES = [
  { to: "/", t: "Dashboard", d: "Summary of data, signal and model quality." },
  { to: "/predict", t: "Signal Prediction", d: "Estimate signal at one location." },
  { to: "/map", t: "Coverage Map", d: "See strong and weak areas." },
  { to: "/analytics", t: "Model Analytics", d: "How accurate are the models?" },
  { to: "/planning", t: "Network Planning", d: "Find gaps and test changes." },
  { to: "/datasets", t: "Datasets", d: "Create, upload and train." },
  { to: "/reports", t: "Reports", d: "Download CSV, PDF and maps." },
];

function Section({ id, title, sub, children }: { id: string; title: string; sub?: string; children: React.ReactNode }) {
  return (
    <section id={id} className="scroll-mt-24">
      <Reveal><h2 className="text-xl font-bold tracking-tight text-slate-900 dark:text-white sm:text-2xl">{title}</h2>{sub && <p className="mt-1 max-w-2xl text-sm text-slate-500 dark:text-slate-400">{sub}</p>}</Reveal>
      <div className="mt-5">{children}</div>
    </section>
  );
}

export default function Help() {
  const [open, setOpen] = useState<number | null>(0);
  const [q, setQ] = useState("");
  const terms = GLOSSARY.filter((g) => (g.term + g.plain).toLowerCase().includes(q.toLowerCase()));
  return (
    <div className="space-y-12">
      <div className="relative overflow-hidden rounded-3xl gradient-bg animate-gradient p-6 text-white shadow-xl shadow-accent/25 sm:p-10">
        <div className="grid items-center gap-6 md:grid-cols-[1.3fr_1fr]">
          <div className="animate-fade-up">
            <span className="inline-block rounded-full bg-white/20 px-3 py-1 text-xs font-medium backdrop-blur">Help &amp; guide</span>
            <h1 className="mt-3 text-3xl font-extrabold leading-tight tracking-tight sm:text-4xl">Know where your signal is strong, and why.</h1>
            <p className="mt-3 max-w-xl text-sm text-white/90 sm:text-base">CelluSense AI predicts 4G and 5G signal strength, draws coverage maps and helps you plan where to improve a network, using radio physics and machine learning that you can check.</p>
            <div className="mt-5 flex flex-wrap gap-3">
              <Link to="/datasets" className="btn-shine rounded-xl bg-white px-4 py-2 text-sm font-semibold text-accent-dark shadow transition active:scale-95">Start now</Link>
              <a href="#how" className="rounded-xl border border-white/50 px-4 py-2 text-sm font-semibold backdrop-blur transition hover:bg-white/15">How it works</a>
            </div>
          </div>
          <SignalHero />
        </div>
      </div>

      <nav className="-mt-6 flex flex-wrap gap-2 text-sm" aria-label="Help sections">
        {[["why", "Why use it"], ["how", "How it works"], ["start", "Quick start"], ["pages", "Page guide"], ["terms", "Key terms"], ["faq", "FAQ"]].map(([id, l]) => (
          <a key={id} href={`#${id}`} className="rounded-full border border-slate-300 bg-white/80 px-3 py-1 transition hover:border-accent hover:text-accent dark:border-ink-700 dark:bg-ink-900/70 dark:hover:text-accent-light">{l}</a>
        ))}
      </nav>

      <Section id="why" title="Why use CelluSense?" sub="Mobile coverage decides how good a network feels. Checking it normally needs expensive drive tests or heavy planning software. CelluSense gives a fast, transparent first look.">
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {BENEFITS.map((b, i) => (
            <Reveal key={b.t} delay={i * 80}>
              <div className="lift h-full rounded-2xl border border-slate-200/80 bg-white/90 p-5 dark:border-ink-700 dark:bg-ink-900/80">
                <span className={`mb-3 flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br ${b.c} text-white shadow-lg`}>
                  <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d={b.i} /></svg>
                </span>
                <h3 className="font-semibold text-slate-900 dark:text-white">{b.t}</h3>
                <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">{b.d}</p>
              </div>
            </Reveal>
          ))}
        </div>
        <Reveal className="mt-4"><p className="rounded-2xl border border-slate-200/80 bg-white/70 p-4 text-sm text-slate-600 dark:border-ink-700 dark:bg-ink-900/60 dark:text-slate-300"><b>Great for:</b> students and engineers learning radio planning, quick coverage screening, comparing 4G and 5G or low and mid bands, and demonstrating an AI + telecom workflow. <b>Not a replacement</b> for professional planning tools that use terrain, interference and field calibration.</p></Reveal>
      </Section>

      <Section id="how" title="How it works" sub="Five stages, from raw data to a decision. Each one runs real calculations, with nothing hard-coded.">
        <div className="relative grid gap-4 md:grid-cols-5">
          <div className="absolute left-[10%] right-[10%] top-6 hidden md:block" aria-hidden>
            <svg className="h-2 w-full"><line x1="0" y1="4" x2="100%" y2="4" stroke="#a78bfa" strokeWidth="2" strokeDasharray="6 6" className="animate-dash" /></svg>
          </div>
          {FLOW.map((f, i) => (
            <Reveal key={f.t} delay={i * 110}>
              <div className="relative text-center">
                <span className="relative z-10 mx-auto flex h-12 w-12 items-center justify-center rounded-full gradient-bg text-lg font-bold text-white shadow-lg shadow-accent/40">{i + 1}</span>
                <h3 className="mt-3 font-semibold text-slate-900 dark:text-white">{f.t}</h3>
                <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{f.d}</p>
              </div>
            </Reveal>
          ))}
        </div>
        <Reveal className="mt-6">
          <div className="grid gap-4 md:grid-cols-2">
            <div className="rounded-2xl border border-slate-200/80 bg-white/90 p-5 dark:border-ink-700 dark:bg-ink-900/80"><h3 className="font-semibold text-slate-900 dark:text-white">The physics side</h3><p className="mt-1 text-sm text-slate-500 dark:text-slate-400">Standard radio models (free space, Okumura-Hata, COST-231, 3GPP TR 38.901) work out how much signal is lost over distance. A link budget turns that into RSRP. If your inputs are outside a model's valid range, the app tells you instead of guessing.</p></div>
            <div className="rounded-2xl border border-slate-200/80 bg-white/90 p-5 dark:border-ink-700 dark:bg-ink-900/80"><h3 className="font-semibold text-slate-900 dark:text-white">The AI side</h3><p className="mt-1 text-sm text-slate-500 dark:text-slate-400">Linear Regression, Random Forest, Gradient Boosting and XGBoost are trained and compared on map areas they never saw. The best one is chosen automatically and explained with feature importance and SHAP.</p></div>
          </div>
        </Reveal>
      </Section>

      <Section id="start" title="Quick start" sub="Under two minutes to your first coverage map.">
        <div className="grid gap-4 md:grid-cols-4">
          {[["Log in", "Use the Log in button (top right) to create a free account.", "/datasets"], ["Generate data", "Datasets → Generate simulated dataset.", "/datasets"], ["Train", "Press Train and wait for the progress bar.", "/datasets"], ["Explore", "Predict a signal, open the map, plan sites.", "/map"]].map(([t, d, to], i) => (
            <Reveal key={t} delay={i * 90}>
              <Link to={to} className="lift block h-full rounded-2xl border border-slate-200/80 bg-white/90 p-5 dark:border-ink-700 dark:bg-ink-900/80">
                <span className="text-3xl font-extrabold gradient-text">{i + 1}</span>
                <h3 className="mt-1 font-semibold text-slate-900 dark:text-white">{t}</h3><p className="mt-1 text-sm text-slate-500 dark:text-slate-400">{d}</p>
              </Link>
            </Reveal>
          ))}
        </div>
      </Section>

      <Section id="pages" title="Page guide" sub="What each page is for.">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {PAGES.map((p, i) => (
            <Reveal key={p.to} delay={i * 50}>
              <Link to={p.to} className="lift flex h-full items-center justify-between gap-3 rounded-2xl border border-slate-200/80 bg-white/90 p-4 dark:border-ink-700 dark:bg-ink-900/80">
                <span><span className="block font-semibold text-slate-900 dark:text-white">{p.t}</span><span className="text-sm text-slate-500 dark:text-slate-400">{p.d}</span></span>
                <span className="text-accent">→</span>
              </Link>
            </Reveal>
          ))}
        </div>
      </Section>

      <Section id="terms" title="Key terms in plain words">
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search terms, e.g. RSRP" aria-label="Search terms"
          className="mb-4 w-full max-w-sm min-h-[44px] rounded-xl border border-slate-300 bg-white px-3 py-2 text-base focus:border-accent sm:min-h-0 sm:text-sm focus:outline-none focus:ring-2 focus:ring-accent/30 dark:border-ink-700 dark:bg-ink-800" />
        <dl className="stagger grid gap-3 md:grid-cols-2">
          {terms.map((g) => (<div key={g.term} className="rounded-2xl border border-slate-200/80 bg-white/90 p-4 dark:border-ink-700 dark:bg-ink-900/80"><dt className="font-semibold text-accent-dark dark:text-accent-light">{g.term}</dt><dd className="mt-1 text-sm text-slate-600 dark:text-slate-300">{g.plain}</dd></div>))}
          {!terms.length && <p className="text-sm text-slate-400">No matching terms.</p>}
        </dl>
      </Section>

      <Section id="faq" title="Frequently asked questions">
        <div className="space-y-2">
          {FAQ.map((f, i) => (
            <div key={f.q} className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white/90 dark:border-ink-700 dark:bg-ink-900/80">
              <button className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left text-sm font-semibold text-slate-900 dark:text-white" aria-expanded={open === i} onClick={() => setOpen(open === i ? null : i)}>
                {f.q}<svg viewBox="0 0 24 24" className={`h-4 w-4 shrink-0 transition-transform ${open === i ? "rotate-180" : ""}`} fill="none" stroke="currentColor" strokeWidth="2"><path d="m6 9 6 6 6-6" /></svg>
              </button>
              {open === i && <p className="animate-fade-in px-4 pb-4 text-sm text-slate-600 dark:text-slate-300">{f.a}</p>}
            </div>
          ))}
        </div>
      </Section>
    </div>
  );
}
