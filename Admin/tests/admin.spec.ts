import { test, expect } from "@playwright/test";

const ALL_ROUTES = [
  "/admin",
  "/admin/approvals",
  "/admin/budgets",
  "/admin/models",
  "/admin/roles",
  "/business",
  "/business/evidence",
  "/business/schemes",
  "/business/users",
  "/business/verification",
  "/operations",
  "/operations/agents",
  "/operations/audit-logs",
  "/operations/explorer",
  "/operations/graph",
  "/operations/health",
  "/operations/llm-usage",
  "/operations/scheme-intelligence",
  "/operations/simulations",
  "/operations/verification",
  "/operations/voice-agent",
  "/operations/workflows",
];

test("all admin routes render without console errors or horizontal overflow", async ({ page }) => {
  await page.route("**/localhost:8000/**", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ status: "ok", reviews: [], schemes: [], workflows: [] }) })
  );
  const errors: string[] = [];
  page.on("pageerror", (err) => errors.push(`pageerror: ${err.message}`));
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(`console.error: ${msg.text()}`);
  });

  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/login", { waitUntil: "domcontentloaded" });
  await page.evaluate(() => {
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
  for (const route of ALL_ROUTES) {
    const resp = await page.goto(route, { waitUntil: "domcontentloaded" });
    expect(resp?.status(), `Route ${route} status`).toBe(200);
    await expect(page.locator("h1").first()).toBeVisible();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth
    );
    expect(overflow, `Horizontal overflow on ${route}`).toBe(false);
  }
  expect(errors).toEqual([]);
});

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
});

test("Demo Mode toggle persists across navigation and reload", async ({ page }) => {
  await page.goto("/admin", { waitUntil: "domcontentloaded" });
  const toggle = page.getByRole("button", { name: /Live Mode|Demo Mode/i });
  await expect(toggle).toHaveText("Live Mode");
  await toggle.click();
  await expect(toggle).toHaveText("Demo Mode");
  await expect(page.getByText("DEMO DATA")).toBeVisible();

  await page.goto("/operations/graph", { waitUntil: "domcontentloaded" });
  await expect(page.getByText("DEMO DATA")).toBeVisible();
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.getByText("DEMO DATA")).toBeVisible();
});

test("EvidenceGraph Explorer renders interactive graph canvas in Demo Mode", async ({ page }) => {
  await page.goto("/operations/graph", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "Load Demo Mode" }).click();
  await expect(page.locator(".react-flow")).toBeVisible();
});

test("Responsive desktop layouts at 1024, 1280, 1366, 1440, 1920 have no horizontal overflow", async ({ page }) => {
  for (const width of [1024, 1280, 1366, 1440, 1920]) {
    await page.setViewportSize({ width, height: 800 });
    await page.goto("/admin/approvals", { waitUntil: "domcontentloaded" });
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > document.documentElement.clientWidth
    );
    expect(overflow, `Horizontal overflow at ${width}px`).toBe(false);
  }
});

test("What-if simulation form renders mocked result without mutating", async ({ page }) => {
  await page.route("**/localhost:8000/api/v1/case/what-if", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ status: "ok", simulated: true, eligible: true }),
    })
  );
  await page.goto("/operations/simulations", { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "Run simulation" }).click();
  await page.getByRole("button", { name: /Technical response/i }).click();
  await expect(page.locator("pre")).toContainText('"simulated": true');
});

test("Sidebar displays exactly six primary navigation sections", async ({ page }) => {
  await page.goto("/admin", { waitUntil: "domcontentloaded" });
  const navLinks = page.locator("aside nav a");
  await expect(navLinks).toHaveCount(6);
  for (const label of [
    "Dashboard",
    "MSME Management",
    "Evidence & Verification",
    "AI Agent Monitoring",
    "Scheme Management",
    "System & Settings",
  ]) {
    await expect(page.locator("aside nav").getByText(label)).toBeVisible();
  }
});

test("Internal section tabs navigate between consolidated routes", async ({ page }) => {
  await page.goto("/operations/agents", { waitUntil: "domcontentloaded" });
  await page.getByRole("navigation", { name: "Section tabs" }).getByRole("link", { name: "Workflow Monitor" }).click();
  await expect(page).toHaveURL(/\/operations\/workflows$/);
});

test("Evidence & Verification tabs retain active sidebar section across sub-routes", async ({ page }) => {
  await page.goto("/operations/graph", { waitUntil: "domcontentloaded" });
  const sidebarLink = page.locator("aside nav a", { hasText: "Evidence & Verification" });
  await expect(sidebarLink).toHaveClass(/bg-\[#064E3B\]/);

  await page.getByRole("navigation", { name: "Section tabs" }).getByRole("link", { name: "Financial Evidence" }).click();
  await expect(page).toHaveURL(/\/business\/evidence$/);
  await expect(sidebarLink).toHaveClass(/bg-\[#064E3B\]/);

  await page.getByRole("navigation", { name: "Section tabs" }).getByRole("link", { name: "Verification Queue" }).click();
  await expect(page).toHaveURL(/\/business\/verification$/);
  await expect(sidebarLink).toHaveClass(/bg-\[#064E3B\]/);

  await page.getByRole("navigation", { name: "Section tabs" }).getByRole("link", { name: "Evidence Graph" }).click();
  await expect(page).toHaveURL(/\/operations\/graph$/);
  await expect(sidebarLink).toHaveClass(/bg-\[#064E3B\]/);

  // Direct URL access & reload on /business/schemes resolves to Scheme Management
  await page.goto("/business/schemes", { waitUntil: "domcontentloaded" });
  await page.reload({ waitUntil: "domcontentloaded" });
  await expect(page.locator("aside nav a", { hasText: "Scheme Management" })).toHaveClass(/bg-\[#064E3B\]/);
});
