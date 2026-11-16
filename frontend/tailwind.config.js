/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        // Neutral / infrastructure palette
        slate: {
          900: "#0f172a",
          850: "#1e293b",
          800: "#2d3748",
          700: "#334155",
          600: "#475569",
          500: "#64748b",
          400: "#94a3b8",
          300: "#cbd5e1",
          200: "#e2e8f0",
          100: "#f1f5f9",
          50: "#f8fafc",
        },
        // Backgrounds
        background: {
          body: "#f8fafc",
          surface: "#ffffff",
          elevated: "#f1f5f9",
        },
        surface: "#ffffff",
        body: "#f8fafc",
        // Primary brand
        primary: {
          50: "#eff6ff",
          100: "#dbeafe",
          500: "#2563eb",
          600: "#1d4ed8",
          700: "#1e40af",
        },
        // Navigation (deep navy)
        nav: {
          bg: "#0f172a",
          surface: "#1e293b",
          border: "#334155",
          text: "#f8fafc",
          textMuted: "#94a3b8",
          active: "#1e40af",
        },
        // Domain colors (consistent across dashboard, assets, map, scenarios)
        domain: {
          power: "#d97706",      // amber-600
          water: "#0ea5e9",      // sky-500
          transport: "#0891b2",  // cyan-600
          facility: "#b45309",   // amber-700
        },
        // Semantic status
        status: {
          active: { bg: "#ecfdf5", text: "#14532d", border: "#bbf7d0", dot: "#15803d" },
          inactive: { bg: "#f8fafc", text: "#475569", border: "#cbd5e1", dot: "#64748b" },
          out_of_service: { bg: "#fffbeb", text: "#713f12", border: "#fde68a", dot: "#d97706" },
          completed: { bg: "#ecfdf5", text: "#14532d", border: "#bbf7d0", dot: "#16a34a" },
          running: { bg: "#eff6ff", text: "#1e3a8a", border: "#bfdbfe", dot: "#2563eb" },
          failed: { bg: "#fef2f2", text: "#7f1d1d", border: "#fecaca", dot: "#dc2626" },
        },
        // Verification levels (conditions)
        verify: {
          0: { bg: "#f8fafc", text: "#64748b", border: "#cbd5e1" },
          1: { bg: "#eff6ff", text: "#1e3a8a", border: "#bfdbfe" },
          2: { bg: "#dbeafe", text: "#1d4ed8", border: "#93c5fd" },
          3: { bg: "#fef3c7", text: "#713f12", border: "#fde68a" },
          4: { bg: "#ecfdf5", text: "#14532d", border: "#bbf7d0" },
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'BlinkMacSystemFont', '"Segoe UI"', 'sans-serif'],
        mono: ['ui-monospace', 'SFMono-Regular', 'Menlo', 'Monaco', 'Consolas', 'monospace'],
      },
      fontSize: {
        'caption': ['0.75rem', { lineHeight: '1rem', fontWeight: 500 }],
        'label': ['0.875rem', { lineHeight: '1.25rem', fontWeight: 500 }],
        'body': ['0.9375rem', { lineHeight: '1.5rem' }],
        'body-lg': ['1rem', { lineHeight: '1.625rem' }],
        'h6': ['1rem', { lineHeight: '1.5rem', fontWeight: 600 }],
        'h5': ['1.125rem', { lineHeight: '1.75rem', fontWeight: 600 }],
        'h4': ['1.25rem', { lineHeight: '1.75rem', fontWeight: 600 }],
        'h3': ['1.5rem', { lineHeight: '2rem', fontWeight: 600 }],
        'h2': ['1.875rem', { lineHeight: '2.25rem', fontWeight: 700 }],
        'h1': ['2.25rem', { lineHeight: '2.5rem', fontWeight: 700 }],
      },
      spacing: {
        'xs': '0.25rem',
        'sm': '0.5rem',
        'md': '0.75rem',
        'lg': '1rem',
        'xl': '1.25rem',
        '2xl': '1.5rem',
        '3xl': '1.875rem',
        '4xl': '2.25rem',
        '5xl': '3rem',
        '6xl': '3.75rem',
        'page': '2rem',
        'page-wide': '3rem',
      },
      borderRadius: {
        'xs': '0.25rem',
        'sm': '0.375rem',
        'md': '0.5rem',
        'lg': '0.625rem',
        'xl': '0.75rem',
        'full': '9999px',
      },
      boxShadow: {
        'sm': '0 1px 2px 0 rgb(0 0 0 / 0.05)',
        'md': '0 1px 3px 0 rgb(0 0 0 / 0.1), 0 1px 2px -1px rgb(0 0 0 / 0.1)',
        'lg': '0 10px 15px -3px rgb(0 0 0 / 0.1), 0 4px 6px -4px rgb(0 0 0 / 0.1)',
        'card': '0 1px 3px 0 rgb(0 0 0 / 0.08), 0 1px 2px -1px rgb(0 0 0 / 0.04)',
      },
      animation: {
        'fade-in': 'fadeIn 0.2s ease-out forwards',
        'slide-in': 'slideIn 0.2s ease-out forwards',
        'spin-slow': 'spin 1.5s linear infinite',
      },
      keyframes: {
        fadeIn: {
          '0%': { opacity: '0' },
          '100%': { opacity: '1' },
        },
        slideIn: {
          '0%': { transform: 'translateY(8px)', opacity: '0' },
          '100%': { transform: 'translateY(0)', opacity: '1' },
        },
      },
    },
  },
  plugins: [],
}
