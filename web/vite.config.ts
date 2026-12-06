import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// `npm run build` writes the app into the Python package, where `goldfish serve` finds it.
// `npm run dev` serves it with hot reload and forwards /api to a running `goldfish serve --no-browser`.
export default defineConfig({
  plugins: [react()],
  base: "./",
  build: {
    outDir: "../src/goldfish/web",
    emptyOutDir: true,
  },
  server: {
    proxy: { "/api": { target: "http://127.0.0.1:8765", changeOrigin: true } },
  },
});
