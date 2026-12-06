/** Animated logo mark: a tower with signal arcs that pulse outward. */
export function LogoMark({ size = 36 }: { size?: number }) {
  return (
    <span className="relative inline-flex items-center justify-center rounded-xl gradient-bg animate-gradient text-white shadow-lg shadow-accent/40" style={{ width: size, height: size }}>
      <span className="absolute inset-0 rounded-xl border border-white/50 animate-ring" />
      <svg viewBox="0 0 24 24" className="h-[58%] w-[58%]" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M5 12.55a11 11 0 0 1 14 0M8.5 16a6 6 0 0 1 7 0" /><circle cx="12" cy="20" r="1" fill="currentColor" />
      </svg>
    </span>
  );
}

/** Hero illustration: a tower broadcasting animated rings over a soft glow. */
export function SignalHero() {
  return (
    <div className="relative mx-auto flex h-56 w-56 items-center justify-center sm:h-72 sm:w-72" aria-hidden>
      <div className="absolute inset-6 rounded-full bg-accent/30 blur-3xl" />
      {[0, 0.9, 1.8].map((d) => <span key={d} className="absolute h-24 w-24 rounded-full border-2 border-accent-light/70 animate-ring sm:h-28 sm:w-28" style={{ animationDelay: `${d}s` }} />)}
      <div className="relative z-10 animate-float">
        <svg viewBox="0 0 64 80" className="h-28 w-24 drop-shadow-xl sm:h-36 sm:w-28">
          <defs><linearGradient id="tw" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#a78bfa" /><stop offset="1" stopColor="#06b6d4" /></linearGradient></defs>
          <path d="M32 18 L14 76 M32 18 L50 76 M20 52 H44 M24 38 H40 M17 66 H47" stroke="url(#tw)" strokeWidth="3.2" strokeLinecap="round" fill="none" />
          <circle cx="32" cy="14" r="5" fill="#d946ef" />
          <path d="M20 6a17 17 0 0 0 0 16M44 6a17 17 0 0 1 0 16" stroke="#a78bfa" strokeWidth="3" strokeLinecap="round" fill="none" className="animate-pulse" />
        </svg>
      </div>
      <div className="absolute bottom-4 flex h-8 items-end gap-1">
        {[0, 1, 2, 3, 4].map((i) => <span key={i} className="w-1.5 origin-bottom animate-bars rounded-full bg-gradient-to-t from-accent to-aqua" style={{ height: `${14 + i * 5}px`, animationDelay: `${i * 0.15}s` }} />)}
      </div>
    </div>
  );
}
