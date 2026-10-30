import path from "node:path";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// The production build lands in ../web, which `python -m cse.web` serves.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": path.resolve(import.meta.dirname, "./src") } },
  server: { proxy: { "/api": process.env.CSE_BACKEND_URL || "http://127.0.0.1:8600" } },
  build: { outDir: "../web", emptyOutDir: true },
});
