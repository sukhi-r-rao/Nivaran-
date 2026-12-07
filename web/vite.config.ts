import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { renderPage } from "./src/landing/page";
import type { SiteData } from "./src/data/types";

// The landing page's numbers and data-driven blocks are written into index.html from
// src/data/site.json (made by scripts/build_site_data.py), in development and in the build.
const DATA = fileURLToPath(new URL("./src/data/site.json", import.meta.url));
const siteData = (): Plugin => ({
  name: "nivaran-site-data",
  transformIndexHtml: {
    order: "pre",
    handler(html, ctx) {
      if (!ctx.filename.split("\\").join("/").endsWith("/index.html")) return html;
      const data = JSON.parse(readFileSync(DATA, "utf-8")) as SiteData;
      return renderPage(html, data);
    },
  },
  // robots.txt always; sitemap.xml only once the site's address is known
  generateBundle() {
    const data = JSON.parse(readFileSync(DATA, "utf-8")) as SiteData;
    const url = data.site.url;
    const sitemap = url ? new URL("/sitemap.xml", url).href : null;
    this.emitFile({ type: "asset", fileName: "robots.txt", source: `User-agent: *\nAllow: /\nDisallow: /app\nDisallow: /api/\n${sitemap ? `Sitemap: ${sitemap}\n` : ""}` });
    if (url)
      this.emitFile({
        type: "asset",
        fileName: "sitemap.xml",
        source: `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n  <url><loc>${new URL("/", url).href}</loc><lastmod>${data.generated.slice(0, 10)}</lastmod></url>\n</urlset>\n`,
      });
  },
  configureServer(server) {
    server.watcher.add(DATA);
    server.watcher.on("change", (f) => {
      if (f.split("\\").join("/").endsWith("src/data/site.json")) server.ws.send({ type: "full-reload" });
    });
  },
});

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
  plugins: [siteData(), appRoutes(), react(), tailwindcss()],
  server: {
    proxy: { "/api": { target: "http://127.0.0.1:8765", changeOrigin: false } },
  },
  build: {
    target: "es2022",
    // the design kit lives in public/assets; the bundles go to /static so the two never mix
    assetsDir: "static",
    rollupOptions: {
      input: { main: "index.html", app: "app.html" },
    },
  },
});
