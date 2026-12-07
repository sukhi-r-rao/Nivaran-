import { defineConfig, devices } from "@playwright/test";

// Smoke tests of the built landing page (npm run build first). They run in the local Chrome
// (PW_CHANNEL=msedge for Edge) so no browser download is needed.
export default defineConfig({
  testDir: "e2e",
  testMatch: "**/*.e2e.ts",
  timeout: 60_000,
  fullyParallel: true,
  reporter: [["list"]],
  use: { baseURL: "http://127.0.0.1:4174", channel: process.env.PW_CHANNEL ?? "chrome" },
  webServer: { command: "npx vite preview --host 127.0.0.1 --port 4174 --strictPort", url: "http://127.0.0.1:4174", reuseExistingServer: true },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } },
    { name: "phone", use: { ...devices["Pixel 7"], viewport: { width: 390, height: 844 } } },
  ],
});
