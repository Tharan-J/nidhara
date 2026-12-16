import { test, expect } from "@playwright/test";

test.describe("Landing Page V1 + Admin Consolidation & Prototype Auth", () => {
  test("Landing Page V1 renders at / without AdminShell and links to /login", async ({
    page,
  }) => {
    await page.goto("/", { waitUntil: "domcontentloaded" });

    // No AdminShell sidebar on public landing page
    await expect(page.locator("aside")).toHaveCount(0);

    // Key landing sections & assets
    await expect(page.getByText("Credit Ready.").first()).toBeVisible();
    await expect(page.locator("#problem")).toBeVisible();
    await expect(page.locator("#dashboard")).toBeVisible();
    await expect(page.locator("#how-it-works")).toBeVisible();
    await expect(page.locator("#why-nidhara")).toBeVisible();

    const heroImg = page.locator('img[src="/assets/nidhara-phone-app.png"]');
    await expect(heroImg).toBeVisible();

    // Admin Portal link navigates to /login
    await page.getByRole("link", { name: "Admin Portal" }).click();
    await expect(page).toHaveURL(/\/login$/);
  });

  test("Unauthenticated /admin redirects to /login even if Demo Mode is enabled", async ({
    page,
  }) => {
    await page.addInitScript(() => {
      window.localStorage.setItem("nidhara_admin_demo_mode", "true");
    });

    await page.goto("/admin", { waitUntil: "domcontentloaded" });
    await expect(page).toHaveURL(/\/login\?returnTo=%2Fadmin/);
  });

  test("Login page reproduces design, validates credentials, supports Demo Credentials, and persists session", async ({
    page,
  }) => {
    await page.goto("/login", { waitUntil: "domcontentloaded" });

    await expect(
      page.getByRole("heading", { name: /Oversee AI/i })
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Sign In" })
    ).toBeVisible();

    // Empty submit shows error
    await page.getByRole("button", { name: "Sign In" }).click();
    await expect(page.getByRole("alert")).toContainText(
      "Please enter both your email/Admin ID and password."
    );

    // Invalid credentials show error
    await page.locator("#admin-email").fill("wrong@nidhara.in");
    await page.locator("#admin-password").fill("WrongPass");
    await page.getByRole("button", { name: "Sign In" }).click();
    await expect(page.getByRole("alert")).toContainText(
      "Invalid email or password"
    );

    // Use Demo Credentials populates inputs without auto-submitting
    await page.getByRole("button", { name: "Use Demo Credentials" }).click();
    await expect(page.locator("#admin-email")).toHaveValue("admin@nidhara.in");
    await expect(page.locator("#admin-password")).toHaveValue("Nidhara@123");
    await expect(page).toHaveURL(/\/login$/);

    // Clicking Sign In authenticates and redirects to /admin
    await page.getByRole("button", { name: "Sign In" }).click();
    await expect(page).toHaveURL(/\/admin$/);
    await expect(page.locator("h1").first()).toHaveText("Dashboard");
    await expect(page.getByText("TharanJ")).toBeVisible();

    // Refresh preserves session
    await page.reload({ waitUntil: "domcontentloaded" });
    await expect(page).toHaveURL(/\/admin$/);
    await expect(page.locator("h1").first()).toHaveText("Dashboard");

    // Authenticated user visiting /login is redirected to /admin
    await page.goto("/login", { waitUntil: "domcontentloaded" });
    await expect(page).toHaveURL(/\/admin$/);

    // Logout clears session and redirects to /login
    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page).toHaveURL(/\/login$/);

    // Subsequent visit to /admin redirects back to /login
    await page.goto("/admin", { waitUntil: "domcontentloaded" });
    await expect(page).toHaveURL(/\/login\?returnTo=%2Fadmin/);
  });
});
