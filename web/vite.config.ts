import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// The API (python -m nivaran.server) runs on 8765; in development Vite forwards /api to it.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: { "/api": { target: "http://127.0.0.1:8765", changeOrigin: false } },
  },
  build: {
    target: "es2022",
    rollupOptions: {
      output: {
        // three.js and its React bindings load only with a 3D scene, never in the main chunk.
        manualChunks(id) {
          if (/node_modules[\/](three|@react-three|three-stdlib|troika|maath|camera-controls)/.test(id)) {
            return "three";
          }
        },
      },
    },
  },
});
