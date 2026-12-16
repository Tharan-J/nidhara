
import { test, expect } from "@playwright/test";

test("Scheme Management Demo Mode: Eligibility stats and input-dependent What-if simulation", async ({ page }) => {
  await page.addInitScript(() => {
    window.localStorage.setItem(
      "nidhara_prototype_session",
      JSON.stringify({
        user: {
          email: "admin@nidhara.in",
          name: "Tharan J",
          role: "TharanJ",
          isPrototype: true,
        },
        authenticatedAt: new Date().toISOString(),
      })
    );
  });
  await page.goto("/admin", { waitUntil: "networkidle" });
  const toggle = page.getByRole("button", { name: /Live Mode|Demo Mode/i });
  if ((await toggle.textContent())?.includes("Live Mode")) {
    await toggle.click();
  }
  await expect(toggle).toHaveText("Demo Mode");

  // 1. Eligibility & Directory
  await page.goto("/business/schemes", { waitUntil: "networkidle" });
  await expect(page.getByRole("table").first().getByText("CGTMSE Credit Guarantee Scheme")).toBeVisible();
  await expect(page.getByText("74").first()).toBeVisible();

  // 2. What-if Simulator: eligible at 25,000,000 -> ineligible at 75,000,000 -> Reset
  await page.goto("/operations/simulations", { waitUntil: "networkidle" });
  await page.getByRole("button", { name: "Run simulation" }).click();
  await page.getByRole("button", { name: /Technical response/i }).click();
  await expect(page.locator("pre")).toContainText('"simulated_eligible": true');

  const turnoverInput = page.locator("form input").nth(1);
  await turnoverInput.fill("75000000");
  await page.getByRole("button", { name: "Run simulation" }).click();
  await expect(page.locator("pre")).toContainText('"simulated_eligible": false');

  await page.getByRole("button", { name: "Reset" }).click();
  await expect(page.locator("pre")).toHaveCount(0);
});
