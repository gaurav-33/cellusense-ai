import type { ReactNode } from "react";

export function Card({
  title,
  subtitle,
  right,
  children,
  className = "",
}: {
  title?: string;
  subtitle?: string;
  right?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`butter-card rounded-2xl p-4 sm:p-5 ${className}`}>
      {(title || right) && (
        <div className="mb-3 flex flex-wrap items-start justify-between gap-2">
          <div>
            {title && <h2 className="text-base font-semibold text-espresso-900">{title}</h2>}
            {subtitle && <p className="text-xs text-espresso-500">{subtitle}</p>}
          </div>
          {right}
        </div>
      )}
      {children}
    </section>
  );
}

const Q_CLS: Record<string, string> = {
  Excellent: "bg-emerald-100 text-emerald-800 border-emerald-200",
  Good: "bg-lime-100 text-lime-800 border-lime-200",
  Fair: "bg-amber-100 text-amber-800 border-amber-200",
  Poor: "bg-orange-100 text-orange-800 border-orange-200",
  "Very poor": "bg-red-100 text-red-800 border-red-200",
};

export function QualityBadge({ q }: { q: string }) {
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${Q_CLS[q] ?? "bg-butter-200 text-espresso-700 border-butter-300"}`}>
      {q}
    </span>
  );
}

const PROV: Record<string, { label: string; cls: string }> = {
  measured: { label: "Measured", cls: "bg-emerald-100 text-emerald-800 border-emerald-200" },
  simulated: { label: "Simulated", cls: "bg-amber-100 text-amber-800 border-amber-200" },
  imported_third_party: { label: "Imported", cls: "bg-sky-100 text-sky-800 border-sky-200" },
};

export function ProvenanceBadge({ provenance }: { provenance: string }) {
  const p = PROV[provenance] ?? { label: provenance, cls: "bg-butter-200 text-espresso-700 border-butter-300" };
  return <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${p.cls}`}>{p.label}</span>;
}

export function Spinner({ text = "Loading..." }: { text?: string }) {
  return (
    <div className="inline-flex items-center gap-2 text-sm text-espresso-500">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-amberwarm border-t-transparent" />
      <span>{text}</span>
    </div>
  );
}
