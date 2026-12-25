/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        navy: {
          800: "#12294d",
          900: "#0b1f3a",
          950: "#071528",
        },
        brand: {
          50: "#eefbf4",
          100: "#d7f5e5",
          500: "#12b76a",
          600: "#0e9f6e",
          700: "#0b7d57",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "Segoe UI", "Roboto", "sans-serif"],
      },
      boxShadow: {
        card: "0 1px 3px rgba(11,31,58,0.08), 0 8px 24px rgba(11,31,58,0.06)",
      },
    },
  },
  plugins: [],
};
