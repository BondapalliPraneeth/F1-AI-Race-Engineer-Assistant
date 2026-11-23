import { defineConfig, devices } from "@playwright/test";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

const root = path.resolve(__dirname, "..");
const py = process.env.PYTHON ?? "python";
const db = `sqlite:///${path.join(root, "data", "e2e.db").replace(/\\/g, "/")}`;

// The E2E suite runs against the REAL backend and a database seeded from data/sample (no mocks).
export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  expect: { timeout: 15_000 },
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"], ["html", { open: "never" }]],
  use: { baseURL: "http://localhost:5173", trace: "retain-on-failure", viewport: { width: 1440, height: 900 } },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } }],
  webServer: [
    {
      command: `"${py}" -m uvicorn app.main:app --port 8000`,
      cwd: path.join(root, "backend"),
      url: "http://localhost:8000/api/v1/health",
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
      env: { DATABASE_URL: db, PYTHONPATH: [".", ".."].join(path.delimiter), REPORT_DIR: path.join(root, "data", "reports") },
    },
    { command: "npm run dev -- --port 5173", url: "http://localhost:5173", reuseExistingServer: !process.env.CI, timeout: 120_000 },
  ],
});
