import type { Config } from "tailwindcss";

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        vyora: {
          navy: "#101B2D",
          slate: "#243449",
          bg: "#F7F8FA",
          blue: "#5579A6",
          teal: "#21A6A0",
          border: "#E7EBF0",
        },
      },
      fontFamily: {
        sans: ['"Inter"', '"Noto Sans Telugu"', "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
} satisfies Config;

