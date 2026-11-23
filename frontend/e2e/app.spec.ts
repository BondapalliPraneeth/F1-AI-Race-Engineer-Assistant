import { test, expect, type Page } from "@playwright/test";

async function pickSession(page: Page, name = "Bahrain") {
  const select = page.getByLabel("Session", { exact: true });
  await expect(select).toBeVisible();
  const value = await select.locator("option", { hasText: name }).first().getAttribute("value");
  await select.selectOption(value!);
}

test("landing shows a healthy API", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: /ApexMind/ })).toBeVisible();
  await expect(page.getByRole("status").filter({ hasText: "API:" })).toContainText("ok");
});

test("dashboard shows real Bahrain KPIs", async ({ page }) => {
  await page.goto("/dashboard");
  await pickSession(page);
  await expect(page.getByText("Fastest lap", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("real data")).toBeVisible();
  await expect(page.locator(".js-plotly-plot").first()).toBeVisible();
  await expect(page.getByText("VER").first()).toBeVisible();
});

test("session explorer lists laps and filters by driver", async ({ page }) => {
  await page.goto("/sessions");
  await pickSession(page);
  await expect(page.getByRole("row").nth(1)).toBeVisible();
  await page.getByLabel("Driver", { exact: true }).selectOption("VER");
  await expect(page.getByRole("cell", { name: "VER" }).first()).toBeVisible();
  await expect(page.getByRole("cell", { name: "LEC" })).toHaveCount(0);
});

test("telemetry plots channels for a lap", async ({ page }) => {
  await page.goto("/telemetry");
  await pickSession(page);
  await expect(page.getByText("Speed (km/h)")).toBeVisible();
  await expect(page.locator(".js-plotly-plot").first()).toBeVisible();
  await expect(page.getByText("Corners found")).toBeVisible();
});

test("driver comparison draws the delta trace", async ({ page }) => {
  await page.goto("/compare");
  await pickSession(page);
  await expect(page.getByText("Cumulative time delta")).toBeVisible();
  await expect(page.getByText("Lap delta (A minus B)")).toBeVisible();
  await expect(page.getByText("Mini-sector delta")).toBeVisible();
  await expect(page.locator(".js-plotly-plot .bars .point").first()).toBeVisible(); // bars really drawn (field-name regression)
});

test("prediction returns a value and shows validated metrics", async ({ page }) => {
  await page.goto("/prediction");
  await pickSession(page);
  await expect(page.getByText("Model validation")).toBeVisible();
  await expect(page.getByText("xgboost")).toBeVisible();
  await page.getByRole("button", { name: "Predict this lap" }).click();
  await expect(page.getByText("Typical error")).toBeVisible();
});

test("strategy simulation recommends a plan with labelled assumptions", async ({ page }) => {
  await page.goto("/strategy");
  await pickSession(page);
  await page.getByRole("button", { name: "Run simulation" }).click();
  await expect(page.getByText("Recommended")).toBeVisible();
  await expect(page.getByText("Assumptions and confidence")).toBeVisible();
  await expect(page.getByText("assumed").first()).toBeVisible();
});

test("weather page shows observed conditions", async ({ page }) => {
  await page.goto("/weather");
  await pickSession(page);
  await expect(page.getByText("Track temp", { exact: true })).toBeVisible();
  await expect(page.getByText("association, not causation")).toBeVisible();
});

test("AI engineer answers from tools and labels demo mode", async ({ page }) => {
  await page.goto("/engineer");
  await pickSession(page);
  await expect(page.getByText(/demo router \(no LLM key\)/)).toBeVisible();
  await page.getByRole("button", { name: "Who set the fastest lap?" }).click();
  await expect(page.getByText(/grounded \(/)).toBeVisible();
  await expect(page.getByText(/Tool calls/)).toBeVisible();
});

test("reports can be generated and downloaded", async ({ page }) => {
  await page.goto("/reports");
  await pickSession(page);
  await page.getByRole("button", { name: "Generate PDF report" }).click();
  const link = page.getByRole("link", { name: /PDF/ }).first();
  await expect(link).toBeVisible({ timeout: 45_000 });
  const res = await page.request.get((await link.getAttribute("href"))!);
  expect(res.status()).toBe(200);
  expect(res.headers()["content-type"]).toContain("pdf");
});

test("methodology page is honest about limits", async ({ page }) => {
  await page.goto("/about");
  await expect(page.getByText(/improvement is about 0.024 s/)).toBeVisible();
});
