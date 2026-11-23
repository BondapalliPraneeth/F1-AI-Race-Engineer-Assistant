/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        pit: { bg: "#0a0a0d", panel: "#14141a", raised: "#1b1b23", line: "#2a2a35", red: "#e10600", redsoft: "#ff3b30", mute: "#9a9aa8" },
      },
      fontFamily: { sans: ["Inter", "ui-sans-serif", "system-ui", "Segoe UI", "sans-serif"], mono: ["JetBrains Mono", "ui-monospace", "Consolas", "monospace"] },
    },
  },
  plugins: [],
};
