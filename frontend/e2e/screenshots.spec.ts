import { test, expect, type Page } from "@playwright/test";
import path from "node:path";

// Opt-in: SCREENSHOTS=1 npx playwright test screenshots  -> writes real UI screenshots to ../docs/screenshots
test.skip(!process.env.SCREENSHOTS, "set SCREENSHOTS=1 to regenerate README screenshots");

const out = (n: string) => path.resolve(process.cwd(), "..", "docs", "screenshots", `${n}.png`);

async function pick(page: Page, name = "Bahrain") {
  const s = page.getByLabel("Session", { exact: true });
  const v = await s.locator("option", { hasText: name }).first().getAttribute("value");
  await s.selectOption(v!);
}
async function settle(page: Page) {
  await page.waitForTimeout(1500);
}

test("capture", async ({ page }) => {
  test.setTimeout(240_000);
  await page.goto("/");
  await expect(page.getByRole("status").filter({ hasText: "API:" })).toContainText("ok");
  await page.screenshot({ path: out("01-landing") });

  await page.goto("/dashboard"); await pick(page); await expect(page.locator(".js-plotly-plot").first()).toBeVisible(); await settle(page);
  await page.screenshot({ path: out("02-dashboard"), fullPage: true });

  await page.goto("/telemetry"); await pick(page); await expect(page.getByText("Speed (km/h)")).toBeVisible(); await settle(page);
  await page.screenshot({ path: out("03-telemetry"), fullPage: true });

  await page.goto("/compare"); await pick(page); await expect(page.getByText("Mini-sector delta")).toBeVisible(); await settle(page);
  await page.screenshot({ path: out("04-compare"), fullPage: true });

  await page.goto("/prediction"); await pick(page); await page.getByRole("button", { name: "Predict this lap" }).click();
  await expect(page.getByText("Typical error")).toBeVisible(); await settle(page);
  await page.screenshot({ path: out("05-prediction"), fullPage: true });

  await page.goto("/strategy"); await pick(page); await page.getByRole("button", { name: "Run simulation" }).click();
  await expect(page.getByText("Assumptions and confidence")).toBeVisible(); await settle(page);
  await page.screenshot({ path: out("06-strategy"), fullPage: true });

  await page.goto("/weather"); await pick(page); await expect(page.getByText("Track temp", { exact: true })).toBeVisible(); await settle(page);
  await page.screenshot({ path: out("07-weather"), fullPage: true });

  await page.goto("/engineer"); await pick(page);
  await page.getByRole("button", { name: "Compare VER and LEC on race pace" }).click();
  await expect(page.getByText(/grounded \(/)).toBeVisible(); await settle(page);
  await page.screenshot({ path: out("08-ai-engineer"), fullPage: true });
});
