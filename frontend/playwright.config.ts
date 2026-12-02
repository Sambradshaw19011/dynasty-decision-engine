import { defineConfig } from "@playwright/test";

const live = process.env.PLAYWRIGHT_LIVE === "1";
const python = process.env.PLAYWRIGHT_PYTHON || "python";
export default defineConfig({
  testDir: "./e2e",
  timeout: 90000,
  expect: { timeout: 25000 },
  workers: 1,
  reporter: "list",
  use: {
    baseURL: "http://127.0.0.1:8174",
    viewport: { width: 1440, height: 1000 },
    launchOptions: process.env.PLAYWRIGHT_CHROMIUM
      ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM }
      : {},
  },
  webServer: {
    command:
      python +
      " -m uvicorn " +
      (live
        ? "src.application.api:app"
        : "--app-dir tests application_fixture:app") +
      " --host 127.0.0.1 --port 8174",
    cwd: "..",
    url: "http://127.0.0.1:8174/api/health",
    timeout: 30000,
    reuseExistingServer: false,
  },
});
