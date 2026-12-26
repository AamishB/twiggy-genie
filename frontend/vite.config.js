import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  // In development, React runs on :5173 and FastAPI on :8000. Proxying /api makes them one origin,
  // so the session cookie works exactly as it will in production.
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
});
