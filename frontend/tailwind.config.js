/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "Segoe UI", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      colors: {
        butter: {
          50: "#FDFBF5",
          100: "#FAF6EC",
          200: "#F3ECD8",
          300: "#E6DEC8",
          400: "#D5C8A8",
        },
        espresso: {
          900: "#241F17",
          700: "#4A4133",
          500: "#756956",
        },
        amberwarm: {
          DEFAULT: "#C97A16",
          dark: "#A6600B",
          light: "#F59E0B",
        },
        signal: {
          excellent: "#1F7A4C",
          good: "#5B8C2A",
          fair: "#C97A16",
          poor: "#C85A17",
          bad: "#B91C1C",
        },
      },
    },
  },
  plugins: [],
};
