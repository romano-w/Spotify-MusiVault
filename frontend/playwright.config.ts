import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./tests",
  workers: 1,
  timeout: 45000,
  use: {
    baseURL: "http://127.0.0.1:8899",
    viewport: { width: 1440, height: 1000 },
    // Optional: PW_CHANNEL=msedge reuses an installed browser instead of a downloaded one.
    channel: process.env.PW_CHANNEL || undefined,
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
  webServer: {
    command: `${process.env.MUSIVAULT_TEST_PYTHON || '".venv312\\Scripts\\python.exe"'} -m tests.browser_server`,
    cwd: "..",
    url: "http://127.0.0.1:8899/api/status",
    reuseExistingServer: false,
    timeout: 30000,
  },
});
