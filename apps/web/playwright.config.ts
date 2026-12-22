import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./tests/e2e",
  timeout: 40000,
  retries: 0,
  workers: 1,
  use: {
    ...devices["Desktop Chrome"], viewport: { width: 1440, height: 1000 },
    baseURL: process.env.PLAYWRIGHT_BASE_URL || "http://localhost:3000",
    channel: process.env.PORTFOLIOIQ_BROWSER_CHANNEL, trace: "retain-on-failure", screenshot: "only-on-failure",
  },
});
