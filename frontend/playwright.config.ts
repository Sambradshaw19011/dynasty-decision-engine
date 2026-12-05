import { defineConfig } from "@playwright/test";

const live = process.env.PLAYWRIGHT_LIVE === "1";
const python = process.env.PLAYWRIGHT_PYTHON || "python";
const port = Number(process.env.PLAYWRIGHT_PORT || 18774);
if (!Number.isInteger(port) || port < 1024 || port > 65535) {
  throw new Error("PLAYWRIGHT_PORT must be a port from 1024 to 65535");
}
const baseURL = `http://127.0.0.1:${port}`;
export default defineConfig({
  testDir: "./e2e",
  timeout: 90000,
  expect: { timeout: 25000 },
  workers: 1,
  reporter: "list",
  use: {
    baseURL,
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
      ` --host 127.0.0.1 --port ${port}`,
    cwd: "..",
    url: `${baseURL}/api/health`,
    timeout: 30000,
    reuseExistingServer: false,
  },
});
