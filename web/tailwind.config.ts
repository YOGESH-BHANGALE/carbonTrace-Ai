import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: [
          "Inter",
          "-apple-system",
          "BlinkMacSystemFont",
          '"Segoe UI"',
          "Roboto",
          "sans-serif",
        ],
        mono: [
          "ui-monospace",
          "SFMono-Regular",
          "Menlo",
          "Monaco",
          "Consolas",
          "monospace",
        ],
      },
      colors: {
        canvas: "#FFFFFF",
        sidebar: "#F7F9FC",
        ink: "#1A1F36",
        inkSecondary: "#697386",
        inkMuted: "#8792A2",
        accent: "#635BFF",
        accentHover: "#544CE6",
        accentSoft: "#EFEEFF",
        hairline: "#E3E8EE",
        gridline: "#EEF2F6",
        statusSuccess: "#087F5B",
        statusSuccessSoft: "#EBF8F3",
        statusWarning: "#B45309",
        statusWarningSoft: "#FEF6E7",
        statusError: "#CD3D4B",
        statusErrorSoft: "#FDF2F3",
      },
      transitionDuration: {
        150: "150ms",
        180: "180ms",
      },
    },
  },
  plugins: [],
};

export default config;
