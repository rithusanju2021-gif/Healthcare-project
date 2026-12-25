/** @type {import('tailwindcss').Config} */
export default {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: {
          50: "#eff6ff",
          100: "#dbeafe",
          500: "#0284c7",
          600: "#0369a1",
          700: "#0c4a6e",
        },
        tealsoft: "#f0fdfa",
      },
    },
  },
  plugins: [],
};
