/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      fontFamily: { sans: ["Inter", "ui-sans-serif", "system-ui", "Segoe UI", "sans-serif"], mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "monospace"] },
      colors: {
        // "Aurora" palette: deep indigo surfaces, violet primary, cyan + fuchsia highlights
        ink: { 950: "#0b0a1f", 900: "#131132", 800: "#1c1946", 700: "#2b2766" },
        signal: { excellent: "#16a34a", good: "#65a30d", fair: "#d97706", poor: "#ea580c", bad: "#dc2626" },
        accent: { DEFAULT: "#7c3aed", dark: "#6d28d9", light: "#a78bfa" },
        aqua: { DEFAULT: "#06b6d4", dark: "#0891b2" },
        bloom: { DEFAULT: "#d946ef" },
      },
      keyframes: {
        "fade-up": { "0%": { opacity: 0, transform: "translateY(14px)" }, "100%": { opacity: 1, transform: "translateY(0)" } },
        "fade-in": { "0%": { opacity: 0 }, "100%": { opacity: 1 } },
        "slide-in": { "0%": { opacity: 0, transform: "translateX(-16px)" }, "100%": { opacity: 1, transform: "translateX(0)" } },
        "pop": { "0%": { opacity: 0, transform: "scale(.94)" }, "100%": { opacity: 1, transform: "scale(1)" } },
        "ring": { "0%": { transform: "scale(.4)", opacity: 0.7 }, "100%": { transform: "scale(2.4)", opacity: 0 } },
        "float": { "0%,100%": { transform: "translateY(0)" }, "50%": { transform: "translateY(-8px)" } },
        "bars": { "0%,100%": { transform: "scaleY(.35)" }, "50%": { transform: "scaleY(1)" } },
        "gradient": { "0%,100%": { backgroundPosition: "0% 50%" }, "50%": { backgroundPosition: "100% 50%" } },
        "dash": { "to": { strokeDashoffset: "-24" } },
        "shine": { "0%": { transform: "translateX(-120%)" }, "100%": { transform: "translateX(220%)" } },
      },
      animation: {
        "fade-up": "fade-up .55s cubic-bezier(.2,.7,.2,1) both",
        "fade-in": "fade-in .4s ease both",
        "slide-in": "slide-in .4s cubic-bezier(.2,.7,.2,1) both",
        "pop": "pop .3s cubic-bezier(.2,.7,.2,1) both",
        "ring": "ring 2.8s ease-out infinite",
        "float": "float 5s ease-in-out infinite",
        "bars": "bars 1.1s ease-in-out infinite",
        "gradient": "gradient 9s ease infinite",
        "dash": "dash 1.2s linear infinite",
      },
    },
  },
  plugins: [],
};
