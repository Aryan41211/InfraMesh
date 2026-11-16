/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        slate: {
          900: "#0f172a",
          700: "#334155",
          500: "#64748b",
          400: "#94a3b8",
          200: "#e2e8f0",
          100: "#f1f5f9",
          50: "#f8fafc",
        },
        blue: {
          600: "#2563eb",
          700: "#1d4ed8",
          100: "#dbeafe",
          50: "#eff6ff",
        },
        indigo: {
          600: "#4f46e5",
          100: "#e0e7ff",
        },
        green: {
          600: "#16a34a",
          700: "#15803d",
          100: "#dcfce7",
          50: "#f0fdf4",
        },
        orange: {
          600: "#ea580c",
          100: "#ffedd5",
          700: "#c2410c",
        },
        red: {
          600: "#dc2626",
          700: "#b91c1c",
          100: "#fee2e2",
          50: "#fef2f2",
        },
        amber: {
          100: "#fef3c7",
          700: "#a16207",
        },
        purple: {
          100: "#ede9fe",
          600: "#7c3aed",
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['ui-monospace', 'SFMono-Regular', 'monospace'],
      },
    },
  },
  plugins: [],
}
