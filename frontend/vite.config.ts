import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Dev: Vite serves the app on :5173 and forwards every /api call to FastAPI on :8000.
// Prod: `npm run build` writes into ../backend/static, and FastAPI serves it (one server, one URL).
export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: { outDir: "../backend/static", emptyOutDir: true },
  server: { port: 5173, proxy: { "/api": "http://localhost:8000" } },
});
