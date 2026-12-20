import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// En développement, les appels /api sont redirigés vers l'API FastAPI (port 8000).
export default defineConfig({
  plugins: [react()],
  build: {
    chunkSizeWarningLimit: 1000, // le bloc « map » embarque le fond de carte Natural Earth (~280 ko gzip)
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (!id.includes("node_modules")) return undefined;
          if (/[\\/](react|react-dom|react-router|react-router-dom|scheduler)[\\/]/.test(id)) return "react";
          if (/[\\/](leaflet|react-leaflet|@react-leaflet|topojson-client|world-atlas)[\\/]/.test(id)) return "map";
          if (/[\\/](recharts|d3-[^\\/]+|victory-vendor)[\\/]/.test(id)) return "charts";
          return undefined;
        },
      },
    },
  },
  server: {
    port: 5173,
    proxy: { "/api": { target: process.env.API_URL || "http://localhost:8000", changeOrigin: true } },
  },
});
