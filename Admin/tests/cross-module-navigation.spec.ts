import { expect, test } from "@playwright/test";

test.describe("Cross-module navigation & context preservation", () => {
  test.beforeEach(async ({ page }) => {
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
    await page.goto("http://localhost:3001/business/schemes", { waitUntil: "networkidle" });
    const liveBtn = page.getByRole("button", { name: /Live Mode/i });
    if (await liveBtn.isVisible()) {
      await liveBtn.click();
      await page.reload({ waitUntil: "networkidle" });
    }
  });

  test("Eligibility -> MSME Profile (biz_demo_003) -> Back preserves selection", async ({ page }) => {
    await page.getByRole("link", { name: "Open MSME profile" }).click();
    await page.waitForURL("**/business/users?**");
    await expect(page.getByText("MSME Profile — Dharani Food Products")).toBeVisible();
    await expect(page.locator("aside").first()).toBeVisible();

    await page.getByRole("link", { name: /Back to originating view/i }).click();
    await page.waitForURL("**/business/schemes?**");
    await expect(page.getByText("Dharani Food Products").first()).toBeVisible();
  });

  test("Eligibility -> Review evidence (biz_demo_003)", async ({ page }) => {
    await page.getByRole("link", { name: "Review evidence" }).click();
    await page.waitForURL("**/business/evidence?**");
    await expect(page.locator("aside").first()).toBeVisible();
    await expect(page.getByText("biz_demo_003").first()).toBeVisible();
  });

  test("Eligibility -> Run what-if -> Back to Eligibility & Directory", async ({ page }) => {
    await page.getByRole("link", { name: "Run what-if" }).click();
    await page.waitForURL("**/operations/simulations?**");
    await expect(page.locator("aside").first()).toBeVisible();
    await expect(page.getByRole("link", { name: /Back to Eligibility & Directory/i })).toBeVisible();

    await page.getByRole("link", { name: /Back to Eligibility & Directory/i }).click();
    await page.waitForURL("**/business/schemes?**");
    await expect(page.getByText("Business Eligibility Assessments")).toBeVisible();
  });

  test("Direct URL access to Evidence Graph with business_id", async ({ page }) => {
    await page.goto("http://localhost:3001/operations/graph?business_id=biz_demo_001", {
      waitUntil: "networkidle",
    });
    await expect(page.locator("aside").first()).toBeVisible();
    await expect(page.locator("header")).toBeVisible();
  });

  test("Direct URL access to Workflow Monitor with workflow_id=wf_demo_002", async ({ page }) => {
    await page.goto("http://localhost:3001/operations/workflows?workflow_id=wf_demo_002", {
      waitUntil: "networkidle",
    });
    await expect(page.locator("aside").first()).toBeVisible();
    await expect(page.getByText("wf_demo_002").first()).toBeVisible();
  });

  test("Unsafe external returnTo is rejected on MSME Profile", async ({ page }) => {
    await page.goto("http://localhost:3001/business/users?business_id=biz_demo_001&returnTo=https://evil.com", {
      waitUntil: "domcontentloaded",
    });
    await expect(page.getByText("Kavya Textiles").first()).toBeVisible();
    const backLink = page.getByRole("link", { name: /Back to originating view/i });
    await expect(backLink).toHaveAttribute("href", "/business/users");
  });

  test("Voice Operations opens requested session_id=isess_demo_003", async ({ page }) => {
    await page.goto("http://localhost:3001/operations/voice-agent?session_id=isess_demo_003", {
      waitUntil: "networkidle",
    });
    await expect(page.locator("aside").first()).toBeVisible();
    await expect(page.getByText("isess_demo_003").first()).toBeVisible();
  });

  test("Execution History opens requested execution_id=wf_demo_004", async ({ page }) => {
    await page.goto("http://localhost:3001/operations/explorer?execution_id=wf_demo_004", {
      waitUntil: "networkidle",
    });
    await expect(page.locator("aside").first()).toBeVisible();
    await expect(page.getByText("wf_demo_004").first()).toBeVisible();
  });
});
