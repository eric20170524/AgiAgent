/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        cyber: {
          bg: "#080c14",
          panel: "#0f1626",
          border: "#1f2e4d",
          text: "#f3f4f6",
          textMuted: "#9ca3af",
          accent: "#3b82f6",
          accentGlow: "rgba(59, 130, 246, 0.15)",
          success: "#10b981",
          successGlow: "rgba(16, 185, 129, 0.15)",
          danger: "#ef4444",
          dangerGlow: "rgba(239, 68, 68, 0.15)",
          warning: "#f59e0b",
          warningGlow: "rgba(245, 158, 11, 0.15)",
        }
      },
      animation: {
        'pulse-glow': 'pulse-glow 2s cubic-bezier(0.4, 0, 0.6, 1) infinite',
      },
      keyframes: {
        'pulse-glow': {
          '0%, 100%': { opacity: '1', boxShadow: '0 0 15px rgba(59, 130, 246, 0.5)' },
          '50%': { opacity: '.5', boxShadow: '0 0 5px rgba(59, 130, 246, 0.2)' },
        }
      }
    },
  },
  plugins: [],
}
