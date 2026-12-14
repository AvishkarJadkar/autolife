import { defineConfig, devices } from "@playwright/test";

/**
 * End-to-end tests against a running Autolife (frontend + backend + Postgres + Redis).
 * Start the app first (see README → Development), then: npm run test:e2e
 * E2E_BASE_URL points the tests elsewhere (default http://localhost:3000).
 * Every test signs up its own throwaway user, so runs never touch existing accounts.
 */
export default defineConfig({
  testDir: "./e2e",
  timeout: 45_000,
  expect: { timeout: 10_000 },
  fullyParallel: true,
  workers: process.env.CI ? 2 : 3,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000",
    // E2E_IGNORE_HTTPS_ERRORS=1 for a local production stack with a self-signed certificate.
    ignoreHTTPSErrors: !!process.env.E2E_IGNORE_HTTPS_ERRORS,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
