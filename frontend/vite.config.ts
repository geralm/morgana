import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Local development: `pnpm dev` proxies /api to a backend on localhost:8000 (DL-4).
// In Docker, nginx serves the build and proxies /api instead (frontend/nginx.conf).
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": { target: "http://localhost:8000", changeOrigin: false },
    },
  },
});
