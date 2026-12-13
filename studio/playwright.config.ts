import { defineConfig } from "@playwright/test";
import { randomUUID } from "node:crypto";
process.env.STUDIO_TEST_SESSION ||= randomUUID();
export default defineConfig({
  testDir: "tests",
  workers: 1,
  timeout: 30000,
  use: {
    baseURL: "http://127.0.0.1:8765",
    viewport: { width: 1440, height: 1040 },
    launchOptions: { executablePath: process.env.CHROMIUM_PATH },
  },
  webServer: {
    command:
      (process.platform === "win32"
        ? "..\\.venv\\Scripts\\python.exe"
        : "../.venv/bin/python") + " tests/server.py",
    port: 8765,
  },
});
