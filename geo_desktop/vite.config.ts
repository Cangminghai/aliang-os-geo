import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// @ts-expect-error process is a nodejs global
const host = process.env.TAURI_DEV_HOST;

// https://vite.dev/config/
export default defineConfig(async () => {
  const apiPort = process.env.GEO_API_PORT || "8789";
  const apiTarget = "http://127.0.0.1:" + apiPort;

  return {
    plugins: [react()],

  // Vite options tailored for Tauri development and only applied in `tauri dev` or `tauri build`
  //
  // 1. prevent Vite from obscuring rust errors
  clearScreen: false,
  // 2. tauri expects a fixed port, fail if that port is not available
  server: {
    port: 1420,
    strictPort: true,
    host: host || false,
    hmr: host
      ? {
          protocol: "ws",
          host,
          port: 1421,
        }
      : undefined,
    watch: {
      // 3. tell Vite to ignore watching `src-tauri`
      ignored: ["**/src-tauri/**"],
    },
    proxy: {
      "/api": {
        target: apiTarget,
        changeOrigin: true,
      },
      "/health": {
        target: apiTarget,
        changeOrigin: true,
      },
      "/publish-pending-tasks": {
        target: apiTarget,
        changeOrigin: true,
      },
      "/run-detection-cycle": {
        target: apiTarget,
        changeOrigin: true,
      },
      "/build-branch-decision": {
        target: apiTarget,
        changeOrigin: true,
      },
      "/prepare-regeneration-bootstrap": {
        target: apiTarget,
        changeOrigin: true,
      },
      "/build-delivery-report": {
        target: apiTarget,
        changeOrigin: true,
      },
    },
  },
  };
});

