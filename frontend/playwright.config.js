import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  timeout: 45_000,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: "http://127.0.0.1:8010",
    channel: process.platform === "win32" ? "chrome" : undefined,
    trace: "on-first-retry",
  },
  webServer: {
    command:
      process.platform === "win32"
        ? ".venv\\Scripts\\python.exe -m tests.e2e_server"
        : "python -m tests.e2e_server",
    cwd: "../backend",
    url: "http://127.0.0.1:8010/api/health",
    timeout: 45_000,
    reuseExistingServer: false,
  },
});
