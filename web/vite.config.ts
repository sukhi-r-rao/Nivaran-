import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// Two pages: index.html (the landing page, plain HTML with the design kit in public/assets) and
// app.html (the React app at /app). In development /app and its sub-paths are served app.html.
const appRoutes = (): Plugin => ({
  name: "nivaran-app-routes",
  configureServer(server) {
    server.middlewares.use((req: { url?: string }, _res: unknown, next: () => void) => {
      const url = req.url ?? "";
      if (/^\/app(\/|\?|$)/.test(url)) req.url = "/app.html" + (url.includes("?") ? url.slice(url.indexOf("?")) : "");
      next();
    });
  },
});

// The API (python -m nivaran.server) runs on 8765; in development Vite forwards /api to it.
export default defineConfig({
  plugins: [appRoutes(), react(), tailwindcss()],
  server: {
    proxy: { "/api": { target: "http://127.0.0.1:8765", changeOrigin: false } },
  },
  build: {
    target: "es2022",
    // the design kit lives in public/assets; the bundles go to /static so the two never mix
    assetsDir: "static",
    rollupOptions: {
      input: { main: "index.html", app: "app.html" },
      output: {
        manualChunks(id) {
          if (/node_modules[\/]three/.test(id)) return "three";
        },
      },
    },
  },
});
